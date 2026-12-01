import type { OrcaRuntimeService } from '../../runtime/orca-runtime'
import type { StructuredAgentSessionHostDeps } from '../../native-chat/agent-session-wire/host/structured-agent-session-host-types'

export type AutomationInputJournalObserver = NonNullable<
  StructuredAgentSessionHostDeps['observeCommittedRows']
>

export function createAutomationInputJournalObserver(
  runtime: Pick<OrcaRuntimeService, 'automationCloseout'>
): AutomationInputJournalObserver {
  return (sessionId, _journal, commit) => {
    if (
      (commit?.queueWaitingCount ?? 0) > 0 &&
      commit?.inputChanged &&
      commit.publication?.cards.length
    ) {
      runtime.automationCloseout?.noteSessionInput(
        sessionId,
        undefined,
        'native-queued-or-held-input'
      )
    }
  }
}
