import { afterAll, beforeAll, expect, it, vi } from 'vitest'
import { mkdirSync } from 'node:fs'
import { resolve } from 'node:path'
import { setAppEnvironment } from '../../src/shared/app-lifecycle/app-environment'
import { createNodeServiceEnvironment } from '../../src/main/backend/node-service-environment'

const profile = resolve('.pmg-review/v4/rpc-fixture-profile')
mkdirSync(profile, { recursive: true })
const host = createNodeServiceEnvironment({
  getPath: (name) => resolve(profile, name),
  getAppPath: () => profile,
  getVersion: () => '0.0.0-pmg-synthetic',
  isPackaged: () => false,
  getCliLauncherPath: () => null
})
setAppEnvironment(host.environment)
let db: import('../../src/main/runtime/orchestration/db/orchestration-db').OrchestrationDb
let runtime: import('../../src/main/runtime/orca-runtime').OrcaRuntimeService
let method: typeof import('../../src/main/runtime/rpc/methods/orchestration/messaging/reply-method').ORCHESTRATION_REPLY_METHOD
let executor: import('../../src/main/runtime/rpc/orchestration/mutations/orchestration-mutation-executor').OrchestrationMutationExecutor
let runId: string
beforeAll(async () => {
  const [{OrchestrationDb}, {OrcaRuntimeService}, {ORCHESTRATION_REPLY_METHOD}, {OrchestrationMutationExecutor}] = await Promise.all([
    import('../../src/main/runtime/orchestration/db/orchestration-db'),
    import('../../src/main/runtime/orca-runtime'),
    import('../../src/main/runtime/rpc/methods/orchestration/messaging/reply-method'),
    import('../../src/main/runtime/rpc/orchestration/mutations/orchestration-mutation-executor')
  ])
  db = new OrchestrationDb(':memory:')
  runtime = new OrcaRuntimeService(null)
  runtime.setOrchestrationDb(db)
  vi.spyOn(runtime, 'notifyMessageArrived').mockImplementation(() => undefined)
  method = ORCHESTRATION_REPLY_METHOD
  executor = new OrchestrationMutationExecutor(runtime)
  runId = db.createRun({ objective: 'source-free transaction fixture', coordinatorHandle: 'fixture_sender', coordinatorPaneKey: null }).id
})
afterAll(() => { db?.close(); host.runQuitHandlers(); vi.restoreAllMocks() })
function original() {
  return db.insertMessage({ from: 'fixture_sender', to: 'fixture_recipient', subject: 'synthetic', body: 'source-free', runId })
}
function invoke(id: string, requestId: string, body = 'synthetic reply') {
  const params = { id, body, from: 'fixture_recipient' }
  return executor.run({ id: requestId, authToken: 'synthetic-local', method: 'orchestration.reply', orchestrationRequestId: requestId, params }, params,
    (mutation) => method.handler(params, { runtime, recordMutationReceipt: mutation?.recordReceipt, orchestrationMutation: mutation?.identity, replayedMutationReceipt: mutation?.replayedReceipt }))
}
it('commits actual reply_to and read mark, then replays the original native receipt without a second commit', async () => {
  const ask = original()
  const result = await invoke(ask.id, '11111111-1111-4111-8111-111111111111')
  const before = db.db.prepare('SELECT COUNT(*) AS n FROM messages WHERE reply_to = ?').get(ask.id)
  expect(before).toEqual({ n: 1 })
  expect(db.db.prepare('SELECT read FROM messages WHERE id = ?').get(ask.id)).toEqual({ read: 1 })
  expect(db.getAllMessagesForHandle(`run:${runId}`).filter(m => m.reply_to === ask.id)).toHaveLength(1)
  await invoke(ask.id, '11111111-1111-4111-8111-111111111111')
  expect(db.db.prepare('SELECT COUNT(*) AS n FROM messages WHERE reply_to = ?').get(ask.id)).toEqual(before)
  expect(result).toBeDefined()
})
it('rolls back actual insertion when the read-mark transaction fails', async () => {
  const ask = original()
  db.db.exec(`CREATE TRIGGER pmg_fixture_refuse_read BEFORE UPDATE OF read ON messages WHEN NEW.read = 1 BEGIN SELECT RAISE(ABORT, 'synthetic read refusal'); END`)
  try { await expect(invoke(ask.id, '22222222-2222-4222-8222-222222222222')).rejects.toThrow('synthetic read refusal') }
  finally { db.db.exec('DROP TRIGGER pmg_fixture_refuse_read') }
  expect(db.db.prepare('SELECT COUNT(*) AS n FROM messages WHERE reply_to = ?').get(ask.id)).toEqual({ n: 0 })
  expect(db.db.prepare('SELECT read FROM messages WHERE id = ?').get(ask.id)).toEqual({ read: 0 })
})
it('refuses changed input under the original caller/request identity without another commit', async () => {
  const ask = original()
  await invoke(ask.id, '33333333-3333-4333-8333-333333333333')
  await expect(invoke(ask.id, '33333333-3333-4333-8333-333333333333', 'changed')).rejects.toThrow('different input')
  expect(db.db.prepare('SELECT COUNT(*) AS n FROM messages WHERE reply_to = ?').get(ask.id)).toEqual({ n: 1 })
})
