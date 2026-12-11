import { randomUUID } from 'node:crypto'
import * as z from 'zod'
import {
  PMG_ACTION_ID,
  PMG_OWNER,
  PmgFixedActionSchema
} from '../../shared/automations/pmg-fixed-action'
import type { OrchestrationDb } from '../runtime/orchestration/db/orchestration-db'
import { hashCanonical } from '../runtime/rpc/orchestration/mutations/orchestration-mutation-receipt'

const digest = z.string().regex(/^[a-f0-9]{64}$/)
export const PmgDeliverySchema = z.strictObject({
  action: PmgFixedActionSchema,
  runId: z.uuid(),
  runDigest: digest,
  artifactDigest: digest,
  disposition: z.enum(['no_change', 'report', 'failure'])
})
export type PmgDelivery = z.infer<typeof PmgDeliverySchema>

type ReceiptMethod =
  | 'beginMutationReceipt'
  | 'checkpointPendingMutationReceipt'
  | 'getMutationReceipt'
type ReceiptStore = {
  [Method in ReceiptMethod]: OmitThisParameter<OrchestrationDb[Method]>
}

export function pmgReceiptStore(db: OrchestrationDb): ReceiptStore {
  return {
    beginMutationReceipt: db.beginMutationReceipt.bind(db),
    checkpointPendingMutationReceipt: db.checkpointPendingMutationReceipt.bind(db),
    getMutationReceipt: db.getMutationReceipt.bind(db)
  }
}

export type PmgRuntimeSender = Readonly<{
  actionId: typeof PMG_ACTION_ID
  runId: string
  principal: 'rahul@vallor.ai'
  callerFingerprint: string
  from: string
}>

export type PmgDeliveryRuntime = {
  receipts: ReceiptStore
  /** Trusted runtime resolver, never an RPC field or a copied session/environment value. */
  resolveSender: (runId: string) => PmgRuntimeSender | null
  /** Native executor hash, including replayStableCallerParams for the authenticated caller. */
  hashSend: (params: PmgSendParams) => string
  ownsRun: (runId: string) => boolean
  /** Consumes the run's durable first-delivery fence before any intent allocation; never resets. */
  claimFirstDelivery: (runId: string) => boolean
  /** Uses the native mutation executor; it alone writes the send receipt under this UUID. */
  send: (request: {
    requestId: string
    method: 'orchestration.send'
    params: PmgSendParams
  }) => Promise<unknown>
}

type PmgSendParams = {
  from: string
  to: `orca_session_id:${typeof PMG_OWNER.sessionId}`
  subject: 'PMG intake disposition'
  body: string
  type: 'status'
}
const IntentSchema = z.strictObject({
  version: z.literal(1),
  requestId: z.uuid(),
  callerFingerprint: z.string().min(1).max(256),
  payloadHash: digest,
  params: z.strictObject({
    from: z.string().min(1).max(256),
    to: z.literal(`orca_session_id:${PMG_OWNER.sessionId}`),
    subject: z.literal('PMG intake disposition'),
    body: z.string().max(2048),
    type: z.literal('status')
  })
})

export type PmgDeliveryResult =
  | { state: 'hold'; reason: 'authority' | 'run_fenced' | 'receipt_unknown' | 'receipt_mismatch' }
  | { state: 'accepted'; messageId: string; ownerAcknowledged: false }

const JOURNAL_CALLER = 'orca-internal:pmg-delivery-intent/v1'
const JOURNAL_METHOD = 'pmg.deliveryIntent/v1'
const SEND_METHOD = 'orchestration.send'

function senderMatches(sender: PmgRuntimeSender | null, runId: string): sender is PmgRuntimeSender {
  return (
    sender !== null &&
    sender.actionId === PMG_ACTION_ID &&
    sender.runId === runId &&
    sender.principal === 'rahul@vallor.ai' &&
    sender.callerFingerprint.length > 0 &&
    sender.callerFingerprint.length <= 256 &&
    sender.from.length > 0 &&
    sender.from.length <= 256
  )
}

// This is an internal, uninstalled seam. The scheduler refuses before reaching it on every host.
export async function deliverPmgDisposition(
  runtime: PmgDeliveryRuntime,
  input: PmgDelivery,
  recoveryOnly: boolean
): Promise<PmgDeliveryResult> {
  try {
    return await deliver(runtime, input, recoveryOnly)
  } catch {
    return { state: 'hold', reason: 'receipt_unknown' }
  }
}

