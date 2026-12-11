import { expect, vi } from 'vitest'
import type { startLocalWorker } from './worker/start/local-worker-start'
import type { SessionCallerHarness } from '../../orchestration/callers/session.test-fixture'
import type { OrcaSessionId } from '../../../../../shared/agent-session/identity/orca-session-address'
import { join } from 'node:path'
import { mkdirSync } from 'node:fs'
import { setHomeJournalFixture } from './home-session.test-fixture'

export type NativeHomeProofState = {
  host: { current: unknown }
  fault: string
  accepted?: () => void
  wait?: Promise<void>
}

export async function proveHomeCommissionCliEntry({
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
}: {
  h: SessionCallerHarness
  privateRoot: string
  SOURCE: OrcaSessionId
  SELECTED: OrcaSessionId
  OTHER: OrcaSessionId
  selection: { key: string; target: string }
  run: string
  otherRun: string
  ownerOpener: Record<string, unknown>
  counts: () => {
    tasks: number
    admissions: number
    dispatches: number
    launches: number
    startReceipts: number
  }
}) {
  selection = { ...selection, key: 'synthetic-cli-commission' }
  const { homeTaskByKey } = await import('../../../orchestration/db/tasks/home-task-admission')
  const { getStructuredAgentSessionHost } =
    await import('../../../../native-chat/agent-session-wire/host/structured-agent-session-registry')

  const { RuntimeRpcRequestAdmission } = await import('../../server/runtime-rpc-request-admission')
  const { UnixSocketTransport } = await import('../../transports/unix-socket-transport')
  const { writeRuntimeMetadata } = await import('../../server/runtime-metadata')
  const { ORCHESTRATION_METHODS } = await import('./orchestration')
  const { defineMethod } = await import('../../core')
  const { z } = await import('zod')
  const { RuntimeClient } = await import('../../../../../cli/runtime/client')
  const { dispatch } = await import('../../../../../cli/dispatch/dispatch')
  const { parseArgs, validateCommandAndFlags } = await import('../../../../../cli/arguments/args')
  const { COMMAND_SPECS } = await import('../../../../../cli/specs/index')
  const { ORCHESTRATION_HOME_TASK_ADMISSION_RUNTIME_CAPABILITY: capability } =
    await import('../../../../../shared/orchestration/orchestration-runtime-capabilities')
  let supportHome = true
  class LocalAdmissionServer extends RuntimeRpcRequestAdmission {
    receive(raw: string) {
      return this.handleMessage(raw)
    }
    metadata(endpoint: string, kind: 'unix' | 'named-pipe') {
      return {
        runtimeId: h.runtime.getRuntimeId(),
        pid: process.pid,
        authToken: this.authToken,
        startedAt: Date.now(),
        transports: [{ endpoint, kind }]
      }
    }
  }
  const profile = join(privateRoot, 'cli-profile')
  mkdirSync(profile, { mode: 0o700 })
  const server = new LocalAdmissionServer({
    runtime: h.runtime,
    userDataPath: profile,
    methods: [
      ...ORCHESTRATION_METHODS,
      defineMethod({
        name: 'status.get',
        params: z.object({}),
        permission: 'workspace',
        handler: () => {
          const status = h.runtime.getStatus()
          return {
            ...status,
            capabilities: supportHome
              ? status.capabilities
              : (status.capabilities ?? []).filter((c) => c !== capability)
          }
        }
      })
    ]
  })
  const kind = process.platform === 'win32' ? 'named-pipe' : 'unix'
  const endpoint =
    kind === 'unix' ? join(privateRoot, 's') : `\\\\.\\pipe\\orca-home-${process.pid}`
  const transport = new UnixSocketTransport({ endpoint, kind })
  transport.onMessage((raw, reply) => {
    void server.receive(raw).then((response) => reply(JSON.stringify(response)))
  })
  await transport.start()
  writeRuntimeMetadata(profile, server.metadata(endpoint, kind))
  const { sendRequest } = await import('../../../../../cli/runtime/connection/transport')
  const rejected = await sendRequest(
    { ...server.metadata(endpoint, kind), authToken: 'synthetic-invalid-token' },
    'orchestration.taskCreate',
    {},
    3_000
  )
  expect(rejected).toMatchObject({ ok: false, error: { code: 'unauthorized' } })
  vi.stubEnv('ORCA_USER_DATA_PATH', profile)
  vi.stubEnv('ORCA_ENVIRONMENT', '')
  const output = vi.spyOn(console, 'log').mockImplementation(() => {})
  const cli = async (
    session: typeof SOURCE,
    argv: string[],
    client?: InstanceType<typeof RuntimeClient>
  ) => {
    vi.stubEnv('ORCA_AGENT_SESSION_ID', session)
    const parsed = parseArgs(
      argv,
      COMMAND_SPECS.map((s) => s.path),
      COMMAND_SPECS
    )
    validateCommandAndFlags(COMMAND_SPECS, parsed)
    await dispatch(parsed.commandPath, {
      flags: parsed.flags,
      client: client ?? new RuntimeClient(profile, 3_000, null, null),
      cwd: profile,
      json: true,
      rawArgs: argv
    })
  }
  const keyed = ['--home-key', selection.key, '--home-target', selection.target]
  const sourceArgs = [
    'orchestration',
    'send',
    '--to',
    'bot:Receiver',
    '--chat',
    SELECTED,
    '--type',
    'handoff',
    '--subject',
    'CLI synthetic commission',
    '--body',
    'Synthetic only',
    ...keyed
  ]
  try {
    await cli(SOURCE, sourceArgs)
    const delivered = h.db.db
      .prepare('SELECT message_id FROM bot_requests ORDER BY rowid DESC LIMIT 1')
      .get()!
    const request = String(delivered.message_id)
    expect(JSON.parse(h.db.getBotRequest(request)!.record).homeCommission).toMatchObject({
      recipientSessionId: SELECTED,
      sourceSessionId: SOURCE,
      ...selection
    })
    const admitArgs = [
      'orchestration',
      'task-create',
      '--spec',
      'Synthetic work',
      '--run',
      run,
      '--home-request',
      request,
      ...keyed
    ]
    await expect(
      cli(
        OTHER,
        admitArgs.map((value) => (value === run ? otherRun : value))
      )
    ).rejects.toMatchObject({ code: 'operation_unknown' })
    expect(counts()).toMatchObject({ tasks: 0, admissions: 0, dispatches: 0, launches: 0 })
    await cli(SELECTED, admitArgs)
    const task = homeTaskByKey(h.db, selection.key)!.task_id
    setHomeJournalFixture(getStructuredAgentSessionHost(), {
      ...ownerOpener,
      from: {
        orchestration: {
          message: 'mail-notice',
          messages: [{ messageId: request }]
        }
      }
    })
    await expect(
      cli(SELECTED, [
        'orchestration',
        'worker-start',
        '--spec',
        'Forgot keyed flags',
        '--agent',
        'codex'
      ])
    ).rejects.toMatchObject({ code: 'operation_unknown' })
    expect(counts()).toMatchObject({ tasks: 1, dispatches: 0, launches: 0 })
    const start = [
      'orchestration',
      'worker-start',
      '--task',
      task,
      '--run',
      run,
      '--agent',
      'codex',
      '--worktree',
      'folder:synthetic-provider',
      '--home-request',
      request,
      ...keyed
    ]
    await cli(SELECTED, start)
    await cli(SELECTED, start)
    expect(counts()).toEqual({
      tasks: 1,
      admissions: 1,
      dispatches: 1,
      launches: 1,
      startReceipts: 1
    })
    vi.stubEnv('ORCA_AGENT_SESSION_ID', SOURCE)
    const cached = new RuntimeClient(profile, 3_000, null, null)
    await cached.ensureOrchestrationContractCompatible()
    const messages = Number(h.db.db.prepare('SELECT count(*) n FROM bot_requests').get()!.n)
    supportHome = false
    await expect(cli(SOURCE, sourceArgs, cached)).rejects.toMatchObject({
      code: 'unsupported_capability'
    })
    await expect(cli(SOURCE, sourceArgs)).rejects.toMatchObject({
      code: 'unsupported_capability'
    })
    expect(Number(h.db.db.prepare('SELECT count(*) n FROM bot_requests').get()!.n)).toBe(messages)
    expect(counts()).toEqual({
      tasks: 1,
      admissions: 1,
      dispatches: 1,
      launches: 1,
      startReceipts: 1
    })
    expect(output).toHaveBeenCalled()
  } finally {
    await transport.stop()
  }
}

