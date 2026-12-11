import type { NativeHomeProofState } from './home-task-admission.test-fixture'
import type { startLocalWorker } from './worker/start/local-worker-start'
import { mkdtempSync, writeFileSync, mkdirSync, copyFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, basename } from 'node:path'
import { afterAll, afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const state = vi.hoisted((): NativeHomeProofState => ({ host: { current: null }, fault: '' }))
vi.mock(
  '../../../../native-chat/agent-session-wire/host/structured-agent-session-registry',
  () => ({
    getStructuredAgentSessionHost: () => state.host.current,
    onStructuredAgentSessionHostChanged: () => () => {}
  })
)
// Unrelated base syntax defect; activation is outside this offline authority proof.
vi.mock('../../../../managed-server/activation/orcad-installed-activation', () => ({
  ORCAD_ACTIVATION_POLICY_REFUSED_CODE: 'orcad_activation_policy_refused',
  activateInstalledOrcad: () => {
    throw new Error('Activation is forbidden in this proof')
  }
}))
vi.mock('./worker/start/local-worker-start', () => ({
  startLocalWorker: async (args: Parameters<typeof startLocalWorker>[0]) => {
    const { fakeNativeWorkerPlacement } = await import('./home-task-admission.test-fixture')
    return fakeNativeWorkerPlacement(args, state)
  }
}))

// All native DB/session fixtures are selected after this private path exists; no profile is opened.
const privateRoot = mkdtempSync(join(tmpdir(), 'orca-native-home-admission-'))
const proofOutput = process.env.ORCA_HOME_PROOF_OUTPUT
const { fixtureRecordId, homeFixtureHost, setHomeJournalFixture } =
  await import('./home-session.test-fixture')
const { createSessionCallerHarness, orchestrationRequest, sessionRecord, resultOf } =
  await import('../../orchestration/callers/session.test-fixture')
const { makeTestBot } = await import('../../../../bots/bot.test-fixture')
const { folderWorkspaceKey } =
  await import('../../../../../shared/workspace/identity/workspace-scope')
const { runningTurnReads } = await import('./federation/sending-bot-turn.test-fixture')
const { homeTaskByKey } = await import('../../../orchestration/db/tasks/home-task-admission')
const { OrchestrationDb } = await import('../../../orchestration/db/orchestration-db')

const { testOrcaSessionId } =
  await import('../../../../../shared/agent-session/identity/orca-session-address-test-fixture')
const SOURCE = testOrcaSessionId('11111111-1111-4111-8111-111111111111')
const SELECTED = testOrcaSessionId('22222222-2222-4222-8222-222222222222')
const OTHER = testOrcaSessionId('33333333-3333-4333-8333-333333333333')
const DEFAULT_HOME = testOrcaSessionId('44444444-4444-4444-8444-444444444444')
const selection = { key: 'synthetic/Home/commission', target: 'synthetic-canonical-target' }
let h: ReturnType<typeof createSessionCallerHarness>
let run: string
let otherRun: string
let request: string
let ordinal = 0
let databasePath: string
const evidence: { databasePath: string; [key: string]: unknown }[] = []
const ownerOpener = {
  kind: 'message',
  role: 'user',
  blocks: [{ type: 'text', text: 'Synthetic commission' }]
}

async function call(
  method: string,
  params: Record<string, unknown>,
  sessionId = SELECTED,
  requestId?: string
) {
  return h.dispatch(orchestrationRequest(method, params, { sessionId, requestId }))
}
function counts() {
  const count = (table: string) =>
    Number(h.db.db.prepare(`SELECT count(*) n FROM ${table}`).get()?.n)
  return {
    tasks: count('tasks'),
    admissions: count('home_task_admissions'),
    dispatches: count('dispatch_contexts'),
    launches: count('fake_launches'),
    startReceipts: count("mutation_receipts WHERE method='orchestration.workerStart'")
  }
}
async function admit(patch: Record<string, unknown> = {}, session = SELECTED) {
  return call(
    'orchestration.taskCreate',
    { spec: 'Synthetic work', run, homeCommission: { request, ...selection }, ...patch },
    session
  )
}
const runOf = (reply: unknown) => fixtureRecordId(resultOf(reply).run)

async function prebind() {
  const response = resultOf(await admit())
  return fixtureRecordId(response.task)
}
function startParams(task: string) {
  return {
    task,
    run,
    from: `orca_session_id:${SELECTED}`,
    agent: 'codex',
    worktree: 'folder:synthetic-provider',
    homeCommission: { request, ...selection }
  }
}
async function commission() {
  const result = resultOf(
    await call(
      'orchestration.send',
      {
        to: 'bot:Receiver',
        chat: SELECTED,
        type: 'handoff',
        subject: 'Synthetic work',
        body: 'Synthetic commission only',
        homeSelection: selection
      },
      SOURCE
    )
  )
  return fixtureRecordId(result.message)
}

beforeEach(async () => {
  state.fault = ''
  state.accepted = undefined
  state.wait = undefined
  databasePath = join(privateRoot, `${++ordinal}.sqlite`)
  h = createSessionCallerHarness(state.host, undefined, databasePath)
  h.db.db.exec('CREATE TABLE fake_launches (dispatch_id TEXT PRIMARY KEY)')
  const bot = makeTestBot({ name: 'Receiver', agent: 'claude', chatSessionId: DEFAULT_HOME })
  const homeWorkspace = folderWorkspaceKey(bot.folderWorkspaceId)
  for (const id of [SELECTED, OTHER, DEFAULT_HOME]) {
    h.records.set(id, sessionRecord(id, { location: { workspaceId: homeWorkspace } }))
  }
  h.records.set(
    SOURCE,
    sessionRecord(SOURCE, { location: { workspaceId: 'folder:synthetic-customer-Home' } })
  )
  Object.assign(homeFixtureHost(state.host.current), {
    journalReads: runningTurnReads(ownerOpener),
    conversation: async () => ({
      journal: { queuedMessages: { failureHolds: async () => false } }
    }),
    captureAgentStartDestination: async () => null
  })
  vi.spyOn(h.runtime.bots, 'list').mockReturnValue([bot])
  vi.spyOn(h.runtime.bots, 'enabled').mockReturnValue(true)
  vi.spyOn(h.runtime, 'notifyMessageArrived').mockImplementation(() => {})
  run = runOf(await call('orchestration.runCreate', { objective: 'Synthetic selected' }))
  otherRun = runOf(await call('orchestration.runCreate', { objective: 'Synthetic other' }, OTHER))
  request = await commission()
})
afterEach(() => {
  evidence.push({
    test: expect.getState().currentTestName,
    databasePath,
    ...counts(),
    bindingRows: h.db.db.prepare('SELECT * FROM home_task_admissions').all(),
    selectionRows: h.db.db.prepare('SELECT * FROM home_commission_selections').all()
  })
  h.close()
  vi.restoreAllMocks()
  vi.unstubAllEnvs()
})
afterAll(() => {
  writeFileSync(join(privateRoot, 'evidence.json'), JSON.stringify(evidence, null, 2), {
    mode: 0o600
  })
  console.info(`NATIVE_HOME_EVIDENCE=${privateRoot}`)
  if (proofOutput) {
    mkdirSync(proofOutput, { recursive: true, mode: 0o700 })
    for (const row of evidence) {
      const path = row.databasePath
      copyFileSync(path, join(proofOutput, basename(path)))
    }
    copyFileSync(join(privateRoot, 'evidence.json'), join(proofOutput, 'evidence.json'))
  }
})

describe('native selected Home commission admission and dispatch', () => {
  it('keeps one fake report/comment/Home attempt per recovered Dispatch and separates native business completion from unknown Home delivery', async () => {
    const { proveFakeHomeDelivery } = await import('./home-delivery.test-fixture')
    await proveFakeHomeDelivery({ h, selection, counts, prebind, call, startParams })
  })

  it('keeps unkeyed-before-keyed and two different keyed commissions with identical text attached to their exact persisted messages', async () => {
    const text = {
      to: 'bot:Receiver',
      chat: SELECTED,
      type: 'handoff',
      subject: 'Same text',
      body: 'Synthetic identical text'
    }
    const ordinary = resultOf(await call('orchestration.send', text, SOURCE))
    const ids: string[] = []
    for (const key of ['synthetic-text-key-1', 'synthetic-text-key-2']) {
      const receipt = resultOf(
        await call('orchestration.send', { ...text, homeSelection: { ...selection, key } }, SOURCE)
      )
      const id = fixtureRecordId(receipt.message)
      ids.push(id)
      expect(id).not.toBe(fixtureRecordId(ordinary.message))
      const reserved = h.db.db
        .prepare('SELECT * FROM home_commission_selections WHERE logical_key=?')
        .get(key)!
      expect(reserved.request_id).toBe(id)
      expect(h.db.getMessageById(id)?.body).toBe(text.body)
      expect(JSON.parse(h.db.getBotRequest(id)!.record).homeCommission).toMatchObject({
        key,
        recipientSessionId: SELECTED
      })
      const original = h.db.getMutationReceipt(
        String(reserved.caller_fingerprint),
        String(reserved.mutation_request_id)
      )!
      expect(original.state).toBe('completed')
      expect(JSON.parse(original.receipt!).message.id).toBe(id)
    }
    expect(ids[0]).not.toBe(ids[1])
    expect(counts()).toMatchObject({ tasks: 0, admissions: 0, dispatches: 0, launches: 0 })
  })

  it('rolls back a fresh selection and its message together if the native handoff record cannot be stored', async () => {
    const messageCount = Number(h.db.db.prepare('SELECT count(*) n FROM messages').get()!.n)
    h.db.db.exec(
      "CREATE TRIGGER reject_keyed_record BEFORE INSERT ON bot_requests BEGIN SELECT RAISE(ABORT,'synthetic handoff record interruption'); END"
    )
    expect(
      await call(
        'orchestration.send',
        {
          to: 'bot:Receiver',
          chat: SELECTED,
          type: 'handoff',
          subject: 'Rollback selection',
          homeSelection: { ...selection, key: 'synthetic-rollback-selection' }
        },
        SOURCE
      )
    ).toMatchObject({ ok: false })
    expect(
      h.db.db
        .prepare('SELECT 1 FROM home_commission_selections WHERE logical_key=?')
        .get('synthetic-rollback-selection')
    ).toBeUndefined()
    expect(Number(h.db.db.prepare('SELECT count(*) n FROM messages').get()!.n)).toBe(messageCount)
    expect(counts()).toMatchObject({ tasks: 0, admissions: 0, dispatches: 0, launches: 0 })
  })
  it('keeps an acknowledged native selection after lost sender acknowledgement, without a second notification', async () => {
    h.db.db.exec('CREATE TABLE fake_selection_notifications (mailbox TEXT, kind TEXT)')
    vi.spyOn(h.runtime, 'notifyMessageArrived').mockImplementationOnce((mailbox, kind) => {
      h.db.db
        .prepare('INSERT INTO fake_selection_notifications VALUES (?,?)')
        .run(mailbox, kind ?? 'unknown')
      throw new Error('Synthetic lost acknowledgement after durable selection receipt')
    })
    const chosen = { ...selection, key: 'synthetic-send-ack-loss' }
    const params = {
      to: 'bot:Receiver',
      chat: SELECTED,
      type: 'handoff',
      subject: 'Ack loss',
      homeSelection: chosen
    }
    expect(await call('orchestration.send', params, SOURCE)).toMatchObject({ ok: false })
    const id = String(
      h.db.db
        .prepare('SELECT request_id FROM home_commission_selections WHERE logical_key=?')
        .get(chosen.key)!.request_id
    )
    expect(resultOf(await call('orchestration.send', params, SOURCE))).toMatchObject({
      duplicate: true,
      message: { id }
    })
    expect(
      Number(h.db.db.prepare('SELECT count(*) n FROM fake_selection_notifications').get()!.n)
    ).toBe(1)
    expect(counts()).toMatchObject({ tasks: 0, admissions: 0, dispatches: 0, launches: 0 })
  })

  it('rolls back native Dispatch, worker, Task state and original receipt together when final keyed acceptance fails', async () => {
    const task = await prebind()
    h.db.db
      .exec(`CREATE TRIGGER interrupt_home_acceptance BEFORE UPDATE OF dispatch_id ON home_task_admissions
      BEGIN SELECT RAISE(ABORT, 'synthetic atomic acceptance interruption'); END`)
    expect(await call('orchestration.workerStart', startParams(task))).toMatchObject({ ok: false })
    expect(h.db.getTask(task)?.status).toBe('ready')
    expect(homeTaskByKey(h.db, selection.key)?.dispatch_id).toBeNull()
    expect(counts()).toEqual({
      tasks: 1,
      admissions: 1,
      dispatches: 0,
      launches: 0,
      startReceipts: 0
    })
  })

  it.each(['malformed', 'wrong-task', 'missing-checkpoint'])(
    'holds an accepted pending %s receipt without launching again',
    async (mode) => {
      const task = await prebind()
      state.fault = 'after-accept'
      expect(await call('orchestration.workerStart', startParams(task))).toMatchObject({
        ok: false
      })
      const bound = homeTaskByKey(h.db, selection.key)!
      h.db.checkpointPendingMutationReceipt({
        callerFingerprint: bound.caller_fingerprint!,
        requestId: bound.mutation_request_id!,
        method: 'orchestration.workerStart',
        payloadHash: bound.payload_hash!,
        receipt:
          mode === 'malformed'
            ? '{'
            : mode === 'missing-checkpoint'
              ? '{}'
              : JSON.stringify({
                  accepted: { taskId: 'task_wrong', dispatchId: bound.dispatch_id }
                })
      })
      expect(await call('orchestration.workerStart', startParams(task))).toMatchObject({
        ok: false
      })
      expect(counts()).toEqual({
        tasks: 1,
        admissions: 1,
        dispatches: 1,
        launches: 0,
        startReceipts: 1
      })
    }
  )
  it('reserves the trusted first handoff before either receiver can create a Task; later recipient and target drift cannot win', async () => {
    const sent = Number(h.db.db.prepare('SELECT count(*) n FROM bot_requests').get()!.n)
    for (const patch of [
      { chat: OTHER },
      { homeSelection: { ...selection, target: 'changed-target' } }
    ]) {
      expect(
        await call(
          'orchestration.send',
          {
            to: 'bot:Receiver',
            chat: SELECTED,
            type: 'handoff',
            subject: 'Synthetic independent handoff',
            homeSelection: selection,
            ...patch
          },
          SOURCE
        )
      ).toMatchObject({ ok: false })
    }
    expect(Number(h.db.db.prepare('SELECT count(*) n FROM bot_requests').get()!.n)).toBe(sent)
    expect(await admit({ run: otherRun }, OTHER)).toMatchObject({ ok: false })
    expect(counts()).toMatchObject({ tasks: 0, admissions: 0, dispatches: 0, launches: 0 })
    const replay = resultOf(
      await call(
        'orchestration.send',
        {
          to: 'bot:Receiver',
          chat: SELECTED,
          type: 'handoff',
          subject: 'Repeated authorized selection',
          homeSelection: selection
        },
        SOURCE
      )
    )
    expect(replay).toMatchObject({ duplicate: true, message: { id: request } })
    await prebind()
    expect(counts()).toMatchObject({ tasks: 1, admissions: 1, dispatches: 0, launches: 0 })
  })

  it('serializes competing native handoff admissions before Task admission and rejects the losing receiver even if it claims first', async () => {
    const raced = { ...selection, key: 'synthetic-raced-selection' }
    const answers = await Promise.all(
      [SELECTED, OTHER].map((chat) =>
        call(
          'orchestration.send',
          {
            to: 'bot:Receiver',
            chat,
            type: 'handoff',
            subject: 'Native selection race',
            homeSelection: raced
          },
          SOURCE
        )
      )
    )
    expect(answers.filter((answer) => answer.ok)).toHaveLength(1)
    const winner = answers[0].ok ? SELECTED : OTHER
    const loser = winner === SELECTED ? OTHER : SELECTED
    const native = resultOf(answers.find((answer) => answer.ok))
    const id = fixtureRecordId(native.message)
    const winnerRun = winner === SELECTED ? run : otherRun
    const loserRun = loser === SELECTED ? run : otherRun
    const homeCommission = { request: id, ...raced }
    expect(
      await call(
        'orchestration.taskCreate',
        { spec: 'Synthetic work', run: loserRun, homeCommission },
        loser
      )
    ).toMatchObject({ ok: false })
    expect(counts()).toMatchObject({ tasks: 0, admissions: 0, dispatches: 0, launches: 0 })
    resultOf(
      await call(
        'orchestration.taskCreate',
        { spec: 'Synthetic work', run: winnerRun, homeCommission },
        winner
      )
    )
    expect(counts()).toMatchObject({ tasks: 1, admissions: 1, dispatches: 0, launches: 0 })
  })

  it('holds an unknown original send receipt without redelivery or choosing another coordinator', async () => {
    h.db.db
      .exec(`CREATE TRIGGER interrupt_selection_receipt BEFORE UPDATE OF state ON mutation_receipts
      WHEN NEW.method='orchestration.send' BEGIN SELECT RAISE(ABORT, 'synthetic send completion interruption'); END`)
    const unknownSelection = { ...selection, key: 'synthetic-unknown-send' }
    const params = {
      to: 'bot:Receiver',
      chat: SELECTED,
      type: 'handoff',
      subject: 'Interrupted selection',
      homeSelection: unknownSelection
    }
    expect(await call('orchestration.send', params, SOURCE)).toMatchObject({ ok: false })
    const id = String(
      h.db.db
        .prepare('SELECT request_id FROM home_commission_selections WHERE logical_key=?')
        .get(unknownSelection.key)!.request_id
    )
    const messages = Number(h.db.db.prepare('SELECT count(*) n FROM bot_requests').get()!.n)
    expect(
      await call('orchestration.taskCreate', {
        spec: 'Synthetic work',
        run,
        homeCommission: { request: id, ...unknownSelection }
      })
    ).toMatchObject({ ok: false })
    expect(await call('orchestration.send', params, SOURCE)).toMatchObject({ ok: false })
    expect(Number(h.db.db.prepare('SELECT count(*) n FROM bot_requests').get()!.n)).toBe(messages)
    expect(counts()).toMatchObject({ tasks: 0, admissions: 0, dispatches: 0, launches: 0 })
  })
  it('carries real CLI flags and injected session evidence over private authenticated native IPC, refusing old runtimes', async () => {
    const { proveHomeCommissionCliEntry } = await import('./home-task-admission.test-fixture')
    await proveHomeCommissionCliEntry({
      h,
      privateRoot,
      SOURCE,
      SELECTED,
      OTHER,
      selection,
      run,
      otherRun,
      ownerOpener,
      counts
    })
  })

  it('recognizes only the current native keyed delivery when both legacy flags are forgotten, and holds ambiguity', async () => {
    const task = await prebind()
    const notice = (ids: string[]) => ({
      ...ownerOpener,
      from: {
        orchestration: {
          message: 'mail-notice',
          messages: ids.map((messageId) => ({ messageId }))
        }
      }
    })
    setHomeJournalFixture(state.host.current, notice([request]))
    expect(
      await call('orchestration.workerStart', {
        from: `orca_session_id:${SELECTED}`,
        spec: 'Forgot both flags',
        agent: 'codex'
      })
    ).toMatchObject({ ok: false })
    expect(counts()).toMatchObject({ tasks: 1, admissions: 1, dispatches: 0, launches: 0 })
    const keyedStart = startParams(task)
    setHomeJournalFixture(state.host.current, ownerOpener)
    const second = resultOf(
      await call(
        'orchestration.send',
        {
          to: 'bot:Receiver',
          chat: SELECTED,
          type: 'handoff',
          subject: 'Second synthetic commission',
          homeSelection: { ...selection, key: 'second-key' }
        },
        SOURCE
      )
    )
    setHomeJournalFixture(state.host.current, notice([request, fixtureRecordId(second.message)]))
    expect(await call('orchestration.workerStart', keyedStart)).toMatchObject({ ok: false })
    expect(counts()).toMatchObject({ tasks: 1, admissions: 1, dispatches: 0, launches: 0 })
    setHomeJournalFixture(state.host.current, ownerOpener)
    expect(
      resultOf(
        await call('orchestration.workerStart', {
          from: `orca_session_id:${SELECTED}`,
          spec: 'Ordinary unrelated current turn',
          agent: 'codex',
          worktree: 'folder:synthetic-provider'
        })
      ).state
    ).toBe('ready')
    expect(counts()).toMatchObject({ tasks: 2, admissions: 1, dispatches: 1, launches: 1 })
  })
  it('pins a customer Home source to the exact nondefault receiving session before any Task; refuses wrong same-bot first', async () => {
    const record = JSON.parse(h.db.getBotRequest(request)!.record).homeCommission
    expect(record).toMatchObject({
      ...selection,
      sourceSessionId: SOURCE,
      recipientSessionId: SELECTED,
      recipientRunId: run,
      recipientMailbox: `run:${run}`,
      sourceItemId: 'u1'
    })
    expect(await admit({ run: otherRun }, OTHER)).toMatchObject({ ok: false })
    for (const patch of [{ key: 'forged-key' }, { target: 'forged-target' }]) {
      expect(await admit({ homeCommission: { request, ...selection, ...patch } })).toMatchObject({
        ok: false
      })
    }
    expect(counts()).toMatchObject({ tasks: 0, admissions: 0, dispatches: 0, launches: 0 })
    const task = await prebind()
    expect(fixtureRecordId(resultOf(await admit()).task)).toBe(task)
    expect(counts()).toMatchObject({ tasks: 1, admissions: 1, dispatches: 0, launches: 0 })
  })

  it('refuses untrusted source turns, forged caller evidence, legacy recipient gaps and Run drift', async () => {
    setHomeJournalFixture(state.host.current, { ...ownerOpener, origin: 'connector' })
    expect(
      await call(
        'orchestration.send',
        {
          to: 'bot:Receiver',
          chat: SELECTED,
          type: 'handoff',
          subject: 'Untrusted',
          homeSelection: selection
        },
        SOURCE
      )
    ).toMatchObject({ ok: false })
    expect(
      await call(
        'orchestration.taskCreate',
        {
          spec: 'Synthetic',
          run,
          callerTerminalHandle: `orca_session_id:${SELECTED}`,
          homeCommission: { request, ...selection }
        },
        OTHER
      )
    ).toMatchObject({ ok: false })
    expect(
      await h.dispatch(
        orchestrationRequest('orchestration.taskCreate', {
          spec: 'Synthetic',
          run,
          homeCommission: { request, ...selection }
        })
      )
    ).toMatchObject({ ok: false })
    const secondRun = resultOf(
      await call('orchestration.runCreate', { objective: 'Another selected Run' })
    )
    const newRun = fixtureRecordId(secondRun.run)
    expect(await admit({ run: newRun })).toMatchObject({ ok: false })
    const nativeRecord = JSON.parse(h.db.getBotRequest(request)!.record)
    delete nativeRecord.homeCommission.recipientSessionId
    h.db.db
      .prepare('UPDATE bot_requests SET record=? WHERE message_id=?')
      .run(JSON.stringify(nativeRecord), request)
    expect(await admit()).toMatchObject({ ok: false })
    expect(counts()).toMatchObject({ tasks: 0, admissions: 0, dispatches: 0, launches: 0 })
  })

  it('refuses keyed inline specs, omitted context on a bound Task, linked-key bypass and immutable drift', async () => {
    const task = await prebind()
    const base = startParams(task)
    for (const patch of [
      { task: undefined, spec: 'new Task' },
      { task: 'task_wrong' },
      { run: otherRun },
      { homeCommission: { request, ...selection, target: 'changed' } },
      { homeCommission: undefined },
      { retryOf: 'ctx_wrong' },
      { on: 'synthetic-remote' }
    ]) {
      expect(await call('orchestration.workerStart', { ...base, ...patch })).toMatchObject({
        ok: false
      })
    }
    expect(
      await call('orchestration.workerStart', {
        from: base.from,
        spec: 'inline bypass',
        forQuestion: request,
        agent: 'codex'
      })
    ).toMatchObject({ ok: false })
    expect(await admit({ spec: 'changed spec' })).toMatchObject({ ok: false })
    expect(counts()).toMatchObject({
      tasks: 1,
      admissions: 1,
      dispatches: 0,
      launches: 0,
      startReceipts: 0
    })
  })

  it('replays real pending acceptance and completed public receipt after acknowledgement loss, with one launch', async () => {
    const task = await prebind()
    let release!: () => void
    const observed = new Promise<void>((resolve) => {
      state.accepted = resolve
    })
    state.wait = new Promise<void>((resolve) => {
      release = resolve
    })
    const pending = call(
      'orchestration.workerStart',
      startParams(task),
      SELECTED,
      'synthetic-original-start'
    )
    await observed
    const bound = homeTaskByKey(h.db, selection.key)!
    expect(
      h.db.getMutationReceipt(bound.caller_fingerprint!, bound.mutation_request_id!)?.state
    ).toBe('pending')
    expect(resultOf(await call('orchestration.workerStart', startParams(task)))).toMatchObject({
      dispatchId: bound.dispatch_id,
      taskId: task,
      state: 'outcome_unknown',
      mutation: { requestId: 'synthetic-original-start', replayed: true }
    })
    release()
    resultOf(await pending) // Discard the first public acknowledgement.
    expect(
      h.db.getMutationReceipt(bound.caller_fingerprint!, bound.mutation_request_id!)?.state
    ).toBe('completed')
    expect(resultOf(await call('orchestration.workerStart', startParams(task)))).toMatchObject({
      dispatchId: bound.dispatch_id,
      taskId: task,
      state: 'ready',
      mutation: { requestId: 'synthetic-original-start', replayed: true }
    })
    expect(
      await call(
        'orchestration.workerStart',
        { ...startParams(task), from: `orca_session_id:${OTHER}` },
        OTHER
      )
    ).toMatchObject({ ok: false })
    expect(counts()).toEqual({
      tasks: 1,
      admissions: 1,
      dispatches: 1,
      launches: 1,
      startReceipts: 1
    })
  })

  it.each(['after-accept', 'unknown', 'failed'])(
    'holds %s without another launch',
    async (fault) => {
      const task = await prebind()
      state.fault = fault
      const first = await call('orchestration.workerStart', startParams(task))
      if (fault === 'after-accept') {
        expect(first).toMatchObject({ ok: false })
      }
      const bound = homeTaskByKey(h.db, selection.key)!
      expect(bound.dispatch_id).toBeTruthy()
      const replay = await call('orchestration.workerStart', startParams(task))
      if (fault === 'after-accept') {
        expect(resultOf(replay)).toMatchObject({
          state: 'outcome_unknown',
          dispatchId: bound.dispatch_id
        })
      } else {
        expect(replay).toMatchObject({ ok: false })
      }
      expect(counts()).toEqual({
        tasks: 1,
        admissions: 1,
        dispatches: 1,
        launches: fault === 'after-accept' ? 0 : 1,
        startReceipts: 1
      })
    }
  )

  it.each([
    'invalid-json',
    'wrong-task',
    'wrong-dispatch',
    'wrong-run',
    'unknown',
    'wrong-request',
    'wrong-hash'
  ])('holds a %s completed native receipt', async (mode) => {
    const task = await prebind()
    resultOf(await call('orchestration.workerStart', startParams(task)))
    const bound = homeTaskByKey(h.db, selection.key)!
    const original = h.db.getMutationReceipt(bound.caller_fingerprint!, bound.mutation_request_id!)!
    const receipt = JSON.parse(original.receipt!)
    if (mode === 'wrong-task') {
      receipt.taskId = 'task_wrong'
    }
    if (mode === 'wrong-dispatch') {
      receipt.dispatchId = 'ctx_wrong'
    }
    if (mode === 'wrong-run') {
      receipt.runId = otherRun
    }
    if (mode === 'unknown') {
      receipt.state = 'outcome_unknown'
    }
    if (mode === 'wrong-request') {
      receipt.mutation.requestId = 'wrong-request'
    }
    h.db.completeMutationReceipt({
      callerFingerprint: bound.caller_fingerprint!,
      requestId: bound.mutation_request_id!,
      method: original.method,
      payloadHash: original.payload_hash,
      receipt: mode === 'invalid-json' ? '{' : JSON.stringify(receipt)
    })
    if (mode === 'wrong-hash') {
      h.db.db
        .prepare('UPDATE mutation_receipts SET payload_hash=? WHERE request_id=?')
        .run('wrong-hash', bound.mutation_request_id!)
    }
    expect(await call('orchestration.workerStart', startParams(task))).toMatchObject({ ok: false })
    expect(counts()).toEqual({
      tasks: 1,
      admissions: 1,
      dispatches: 1,
      launches: 1,
      startReceipts: 1
    })
  })

  it('uses a real second SQLite connection to prove atomic native claim rollback and unkeyed compatibility', async () => {
    const task = await prebind()
    const peer = new OrchestrationDb(databasePath)
    peer.db.exec('PRAGMA busy_timeout=0')
    const exec = h.db.db.exec.bind(h.db.db)
    let contended = false
    h.db.db.exec = (sql) => {
      const result = exec(sql)
      if (!contended && sql === 'BEGIN IMMEDIATE') {
        contended = true
        expect(() =>
          peer.createStartingWorkerDispatch({
            taskId: task,
            taskRunId: run,
            homeCommission: { request, ...selection },
            creator: { kind: 'session', orcaSessionId: SELECTED },
            maxDepth: 1,
            startOptions: {},
            mutationReceipt: {
              callerFingerprint: 'synthetic-peer',
              requestId: 'synthetic-race',
              method: 'orchestration.workerStart',
              payloadHash: 'synthetic-hash'
            }
          })
        ).toThrow(/locked/)
      }
      return result
    }
    try {
      resultOf(await call('orchestration.workerStart', startParams(task)))
    } finally {
      h.db.db.exec = exec
      peer.close()
    }
    expect(contended).toBe(true)
    expect(counts()).toEqual({
      tasks: 1,
      admissions: 1,
      dispatches: 1,
      launches: 1,
      startReceipts: 1
    })
    const unkeyed = resultOf(
      await call('orchestration.workerStart', {
        from: `orca_session_id:${SELECTED}`,
        spec: 'Unrelated synthetic work',
        forQuestion: 'msg_unrelated_advisory',
        agent: 'codex',
        worktree: 'folder:synthetic-provider'
      })
    )
    expect(unkeyed.state).toBe('ready')
    expect(counts()).toMatchObject({ tasks: 2, admissions: 1, dispatches: 2, launches: 2 })
  })
})
