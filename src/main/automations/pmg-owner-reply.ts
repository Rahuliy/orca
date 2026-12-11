import * as z from 'zod'
import { readAnswerSenderSnapshot } from '../../shared/agent-session/journal/answer-sender-snapshot'
import { PMG_OWNER } from '../../shared/automations/pmg-fixed-action'
import type { OrchestrationDb } from '../runtime/orchestration/db/orchestration-db'
import type { PmgDelivery, PmgDeliveryRuntime } from './pmg-native-delivery'
import { PmgDeliverySchema, inspectPmgDelivery } from './pmg-native-delivery'
import type { MessageRow } from '../runtime/orchestration/db/orchestration-records'
import type { OrchestrationSessionCaller } from '../runtime/orchestration/addressing/orchestration-caller-identity'

const OwnerEvidence = z.object({
  pmgOwner: z.strictObject({
    botId: z.literal(PMG_OWNER.botId),
    sessionId: z.literal(PMG_OWNER.sessionId)
  })
})

export function capturePmgOwnerReply(
  original: MessageRow,
  caller: OrchestrationSessionCaller | undefined,
  ownerBotId: string | undefined
): string | undefined {
  if (
    ownerBotId !== PMG_OWNER.botId ||
    caller?.sessionId !== PMG_OWNER.sessionId ||
    caller.orcaSessionId !== PMG_OWNER.sessionId ||
    original.to_handle !== `orca_session_id:${PMG_OWNER.sessionId}` ||
    original.subject !== 'PMG intake disposition' ||
    original.body.length > 2048
  ) {
    return undefined
  }
  try {
    if (!PmgDeliverySchema.safeParse(JSON.parse(original.body)).success) {
      return undefined
    }
    return JSON.stringify({
      version: 1,
      sender: {
        party: {
          address: `orca_session_id:${PMG_OWNER.sessionId}`,
          orcaSessionId: caller.sessionId,
          terminalHandle: null
        },
        name: null
      },
      pmgOwner: { botId: ownerBotId, sessionId: caller.sessionId }
    })
  } catch {
    return undefined
  }
}

const AckSchema = z.strictObject({
  version: z.literal(1),
  action: z.literal('pmg-intake-disposition/v1'),
  releaseItemUid: z.literal(PMG_OWNER.releaseItemUid),
  runId: z.uuid(),
  runDigest: z.string().regex(/^[a-f0-9]{64}$/),
  artifactDigest: z.string().regex(/^[a-f0-9]{64}$/),
  deliveryBindingSha256: z.string().regex(/^[a-f0-9]{64}$/),
  acceptedMessageId: z.string().min(1).max(256),
  outcome: z.enum(['acknowledged', 'rejected'])
})

export type PmgOwnerReply =
  | { state: 'hold' }
  | { state: 'acknowledged' | 'rejected'; replyMessageId: string }

type PmgMessageReadback = {
  getMessageById: OmitThisParameter<OrchestrationDb['getMessageById']>
}

export function pmgMessageReadback(db: OrchestrationDb): PmgMessageReadback {
  return { getMessageById: db.getMessageById.bind(db) }
}

// No RPC publishes snapshots or takes a sender assertion; only runtime-owned stored rows are read.
export function readPmgOwnerReply(args: {
  db: PmgMessageReadback
  runtime: Pick<PmgDeliveryRuntime, 'receipts' | 'resolveSender' | 'hashSend'>
  delivery: PmgDelivery
  acceptedMessageId: string
  replyMessageId: string
}): PmgOwnerReply {
  try {
    const { delivery } = args
    if (
      !PmgDeliverySchema.safeParse(delivery).success ||
      !z.string().min(1).max(256).safeParse(args.acceptedMessageId).success ||
      !z.string().min(1).max(256).safeParse(args.replyMessageId).success
    ) {
      return { state: 'hold' }
    }
    const accepted = inspectPmgDelivery(args.runtime, delivery)
    if (accepted.state !== 'accepted' || accepted.messageId !== args.acceptedMessageId) {
      return { state: 'hold' }
    }
    const sender = args.runtime.resolveSender(delivery.runId)
    if (
      !sender ||
      sender.actionId !== delivery.action.kind ||
      sender.runId !== delivery.runId ||
      sender.principal !== delivery.action.principal
    ) {
      return { state: 'hold' }
    }
    const original = args.db.getMessageById(args.acceptedMessageId)
    const reply = args.db.getMessageById(args.replyMessageId)
    if (
      !original ||
      !reply ||
      original.id === reply.id ||
      original.from_handle !== sender.from ||
      original.to_handle !== `orca_session_id:${PMG_OWNER.sessionId}` ||
      original.subject !== 'PMG intake disposition' ||
      original.body !== JSON.stringify(delivery) ||
      reply.reply_to !== original.id ||
      reply.from_handle !== `orca_session_id:${PMG_OWNER.sessionId}` ||
      reply.to_handle !== original.from_handle ||
      reply.body.length > 2048 ||
      !reply.answer_sender_snapshot ||
      reply.answer_sender_snapshot.length > 4096
    ) {
      return { state: 'hold' }
    }
    const authenticated = readAnswerSenderSnapshot(reply.answer_sender_snapshot)
    const owner = OwnerEvidence.safeParse(JSON.parse(reply.answer_sender_snapshot ?? 'null'))
    if (
      !owner.success ||
      authenticated?.party.orcaSessionId !== PMG_OWNER.sessionId ||
      authenticated.party.address !== `orca_session_id:${PMG_OWNER.sessionId}`
    ) {
      return { state: 'hold' }
    }
    const ack = AckSchema.safeParse(JSON.parse(reply.body))
    if (
      !ack.success ||
      ack.data.acceptedMessageId !== original.id ||
      ack.data.runId !== delivery.runId ||
      ack.data.runDigest !== delivery.runDigest ||
      ack.data.artifactDigest !== delivery.artifactDigest ||
      ack.data.deliveryBindingSha256 !== delivery.action.deliveryBindingSha256
    ) {
      return { state: 'hold' }
    }
    return { state: ack.data.outcome, replyMessageId: reply.id }
  } catch {
    return { state: 'hold' }
  }
}