export async function fakeNativeWorkerPlacement(
  args: Parameters<typeof startLocalWorker>[0],
  state: { fault: string; accepted?: () => void; wait?: Promise<void> }
) {
  const { createLocalWorkerStartDispatch } =
    await import('./worker/start/local-worker-start-dispatch')
  const { OrchestrationError } = await import('../../../orchestration/orchestration-error')
  const { run, started } = createLocalWorkerStartDispatch(args, {
    params: args.params,
    requestedWorktree: args.params.worktree ?? 'current',
    createsWorktree: false,
    mode: args.mode,
    resolvedWorktreeId: 'folder:synthetic-provider',
    repoSelector: undefined,
    agent: 'codex',
    launchReceipt: { requested: { agent: 'codex', model: null, effort: null }, effective: null }
  })
  if (state.fault === 'after-accept') {
    throw new OrchestrationError(
      'operation_unknown',
      'Synthetic interruption before provider launch'
    )
  }
  args.db.db.prepare('INSERT INTO fake_launches VALUES (?)').run(started.dispatch.id)
  state.accepted?.()
  await state.wait
  if (state.fault === 'unknown') {
    args.db.markWorkerStartUnknown(started.dispatch.id, 'fake-provider', 'Unknown')
  } else if (state.fault === 'failed') {
    args.db.failWorkerStart(started.dispatch.id, 'fake-provider', 'Failed')
  } else {
    args.db.markWorkerDispatchReady(started.dispatch.id)
  }
  return {
    runId: run.id,
    taskId: started.task.id,
    dispatchId: started.dispatch.id,
    state: state.fault ? 'outcome_unknown' : 'ready',
    stage: 'input_accepted'
  }
}
