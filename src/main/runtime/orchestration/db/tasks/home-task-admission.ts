import { readHomeTaskSelection, isHomeCommissionRequest } from './home-commission-selection'
export { readHomeTaskSelection, isHomeCommissionRequest } from './home-commission-selection'
import type { HomeTaskCommissionInput } from '../../../../../shared/rpc-contract/orchestration/home-task-commission'
import type { OrchestrationDb } from '../orchestration-db'
import type { createStartingWorkerDispatch } from '../worker-dispatch/worker-dispatch-start'
import { currentRunCoordinatorOrcaSessionId } from '../runs/run-coordinator-orca-session'
import { OrchestrationError } from '../../orchestration-error'

export const HOME_TASK_ADMISSION_SCHEMA_SQL = `
CREATE TABLE IF NOT EXISTS home_task_admissions (
  logical_key TEXT PRIMARY KEY, request_id TEXT NOT NULL UNIQUE, target TEXT NOT NULL,
  bot_id TEXT NOT NULL, owner_session_id TEXT NOT NULL, run_id TEXT NOT NULL,
  task_id TEXT NOT NULL UNIQUE, dispatch_id TEXT UNIQUE,
  caller_fingerprint TEXT, mutation_request_id TEXT, payload_hash TEXT
);`

export type HomeTaskAdmission = {
  logical_key: string
  request_id: string
  target: string
  bot_id: string
  owner_session_id: string
  run_id: string
  task_id: string
  dispatch_id: string | null
  caller_fingerprint: string | null
  mutation_request_id: string | null
  payload_hash: string | null
}

export function homeTaskByKey(db: OrchestrationDb, key: string): HomeTaskAdmission | undefined {
  // oxlint-disable-next-line typescript/consistent-type-assertions -- SAFETY: this table's schema defines every field; get returns undefined when absent.
  return db.db.prepare('SELECT * FROM home_task_admissions WHERE logical_key = ?').get(key) as
    | HomeTaskAdmission
    | undefined
}

export function homeTaskByTask(db: OrchestrationDb, taskId: string): HomeTaskAdmission | undefined {
  // oxlint-disable-next-line typescript/consistent-type-assertions -- SAFETY: this table's schema defines every field; the unique Task lookup returns at most one row.
  return db.db.prepare('SELECT * FROM home_task_admissions WHERE task_id = ?').get(taskId) as
    | HomeTaskAdmission
    | undefined
}

export function refuseHomeTask(message: string): never {
  throw new OrchestrationError('operation_unknown', message, { effectsApplied: false })
}

export function requireHomeTaskIdentity(
  db: OrchestrationDb,
  row: HomeTaskAdmission,
  commission: HomeTaskCommissionInput,
  owner: string,
  taskId?: string,
  runId?: string
): void {
  const selected = readHomeTaskSelection(db, commission)
  if (
    selected.recipientSessionId !== owner ||
    selected.botId !== row.bot_id ||
    (selected.recipientRunId !== null && selected.recipientRunId !== row.run_id) ||
    row.logical_key !== commission.key ||
    row.request_id !== commission.request ||
    row.target !== commission.target ||
    row.owner_session_id !== owner ||
    (taskId !== undefined && row.task_id !== taskId) ||
    (runId !== undefined && row.run_id !== runId)
  ) {
    refuseHomeTask('The keyed Home commission has another immutable owner, target, Run or Task.')
  }
  const run = db.getRun(row.run_id)
  if (
    !run ||
    currentRunCoordinatorOrcaSessionId(run) !== owner ||
    db.getTask(row.task_id)?.run_id !== row.run_id
  ) {
    refuseHomeTask('The keyed Home Task or native Run owner changed; hold this commission.')
  }
}