async function deliver(
  runtime: PmgDeliveryRuntime,
  input: PmgDelivery,
  recoveryOnly: boolean
): Promise<PmgDeliveryResult> {
  const parsed = PmgDeliverySchema.safeParse(input)
  if (!parsed.success) {
    return { state: 'hold', reason: 'receipt_mismatch' }
  }
  const delivery = parsed.data
  const resolvedSender = runtime.resolveSender(delivery.runId)
  const sender = resolvedSender ? { ...resolvedSender } : null
  if (!senderMatches(sender, delivery.runId)) {
    return { state: 'hold', reason: 'authority' }
  }
  if (!runtime.ownsRun(delivery.runId)) {
    return { state: 'hold', reason: 'run_fenced' }
  }
  const params: PmgSendParams = {
    from: sender.from,
    to: `orca_session_id:${PMG_OWNER.sessionId}`,
    subject: 'PMG intake disposition',
    body: JSON.stringify(delivery),
    type: 'status'
  }
  const payloadHash = runtime.hashSend(params)
  if (!digest.safeParse(payloadHash).success) {
    return { state: 'hold', reason: 'authority' }
  }
  const journal = {
    callerFingerprint: JOURNAL_CALLER,
    requestId: delivery.runId,
    method: JOURNAL_METHOD,
    payloadHash: hashCanonical(delivery)
  }
  try {
    const existing = runtime.receipts.getMutationReceipt(journal.callerFingerprint, journal.requestId)
    const allowNew = !existing && !recoveryOnly && runtime.claimFirstDelivery(delivery.runId)
    const begun = runtime.receipts.beginMutationReceipt(journal, { requireExisting: !allowNew })
    let intent: z.infer<typeof IntentSchema>
    if (begun.disposition === 'started') {
      intent = {
        version: 1,
        requestId: randomUUID(),
        callerFingerprint: sender.callerFingerprint,
        payloadHash,
        params
      }
      runtime.receipts.checkpointPendingMutationReceipt({
        ...journal,
        receipt: JSON.stringify(intent)
      })
    } else {
      const saved = IntentSchema.safeParse(JSON.parse(begun.row.receipt ?? 'null'))
      if (!saved.success) {
        return { state: 'hold', reason: 'receipt_unknown' }
      }
      intent = saved.data
      if (
        intent.callerFingerprint !== sender.callerFingerprint ||
        intent.payloadHash !== payloadHash ||
        hashCanonical(intent.params) !== hashCanonical(params)
      ) {
        return { state: 'hold', reason: 'receipt_mismatch' }
      }
      // Original caller/method/payload only, enforced by the native receipt store, never a fresh send.
      const replay = runtime.receipts.beginMutationReceipt(
        {
          callerFingerprint: sender.callerFingerprint,
          requestId: intent.requestId,
          method: SEND_METHOD,
          payloadHash
        },
        { requireExisting: true }
      )
      return replay.disposition === 'completed'
        ? acceptedReceipt(replay.row.receipt, params)
        : { state: 'hold', reason: 'receipt_unknown' }
    }
    if (
      !runtime.ownsRun(delivery.runId) ||
      hashCanonical(runtime.resolveSender(delivery.runId)) !== hashCanonical(sender)
    ) {
      return { state: 'hold', reason: 'run_fenced' }
    }
    const identity = {
      callerFingerprint: sender.callerFingerprint,
      requestId: intent.requestId,
      method: SEND_METHOD,
      payloadHash
    }
    await runtime.send({ requestId: intent.requestId, method: SEND_METHOD, params })
    const receipt = runtime.receipts.beginMutationReceipt(identity, { requireExisting: true })
    return receipt.disposition === 'completed'
      ? acceptedReceipt(receipt.row.receipt, params)
      : { state: 'hold', reason: 'receipt_unknown' }
  } catch {
    return { state: 'hold', reason: 'receipt_unknown' }
  }
}

function acceptedReceipt(serialized: string | null, params: PmgSendParams): PmgDeliveryResult {
  try {
    if (!serialized || serialized.length > 16_384) {
      return { state: 'hold', reason: 'receipt_unknown' }
    }
    const decoded: unknown = JSON.parse(serialized ?? 'null')
    if (decoded && typeof decoded === 'object' &&
      ('error' in decoded || ('ok' in decoded && decoded.ok === false))) {
      return { state: 'hold', reason: 'receipt_unknown' }
    }
    const receipt = z.object({
      message: z.object({
        id: z.string().min(1).max(256),
        from_handle: z.literal(params.from),
        to_handle: z.literal(params.to),
        subject: z.literal(params.subject),
        body: z.literal(params.body)
      })
    }).safeParse(decoded)
    if (receipt.success) {
      return { state: 'accepted', messageId: receipt.data.message.id, ownerAcknowledged: false }
    }
  } catch {
    // An unreadable receipt never authorizes a replacement mutation.
  }
  return { state: 'hold', reason: 'receipt_unknown' }
}

export function inspectPmgDelivery(
  runtime: Pick<PmgDeliveryRuntime, 'receipts' | 'resolveSender' | 'hashSend'>,
  input: PmgDelivery
): PmgDeliveryResult {
  try {
    const delivery = PmgDeliverySchema.parse(input)
    const sender = runtime.resolveSender(delivery.runId)
    if (!senderMatches(sender, delivery.runId)) return { state: 'hold', reason: 'authority' }
    const journal = runtime.receipts.getMutationReceipt(JOURNAL_CALLER, delivery.runId)
    if (!journal || journal.method !== JOURNAL_METHOD || journal.payload_hash !== hashCanonical(delivery)) {
      return { state: 'hold', reason: 'receipt_unknown' }
    }
    const intent = IntentSchema.parse(JSON.parse(journal.receipt ?? 'null'))
    const params: PmgSendParams = {
      from: sender.from,
      to: `orca_session_id:${PMG_OWNER.sessionId}`,
      subject: 'PMG intake disposition',
      body: JSON.stringify(delivery),
      type: 'status'
    }
    if (
      intent.callerFingerprint !== sender.callerFingerprint ||
      intent.payloadHash !== runtime.hashSend(params) ||
      hashCanonical(intent.params) !== hashCanonical(params)
    ) {
      return { state: 'hold', reason: 'receipt_mismatch' }
    }
    const receipt = runtime.receipts.getMutationReceipt(intent.callerFingerprint, intent.requestId)
    if (!receipt || receipt.state !== 'completed' || receipt.method !== SEND_METHOD ||
      receipt.payload_hash !== intent.payloadHash) return { state: 'hold', reason: 'receipt_unknown' }
    return acceptedReceipt(receipt.receipt, params)
  } catch {
    return { state: 'hold', reason: 'receipt_unknown' }
  }
}
