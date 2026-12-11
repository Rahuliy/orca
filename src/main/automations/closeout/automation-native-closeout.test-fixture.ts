import { randomUUID } from 'node:crypto'
import { vi, afterEach } from 'vitest'
import {
  B,
  AuthorityRuntime,
  root,
  authorityProfile,
  openAuthorityRuntime
} from '../../runtime/agent-session/lifecycle/structured-agent-session-tab-authority.test-support'
import {
  createTestParams,
  CREATE_TEST_CALLER
} from '../../native-chat/agent-session-wire/host/testing/structured-agent-session-create.test-fixture'
import { codexProviderHandle } from '../../../shared/agent-session/lifecycle/provider-handles/agent-session-provider-handle-encoding'
import { agentJournalSubmissionKey } from '../../../shared/agent-session/journal/agent-session-journal-item-key'
import { AGENT_JOURNAL_THREAD_SCOPE } from '../../../shared/agent-session/journal/agent-session-journal-types'
import { AutomationService } from '../automation-service'
import { RuntimeAutomationCloseout } from './runtime-automation-closeout'
import { makeTestBot } from '../../bots/bot.test-fixture'
import { RpcDispatcher } from '../../runtime/rpc/dispatcher'
import { AUTOMATION_CLOSEOUT_METHODS } from '../../runtime/rpc/methods/automations/automation-closeout-methods'
import { ORCHESTRATION_CONTRACT_VERSION } from '../../../shared/orchestration/orchestration-runtime-capabilities'
import { finalizeRuntimeAutomationCloseout } from './runtime-automation-finalizer'
import { receiptFixture } from './automation-closeout.test-fixture'
import { setRuntimeDesktopSurface } from '../../runtime/construction/runtime-desktop-surface'
import { installAutomationTestDesktop } from './automation-desktop-input.test-fixture'
import type { StructuredSessionOpening } from '../../native-chat/agent-session-wire/acquisition/structured-agent-session-create-options'

export const C = '971d035d-18db-45ce-aa17-a2607d35a7b7'
afterEach(() => setRuntimeDesktopSurface(null))

