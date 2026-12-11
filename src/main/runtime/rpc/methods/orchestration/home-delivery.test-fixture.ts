import { expect } from 'vitest'
import {
  resultOf,
  type SessionCallerHarness
} from '../../orchestration/callers/session.test-fixture'

export async function proveFakeHomeDelivery({
  h,
  selection,
  counts,
  prebind,
  call,
  startParams
}: {
  h: SessionCallerHarness
  selection: { target: string }
  counts: () => unknown
  prebind: () => Promise<string>
  call: (method: string, params: Record<string, unknown>) => Promise<unknown>
  startParams: (task: string) => Record<string, unknown>
}) {
  const task = await prebind()
  const first = resultOf(await call('orchestration.workerStart', startParams(task)))
  const id = String(first.dispatchId)
  h.db.db
    .exec(`CREATE TABLE fake_delivery_intents (dispatch TEXT,kind TEXT,receipt TEXT,PRIMARY KEY(dispatch,kind));
      CREATE TABLE fake_delivery_calls (dispatch TEXT,kind TEXT,target TEXT,PRIMARY KEY(dispatch,kind));`)
  const deliver = (reply: Record<string, unknown>, kind: string, loseAck = false) => {
    if (reply.state !== 'ready' || reply.dispatchId !== id) {
      return 'held'
    }
    h.db.db.exec('BEGIN IMMEDIATE')
    const prior = h.db.db
      .prepare('SELECT receipt FROM fake_delivery_intents WHERE dispatch=? AND kind=?')
      .get(id, kind)
    if (prior) {
      h.db.db.exec('COMMIT')
      return prior.receipt ?? 'held'
    }
    h.db.db.prepare('INSERT INTO fake_delivery_intents VALUES (?,?,NULL)').run(id, kind)
    h.db.db.exec('COMMIT')
    h.db.db
      .prepare('INSERT INTO fake_delivery_calls VALUES (?,?,?)')
      .run(id, kind, selection.target)
    if (loseAck) {
      return 'held'
    }
    const receipt = `fake-${kind}-receipt`
    h.db.db
      .prepare('UPDATE fake_delivery_intents SET receipt=? WHERE dispatch=? AND kind=?')
      .run(receipt, id, kind)
    return receipt
  }
  expect(deliver(first, 'report')).toBe('fake-report-receipt')
  h.db.settleWorkerReport({
    taskId: task,
    dispatchId: id,
    outcome: 'succeeded',
    result: 'Synthetic business completion'
  })
  expect(deliver(first, 'comment')).toBe('fake-comment-receipt')
  expect(deliver(first, 'Home', true)).toBe('held')
  for (let i = 0; i < 3; i++) {
    const replay = resultOf(await call('orchestration.workerStart', startParams(task)))
    expect(deliver(replay, 'report')).toBe('fake-report-receipt')
    expect(deliver(replay, 'comment')).toBe('fake-comment-receipt')
    expect(deliver(replay, 'Home')).toBe('held')
  }
  expect(h.db.getTask(task)?.status).toBe('completed')
  expect(
    h.db.db.prepare("SELECT receipt FROM fake_delivery_intents WHERE kind='Home'").get()?.receipt
  ).toBeNull()
  expect(Number(h.db.db.prepare('SELECT count(*) n FROM fake_delivery_calls').get()!.n)).toBe(3)
  expect(counts()).toEqual({
    tasks: 1,
    admissions: 1,
    dispatches: 1,
    launches: 1,
    startReceipts: 1
  })
}
