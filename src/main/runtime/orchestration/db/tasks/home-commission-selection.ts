import {
  AdmittedHomeTaskSelection,
  type AdmittedHomeTaskSelectionInput,
  type HomeTaskCommissionInput
} from '../../../../../shared/rpc-contract/orchestration/home-task-commission'
import type { OrchestrationDb } from '../orchestration-db'
import { OrchestrationError } from '../../orchestration-error'

export const HOME_COMMISSION_SELECTION_SCHEMA_SQL = `
CREATE TABLE IF NOT EXISTS home_commission_selections (
  logical_key TEXT PRIMARY KEY, request_id TEXT NOT NULL UNIQUE,
  caller_fingerprint TEXT NOT NULL, mutation_request_id TEXT NOT NULL, payload_hash TEXT NOT NULL
);`

type SelectionRow = {
  logical_key: string
  request_id: string
  caller_fingerprint: string
  mutation_request_id: string
  payload_hash: string
}
type SelectionMutation = {
  callerFingerprint: string
  requestId: string
  method: string
  payloadHash: string
}

function holdSelection(message: string): never {
  throw new OrchestrationError('operation_unknown', message, { effectsApplied: false })
}

function homeSelectionByKey(db: OrchestrationDb, key: string): SelectionRow | undefined {
  // oxlint-disable-next-line typescript/consistent-type-assertions -- SAFETY: the native selection schema fixes these five non-null TEXT columns.
  return db.db
    .prepare('SELECT * FROM home_commission_selections WHERE logical_key = ?')
    .get(key) as SelectionRow | undefined
}

export function readHomeTaskSelection(db: OrchestrationDb, commission: HomeTaskCommissionInput) {
  const selectedRow = homeSelectionByKey(db, commission.key)
  const request = db.getBotRequest(commission.request)
  const message = db.getMessageById(commission.request)
  let record: unknown
  try {
    record = JSON.parse(request?.record ?? 'null')?.homeCommission
  } catch {
    /* invalid authority holds */
  }
  const selected = AdmittedHomeTaskSelection.safeParse(record)
  if (
    !selectedRow ||
    selectedRow.request_id !== commission.request ||
    !selected.success ||
    request?.purpose !== 'handoff' ||
    message?.type !== 'handoff' ||
    selected.data.key !== commission.key ||
    selected.data.target !== commission.target ||
    message.to_handle !== selected.data.recipientMailbox
  ) {
    holdSelection(
      'Missing or mismatched native reserved Home selection and exact delivered recipient; hold before effects.'
    )
  }
  const receipt = db.getMutationReceipt(
    selectedRow.caller_fingerprint,
    selectedRow.mutation_request_id
  )
  let acceptedMessage: unknown
  try {
    acceptedMessage = JSON.parse(receipt?.receipt ?? 'null')?.message?.id
  } catch {
    /* invalid receipt holds */
  }
  if (
    receipt?.state !== 'completed' ||
    receipt.method !== 'orchestration.send' ||
    receipt.payload_hash !== selectedRow.payload_hash ||
    acceptedMessage !== commission.request
  ) {
    holdSelection(
      'Original Home handoff receipt is unknown or mismatched; do not redeliver or select another coordinator.'
    )
  }
  return { ...selected.data, botId: request.to_bot_id }
}

/** Called inside native bot-request admission's savepoint, before the mail is inserted. */
export function reserveHomeCommission(
  db: OrchestrationDb,
  selection: AdmittedHomeTaskSelectionInput,
  botId: string,
  requestId: string | undefined,
  mutation: SelectionMutation | undefined,
  record: string
): string | undefined {
  if (!requestId || !mutation || mutation.method !== 'orchestration.send') {
    holdSelection('Keyed handoff selection requires native durable send authority.')
  }
  let stamped: unknown
  try {
    stamped = JSON.parse(record)?.homeCommission
  } catch {
    /* invalid native record holds */
  }
  const parsed = AdmittedHomeTaskSelection.safeParse(stamped)
  if (
    !parsed.success ||
    AdmittedHomeTaskSelection.keyof().options.some((key) => parsed.data[key] !== selection[key])
  ) {
    holdSelection('The actual native handoff record must carry this exact Home selection.')
  }
  const existing = homeSelectionByKey(db, selection.key)
  if (existing) {
    const original = readHomeTaskSelection(db, { ...selection, request: existing.request_id })
    if (
      original.botId !== botId ||
      original.recipientSessionId !== selection.recipientSessionId ||
      original.recipientMailbox !== selection.recipientMailbox ||
      original.recipientRunId !== selection.recipientRunId
    ) {
      holdSelection(
        'This logical commission already selected another exact recipient or Run; no new handoff was delivered.'
      )
    }
    return existing.request_id
  }
  db.db
    .prepare(`INSERT INTO home_commission_selections
    (logical_key,request_id,caller_fingerprint,mutation_request_id,payload_hash) VALUES (?,?,?,?,?)`)
    .run(
      selection.key,
      requestId,
      mutation.callerFingerprint,
      mutation.requestId,
      mutation.payloadHash
    )
  return undefined
}

export function isHomeCommissionRequest(
  db: OrchestrationDb,
  requestId: string | undefined
): boolean {
  if (!requestId) {
    return false
  }
  if (
    db.db.prepare('SELECT 1 FROM home_commission_selections WHERE request_id = ?').get(requestId)
  ) {
    return true
  }
  try {
    return JSON.parse(db.getBotRequest(requestId)?.record ?? 'null')?.homeCommission !== undefined
  } catch {
    return false
  }
}
