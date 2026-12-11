import type { OrcaRuntimeService } from '../../runtime/orca-runtime'
import type { StructuredAgentSessionHostDeps } from '../../native-chat/agent-session-wire/host/structured-agent-session-host-types'
import { readAgentJournalTurn } from '../../../shared/agent-session/lifecycle/records/agent-session-turn-record'

export type AutomationInputJournalObserver = NonNullable<
  StructuredAgentSessionHostDeps['observeCommittedRows']
>

export function createAutomationInputJournalObserver(
  runtime: Pick<OrcaRuntimeService, 'automationCloseout'>
): AutomationInputJournalObserver {
  return (sessionId, _journal, commit) => {
    if (commit?.publication?.items.some(({ body }) => readAgentJournalTurn(body) !== null)) {
      runtime.automationCloseout?.noteCommittedTurn(sessionId)
    }
    if (
      commit?.publication?.items.some(
        ({ body }) => body.kind === 'tool-call' && body.state === 'running'
      )
    ) {
      runtime.automationCloseout?.noteSessionInput(
        sessionId,
        undefined,
        'native-tool-work-after-final-turn',
        true
      )
    }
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
