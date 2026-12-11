import { useAppStore } from '../../../store/index'
import { ownWorkspaceValues } from '../../../lib/workspace/ownership/own-workspace-entries'
import { flushWindowSessionWrites } from '../../../lib/workspace/persistence/window-session-write-barrier'
import { flushRuntimeGraphSync } from '../../../runtime/sync-runtime-graph/graph-sync-scheduler'
import type { AutomationInputLeaseRequest } from '../../../../../shared/automations/automation-input-lease'

/** Retire a frozen, native-hidden surface without issuing another provider close or touching drafts. */
export async function retireAutomationDesktopTabs(
  sessionId: string,
  targets: NonNullable<AutomationInputLeaseRequest['targets']>
): Promise<boolean> {
  const state = useAppStore.getState()
  const local = ownWorkspaceValues(state.unifiedTabsByWorktree)
    .flat()
    .filter(
      (tab) =>
        tab.contentType === 'agent-session' &&
        tab.entityId === sessionId &&
        (!tab.executionHostId || tab.executionHostId === 'local')
    )
  if (
    local.some(
      (tab) =>
        !targets.some((target) => target.worktreeId === tab.worktreeId && target.tabId === tab.id)
    )
  ) {
    return false
  }
  for (const tab of local) {
    state.closeUnifiedTab(tab.id, {
      recordInteraction: false,
      preserveWorktreeSelection: true,
      agentSessionRetirementHandled: true
    })
  }
  if (!(await flushWindowSessionWrites()) || !(await flushRuntimeGraphSync())) {
    return false
  }
  return !ownWorkspaceValues(useAppStore.getState().unifiedTabsByWorktree)
    .flat()
    .some((tab) => tab.contentType === 'agent-session' && tab.entityId === sessionId)
}
