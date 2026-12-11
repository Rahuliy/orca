import type { RuntimeAutomationCloseout } from './runtime-automation-closeout'
import type {
  AutomationReturnSelection,
  AutomationReturnTarget
} from '../../../shared/automations/automation-return-target'
import { currentRunCoordinatorOrcaSessionId } from '../../runtime/orchestration/db/runs/run-coordinator-orca-session'

export function resolveAutomationReturnTarget(
  owner: RuntimeAutomationCloseout,
  selection: AutomationReturnSelection
): AutomationReturnTarget {
  if (selection.kind === 'receipt-file') {
    return { schemaVersion: 1, kind: 'receipt-file' }
  }
  const { runtime } = owner
  if (selection.kind === 'structured') {
    const record = owner.host().deps.store.getConversation(selection.sessionId)
    if (
      !record ||
      record.location.executionHostId !== 'local' ||
      record.location.wslDistro ||
      owner.host().deps.store.requireWritableRecord(selection.sessionId).lease.unreconciled ||
      owner.host().getSessionTabId(selection.sessionId) === null
    ) {
      throw new Error('The selected existing structured return session is unavailable.')
    }
    return {
      ...selection,
      schemaVersion: 1,
      workspaceId: record.location.workspaceId,
      contextGeneration:
        owner.host().deps.store.requireWritableRecord(selection.sessionId).providerContextBoundary
          ?.afterFence ?? 0
    }
  }
  const db = runtime.getOrchestrationDb()
  const run = db.getRun(selection.runId)
  const handle = run?.coordinator_handle
  const authority = handle ? runtime.getOrchestrationDispatchAuthority(handle) : null
  const paneKey = handle ? runtime.getLiveTerminalPaneKey(handle) : null
  const processIncarnation = handle ? runtime.getTerminalProcessIncarnation(handle) : null
  const workspaceId = handle ? runtime.getTerminalWorktreeIdForHandle(handle) : null
  if (
    !run ||
    run.legacy ||
    run.home_database !== 'this_database' ||
    currentRunCoordinatorOrcaSessionId(run) ||
    !handle ||
    !authority?.ptyId ||
    authority.hostScope.kind !== 'local' ||
    authority.hostScope.hostId !== 'local' ||
    !paneKey ||
    paneKey !== run.coordinator_pane_key ||
    !processIncarnation ||
    !workspaceId ||
    authority.worktreeId !== workspaceId ||
    authority.paneKey !== paneKey ||
    authority.processIncarnation !== processIncarnation ||
    db.getCurrentRunForPane(paneKey)?.id !== run.id
  ) {
    throw new Error(
      'The selected existing local Run mailbox has no verified current terminal coordinator.'
    )
  }
  return {
    ...selection,
    schemaVersion: 1,
    runtimeId: authority.runtimeId,
    ptyId: authority.ptyId,
    consumerGeneration: run.consumer_generation,
    terminalHandle: handle,
    paneKey,
    processIncarnation,
    workspaceId
  }
}

export function automationReturnTargetCurrent(
  owner: RuntimeAutomationCloseout,
  target: AutomationReturnTarget
): boolean {
  if (target.kind === 'receipt-file') {
    return target.schemaVersion === 1
  }
  try {
    const selection =
      target.kind === 'structured'
        ? { kind: 'structured' as const, sessionId: target.sessionId }
        : { kind: 'run-mailbox' as const, runId: target.runId }
    return (
      JSON.stringify(resolveAutomationReturnTarget(owner, selection)) === JSON.stringify(target)
    )
  } catch {
    return false
  }
}