export function admitHomeTask(
  db: OrchestrationDb,
  commission: HomeTaskCommissionInput,
  home: { botId: string; owner: string; runId: string },
  task: { spec: string; taskTitle?: string; displayName?: string }
) {
  db.db.exec('BEGIN IMMEDIATE')
  try {
    const selected = readHomeTaskSelection(db, commission)
    if (
      selected.recipientSessionId !== home.owner ||
      selected.botId !== home.botId ||
      (selected.recipientRunId !== null && selected.recipientRunId !== home.runId)
    ) {
      refuseHomeTask('Only the recorded exact Home recipient and Run can admit this commission.')
    }
    const existing = homeTaskByKey(db, commission.key)
    if (existing) {
      requireHomeTaskIdentity(db, existing, commission, home.owner, undefined, home.runId)
      if (existing.bot_id !== home.botId) {
        refuseHomeTask('This commission belongs to another Home.')
      }
      if (db.getTask(existing.task_id)?.spec !== task.spec) {
        refuseHomeTask('The admitted Home Task spec is immutable.')
      }
      db.db.exec('COMMIT')
      return db.getTask(existing.task_id)!
    }
    const run = db.getRun(home.runId)
    if (!run || currentRunCoordinatorOrcaSessionId(run) !== home.owner) {
      refuseHomeTask('Home must coordinate the admitted Run.')
    }
    const request = db.getBotRequest(commission.request)
    if (
      request?.purpose !== 'handoff' ||
      request.to_bot_id !== home.botId ||
      !db.getMessageById(commission.request)
    ) {
      refuseHomeTask('A stored native handoff to this Home is required.')
    }
    const created = db.createTask({ ...task, runId: home.runId })
    db.db
      .prepare(`INSERT INTO home_task_admissions
      (logical_key,request_id,target,bot_id,owner_session_id,run_id,task_id) VALUES (?,?,?,?,?,?,?)`)
      .run(
        commission.key,
        commission.request,
        commission.target,
        home.botId,
        home.owner,
        home.runId,
        created.id
      )
    db.db.exec('COMMIT')
    return created
  } catch (error) {
    db.db.exec('ROLLBACK')
    throw error
  }
}

export function requireHomeTaskClaim(
  db: OrchestrationDb,
  params: Parameters<typeof createStartingWorkerDispatch>[0]
): HomeTaskAdmission | undefined {
  const row = params.taskId ? homeTaskByTask(db, params.taskId) : undefined
  if (!row && !params.homeCommission && !isHomeCommissionRequest(db, params.forMessageId)) {
    return undefined
  }
  const commission = params.homeCommission
  if (
    !row ||
    !commission ||
    params.taskSpec ||
    params.adoptTaskId ||
    params.retryOf ||
    params.followUpOf ||
    params.federation ||
    !params.mutationReceipt ||
    params.creator.kind !== 'session'
  ) {
    refuseHomeTask(
      'Keyed Home dispatch requires its exact prebound Task, native session and original mutation; no inline spec or retry.'
    )
  }
  requireHomeTaskIdentity(
    db,
    row,
    commission,
    params.creator.orcaSessionId,
    params.taskId,
    params.taskRunId
  )
  if (row.dispatch_id) {
    refuseHomeTask(
      'This Home commission already has an accepted Dispatch; read its original receipt.'
    )
  }
  return row
}

export function acceptHomeTaskClaim(
  db: OrchestrationDb,
  row: HomeTaskAdmission,
  dispatchId: string,
  receipt: NonNullable<Parameters<typeof createStartingWorkerDispatch>[0]['mutationReceipt']>
): void {
  const accepted = db.db
    .prepare(`UPDATE home_task_admissions SET dispatch_id = ?, caller_fingerprint = ?,
    mutation_request_id = ?, payload_hash = ? WHERE logical_key = ? AND dispatch_id IS NULL`)
    .run(
      dispatchId,
      receipt.callerFingerprint,
      receipt.requestId,
      receipt.payloadHash,
      row.logical_key
    )
  if (accepted.changes !== 1) {
    refuseHomeTask('Home acceptance changed; hold this commission.')
  }
}
