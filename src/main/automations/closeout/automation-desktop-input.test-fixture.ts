import type { AuthorityRig } from '../../runtime/agent-session/lifecycle/structured-agent-session-tab-authority.test-support'
import type { RuntimeAutomationCloseout } from './runtime-automation-closeout'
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

export function installAutomationTestDesktop(
  rig: AuthorityRig,
  owner: RuntimeAutomationCloseout,
  desktop: boolean,
  sessionId: string
) {
  let epoch = 1
  let clients = desktop ? [{ windowId: 1, documentId: 'document-1' }] : []
  const drafts = new Map<string, string>()
  let desktopSnapshot: RuntimeMobileSessionTabsSnapshot | undefined
  let afterRequest:
    | ((phase: AutomationInputLeaseRequest['phase']) => void | Promise<void>)
    | undefined
  let hydratePrivateDrafts = async () => {}
  let hasPrivateInput = (id: string) => !!drafts.get(id)
  const client = new AutomationDesktopInputLease({
    hydrate: () => hydratePrivateDrafts(),
    hasPrivateInput: (id) => hasPrivateInput(id),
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
  return {
    publishTab: () =>
      rig.runtime.publishStructuredAgentSessionTab({
        person: 'owner',
        workspaceId: rig.workspace,
        sessionId,
        agent: 'codex',
        activate: false
      }),
    client,
    drafts,
    publish: async () => {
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
    },
    afterRequest: (callback: typeof afterRequest) => {
      afterRequest = callback
    },
    disconnect: () => {
      clients = []
      epoch++
    },
    usePrivateDraftStore: (hydrate: () => Promise<void>, hasInput: (id: string) => boolean) => {
      hydratePrivateDrafts = hydrate
      hasPrivateInput = hasInput
    },
    resetDesktop: () => setRuntimeDesktopSurface(surface)
  }
}
