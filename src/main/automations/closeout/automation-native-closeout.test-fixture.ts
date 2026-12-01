import { randomUUID } from 'node:crypto'
import { vi, afterEach } from 'vitest'
import {
  B,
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
import {
  setRuntimeDesktopSurface,
  getRuntimeDesktopSurface
} from '../../runtime/construction/runtime-desktop-surface'
import { AutomationDesktopInputLease } from '../../../shared/automations/automation-desktop-input-lease'
import type { AutomationInputLeaseRequest } from '../../../shared/automations/automation-input-lease'
import type {
  RendererReply,
  RendererRequest
} from '../../runtime/construction/runtime-desktop-surface'
import { withChatTabChanges } from '../../runtime/session-tabs/chat/agent-session-tab-layout'
import type { RuntimeMobileSessionTabsSnapshot } from '../../../shared/remote-runtime/session-graph/runtime-session-contracts'

export const C = '971d035d-18db-45ce-aa17-a2607d35a7b7'
afterEach(() => setRuntimeDesktopSurface(null))

export async function nativeCloseoutFixture(desktop = true) {
  const rig = await openAuthorityRuntime(await authorityProfile([B]), undefined, false, true)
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
  const service = new AutomationService(rig.profile)
  const owner = new RuntimeAutomationCloseout(rig.profile, rig.runtime, service)
  rig.runtime.automationCloseout = owner
  // The fixture advances completion explicitly, outside any provider tool call.
  vi.spyOn(owner, 'schedule').mockImplementation(() => {})
  const automation = rig.profile.createAutomation({
    name: 'Local receipt fixture',
    prompt: 'No output',
    agentId: 'codex',
    projectId: '',
    workspaceMode: 'existing',
    workspaceId: rig.workspace,
    timezone: 'UTC',
    rrule: '0 * * * *',
    dtstart: Date.now(),
    bot: { botId: bot.id, runsIn: 'new', resultsTo: 'chat' }
  })
  let epoch = 1
  let clients = desktop ? [{ windowId: 1, documentId: 'document-1' }] : []
  const drafts = new Map<string, string>()
  let desktopSnapshot: RuntimeMobileSessionTabsSnapshot | undefined
  let afterRequest:
    | ((phase: AutomationInputLeaseRequest['phase']) => void | Promise<void>)
    | undefined
  const client = new AutomationDesktopInputLease({
    hydrate: async () => {},
    hasPrivateInput: (id) => !!drafts.get(id),
    cancel: (sessionId, token) => owner.cancelInput(sessionId, token, 1, 'document-1'),
    retire: async (sessionId, targets) => {
      for (const target of targets) {
        const next = withChatTabChanges(
          'local',
          rig.profile.getWorkspaceSession('local'),
          target.worktreeId,
          [{ close: sessionId, tabId: target.tabId }]
        )
        if (next) {
          rig.profile.setWorkspaceSession(next)
        }
      }
      await rig.profile.flushPendingOrThrowAsync()
      if (!desktopSnapshot) {
        return false
      }
      desktopSnapshot = {
        ...desktopSnapshot,
        snapshotVersion: desktopSnapshot.snapshotVersion + 1,
        tabs: desktopSnapshot.tabs.filter(
          (tab) => tab.type !== 'agent-session' || tab.sessionId !== sessionId
        )
      }
      await rig.runtime.syncWindowGraph(1, {
        tabs: [],
        leaves: [],
        rendererGeneration: 'document-1',
        mobileSessionTabs: [desktopSnapshot]
      })
      return true
    }
  })
  const surface = getRuntimeDesktopSurface()
  const requestRenderer = async <T extends RendererReply>(
    _window: number,
    request: RendererRequest
  ): Promise<T> => {
    const parsed = { ...request.payload, requestId: 'fixture-request' }
    // oxlint-disable-next-line typescript/consistent-type-assertions -- SAFETY: the production lease is the only requester in this isolated fixture.
    const input = parsed as AutomationInputLeaseRequest
    const answer = await client.request(input)
    await afterRequest?.(input.phase)
    // oxlint-disable-next-line typescript/consistent-type-assertions -- SAFETY: the generic desktop transport returns the matching automation reply.
    return answer as unknown as T
  }
  setRuntimeDesktopSurface({
    ...surface,
    hasWindow: () => desktop,
    hasLiveRenderer: () => desktop,
    automationInputClients: () => clients,
    automationInputEpoch: () => epoch,
    requestRenderer
  })
  await owner.configure(automation.id, true, () => {})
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
  const created = await rig.host.create(CREATE_TEST_CALLER, params, {
    firstMessage: first,
    beforeFirstMessage: (opening) => owner.ownFresh(configured, run, opening),
    publishTab: () =>
      rig.runtime.publishStructuredAgentSessionTab({
        workspaceId: rig.workspace,
        sessionId: C,
        agent: 'codex',
        activate: false
      })
  })
  if (!created.ok) {
    throw new Error(`Fresh launch refused: ${JSON.stringify(created.refusal)}`)
  }
  await vi.waitFor(() => {
    if (!rig.host.deps.store.getConversation(C)?.ownerObservation.claimStatus.includes('live')) {
      throw new Error('fake provider not live')
    }
  })
  await service.markDispatchResult({
    runId: run.id,
    status: 'dispatched',
    workspaceId: rig.workspace,
    sessionKind: 'chat',
    chatSessionId: C
  })
  if (desktop) {
    desktopSnapshot = rig.runtime.desktopSnapshot(rig.workspace)
    if (!desktopSnapshot) {
      throw new Error('The native target presentation is absent.')
    }
    desktopSnapshot = {
      ...desktopSnapshot,
      publicationEpoch: 'renderer:document-1',
      snapshotVersion: 1
    }
    await rig.runtime.syncWindowGraph(1, {
      tabs: [],
      leaves: [],
      rendererGeneration: 'document-1',
      mobileSessionTabs: [desktopSnapshot]
    })
  }
  const current = () => owner.read(run.id)!
  const dispatcher = new RpcDispatcher({
    runtime: rig.runtime,
    methods: AUTOMATION_CLOSEOUT_METHODS
  })
  const register = async (
    receipt: unknown,
    spawnToken = rig.host.deps.store.requireWritableRecord(C).lease.ownerProcess!.spawnToken
  ) => {
    const response = await dispatcher.dispatch(
      {
        id: 'receipt',
        authToken: 'isolated-fixture',
        method: 'automation.closeout.receipt',
        params: { receipt, spawnToken },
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
  const finish = async (
    options: { outcome?: 'success' | 'failure' | 'cancellation'; error?: string } = {}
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
    current,
    finish,
    stop,
    client,
    drafts,
    finalize: () =>
      service.runInAutomationLane(current().automationId, () =>
        finalizeRuntimeAutomationCloseout(owner, run.id)
      ),
    proof: () => rig.host.deps.store.requireWritableRecord(C).lease.ownerProcess!.spawnToken,
    register,
    receipt: () => register(receiptFixture()),
    afterRequest: (callback: typeof afterRequest) => {
      afterRequest = callback
    },
    disconnect: () => {
      clients = []
      epoch++
    },
    resetDesktop: () => setRuntimeDesktopSurface(surface)
  }
}
