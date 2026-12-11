import { hasAutomationReceiptCloseout } from '../../../shared/automations/history/automation-run-closeout'
import type { OrcaRuntimeService } from '../../runtime/orca-runtime'

export function automationOwnsRetainedSession(
  runtime: Pick<OrcaRuntimeService, 'listAutomationRuns'>,
  sessionIds: readonly string[]
): boolean {
  return (runtime.listAutomationRuns?.() ?? []).some(
    (run) =>
      hasAutomationReceiptCloseout(run) &&
      (sessionIds.includes(run.chatSessionId ?? '') ||
        sessionIds.includes(run.closeout?.binding.sessionId ?? ''))
  )
}