export async function nativeCloseoutFixture(
  desktop = true,
  mode: 'bot' | 'workspace-session' | 'workspace-mailbox' | 'workspace-file' = 'bot',
  reuseSession = false,
  options: { deferDispatch?: boolean } = {}
) {
  const profile = await authorityProfile([B])
  profile.profile.updateSettings({ agentWorkspaceTrustEnabled: false })
  const runtime = new AuthorityRuntime(profile.profile, undefined, {
    prepareCodexStructuredLaunch: async () => `${root}/fake-codex`,
    resolveCodexStructuredLaunchHome: async () => `${root}/fake-codex`
  })
  const rig = await openAuthorityRuntime(profile, runtime, false, true)
  await rig.runtime.restoreStructuredAgentSessionTabs()
  const bot = makeTestBot({ folderWorkspaceId: rig.folderId, chatSessionId: B })
  vi.spyOn(rig.profile, 'getBots').mockReturnValue([bot])
  rig.acquire.mockImplementation(async ({ identity, fence, spawnToken }) => ({
    acquisitionGeneration: `fake-${identity.sessionId}-${fence}`,
    process: { hostId: 'local', pid: 4242, processStartTimeMs: 1_700_000_000_000, spawnToken },
    link: {
      linkId: `fake-${fence}`,
      handle: codexProviderHandle('fake-thread'),
      origin: 'created',
      mintedAtFence: fence,
      observedAt: Date.now()
    }
  }))
  vi.spyOn(rig.host.deps.adapter, 'open').mockResolvedValue({ reportedOptions: {} })
  vi.spyOn(rig.host.deps.adapter, 'dispatch').mockResolvedValue({
    state: 'accepted',
    providerIdentity: {
      provider: 'codex',
      threadId: 'fake-thread',
      turnId: 'fake-turn',
      ordinal: 1
    }
  })
  const stop = vi.fn(async () => true)
  rig.host.deps.adapter.closeSession = stop
  rig.host.deps.adapter.disposeSession = stop
  rig.host.deps.adapter.forceCloseSession = stop
  rig.host.deps.adapter.stoppedAcquisition = () => undefined
  rig.host.deps.adapter.releaseAcquisition = async () => true
  rig.host.deps.probeOwner = async () => ({ outcome: 'pid-absent' })
  const service = new AutomationService(rig.profile, {
    onRunCommitted: (run) => rig.runtime.automationCloseout?.schedule(run)
  })
  const owner = new RuntimeAutomationCloseout(rig.profile, rig.runtime, service)
  rig.runtime.automationCloseout = owner
  // The fixture advances completion explicitly, outside any provider tool call.
  vi.spyOn(owner, 'schedule').mockImplementation(() => {})
  if (mode !== 'bot') {
    rig.profile.addRepo({
      id: 'fixture-repo',
      path: root,
      displayName: 'Fixture',
      badgeColor: '#fff',
      addedAt: 1
    })
  }
  const automation = rig.profile.createAutomation({
    name: 'Local receipt fixture',
    prompt: 'No output',
    agentId: 'codex',
    projectId: mode === 'bot' ? '' : 'fixture-repo',
    workspaceMode: 'existing',
    workspaceId: rig.workspace,
    reuseSession,
    timezone: 'UTC',
    rrule: '0 * * * *',
    dtstart: Date.now(),
    ...(mode === 'bot'
      ? { bot: { botId: bot.id, runsIn: 'new' as const, resultsTo: 'chat' as const } }
      : {})
  })
  const desktopFixture = installAutomationTestDesktop(rig, owner, desktop, C)
  const homeRun =
    mode === 'workspace-mailbox'
      ? rig.runtime.getOrchestrationDb().createRun({
          objective: 'Existing function Home',
          coordinatorHandle: 'fixture-home-terminal',
          coordinatorPaneKey: 'home-tab:home-leaf',
          coordinatorOrcaSessionId: null
        })
      : undefined
  if (homeRun) {
    vi.spyOn(rig.runtime, 'getLiveTerminalPaneKey').mockReturnValue('home-tab:home-leaf')
    vi.spyOn(rig.runtime, 'getTerminalProcessIncarnation').mockReturnValue('home-process-1')
    vi.spyOn(rig.runtime, 'getTerminalWorktreeIdForHandle').mockReturnValue(rig.workspace)
    vi.spyOn(rig.runtime, 'getOrchestrationDispatchAuthority').mockImplementation(() => ({
      runtimeId: 'fixture-runtime',
      terminalHandle: 'fixture-home-terminal',
      ptyId: 'home-pty',
      worktreeId: rig.workspace,
      processIncarnation: rig.runtime.getTerminalProcessIncarnation('fixture-home-terminal'),
      paneKey: 'home-tab:home-leaf',
      launchTokenHash: null,
      hostScope: { kind: 'local', hostId: 'local' }
    }))
    vi.spyOn(rig.runtime, 'notifyMessageArrived').mockImplementation(() => {})
  }
  await owner.configure(
    automation.id,
    true,
    () => {},
    mode === 'workspace-file'
      ? { kind: 'receipt-file' }
      : mode === 'workspace-session'
        ? { kind: 'structured', sessionId: B }
        : homeRun
          ? { kind: 'run-mailbox', runId: homeRun.id }
          : undefined
  )
  const configured = rig.profile.listAutomations().find((entry) => entry.id === automation.id)!
  const pending = rig.profile.createAutomationRun(configured, Date.now(), 'manual')
  const run = rig.profile.updateAutomationRun({ runId: pending.id, status: 'dispatching' })
  const first = {
    clientMessageId: `opening-${run.id}`,
    body: {
      kind: 'message' as const,
      role: 'user' as const,
      blocks: [{ type: 'text' as const, text: 'No output' }]
    }
  }
  const params = createTestParams(
    first,
    {
      location: {
        executionHostId: 'local',
        wslDistro: null,
        workspaceId: rig.workspace,
        workspaceKind: 'folder'
      },
      accountHome: { variable: 'CODEX_HOME', path: `${root}/fake-codex` }
    },
    C
  )
  params.envelope.clientOperationId = `${Date.now()}-${randomUUID().replaceAll('-', '')}`
  const beforeFirstMessage = (opening: StructuredSessionOpening) =>
    owner.ownFresh(configured, run, opening)
  if (mode === 'bot') {
    const created = await rig.host.create(CREATE_TEST_CALLER, params, {
      firstMessage: first,
      beforeFirstMessage,
      publishTab: desktopFixture.publishTab
    })
    if (!created.ok) {
      throw new Error(`Fresh launch refused: ${JSON.stringify(created.refusal)}`)
    }
  } else {
    const { agentLaunchSurfaceFactory } =
      await import('../../runtime/rpc/methods/agent-launch/agent-launch-surfaces')
    await agentLaunchSurfaceFactory(
      { runtime: rig.runtime, caller: { kind: 'local-cli' } },
      params.envelope.clientOperationId,
      'native-automation-launch',
      false,
      undefined,
      { early: null, presentation: 'background' },
      beforeFirstMessage
    ).createStructuredSession({
      worktreeId: rig.workspace,
      agent: 'codex',
      options: {},
      sessionId: C,
      firstMessage: first
    })
  }
  await vi.waitFor(() => {
    if (!rig.host.deps.store.getConversation(C)?.ownerObservation.claimStatus.includes('live')) {
      throw new Error('fake provider not live')
    }
  })
  if (!options.deferDispatch) {
    await service.markDispatchResult({
      runId: run.id,
      status: 'dispatched',
      workspaceId: rig.workspace,
      sessionKind: 'chat',
      chatSessionId: C
    })
  }
  await desktopFixture.publish()
  const current = () => owner.read(run.id)!
  const dispatcher = new RpcDispatcher({
    runtime: rig.runtime,
    methods: AUTOMATION_CLOSEOUT_METHODS
  })
  const callReceipt = async (params: unknown) => {
    const response = await dispatcher.dispatch(
      {
        id: 'receipt',
        authToken: 'isolated-fixture',
        method: 'automation.closeout.receipt',
        params,
        orchestrationContractVersion: ORCHESTRATION_CONTRACT_VERSION,
        orchestrationCompatibilityEvidence: { agentSessionId: C }
      },
      { caller: { kind: 'local-cli' } }
    )
    if ('error' in response) {
      throw new Error(response.error.message)
    }
    return response.result
  }
  const register = (
    receipt: unknown,
    spawnToken = rig.host.deps.store.requireWritableRecord(C).lease.ownerProcess!.spawnToken,
    resultFile?: string
  ) => callReceipt({ receipt, spawnToken, ...(resultFile ? { resultFile } : {}) })
  const finish = async (
    options: {
      outcome?: 'success' | 'failure' | 'cancellation'
      error?: string
      journalOnly?: boolean
    } = {}
  ) => {
    const { journal } = await rig.host.conversation(C)
    await journal.appendItem(
      { provider: 'codex', threadId: 'fake-thread', turnId: 'fake-turn', ordinal: 0 },
      {
        kind: 'turn',
        turnId: 'fake-turn',
        state: options.outcome === 'cancellation' ? 'interrupted' : 'completed',
        outcome: options.outcome ?? 'success',
        startedAt: Date.now(),
        completedAt: Date.now(),
        userItemId: agentJournalSubmissionKey(first.clientMessageId)
      },
      { fence: current().closeout!.binding.runtimeFence, turnScope: AGENT_JOURNAL_THREAD_SCOPE }
    )
    if (options.journalOnly) {
      return
    }
    await service.markDispatchResult({
      runId: run.id,
      status: 'completed',
      error: options.error,
      outputSnapshot: {
        format: 'plain_text',
        content: 'NO_REPLY',
        capturedAt: Date.now(),
        truncated: false
      }
    })
  }
  return {
    ...rig,
    owner,
    service,
    bot,
    runId: run.id,
    homeRun,
    current,
    finish,
    stop,
    ...desktopFixture,
    finalize: () =>
      service.runInAutomationLane(current().automationId, () =>
        finalizeRuntimeAutomationCloseout(owner, run.id)
      ),
    proof: () => rig.host.deps.store.requireWritableRecord(C).lease.ownerProcess!.spawnToken,
    register,
    callReceipt,
    receiptContext: () =>
      callReceipt({
        context: true,
        spawnToken: rig.host.deps.store.requireWritableRecord(C).lease.ownerProcess!.spawnToken
      }),
    receipt: () => register(receiptFixture())
  }
}
