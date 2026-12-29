import type { AutomationRun } from '../../../shared/automations/history/automation-run'
import type { AutomationRunCloseout } from '../../../shared/automations/history/automation-run-closeout'
import type { StructuredAgentSessionHost } from '../../native-chat/agent-session-wire/host/structured-agent-session-host'
import { writeStructuredAgentSessionOrcaNote } from '../../native-chat/agent-session-wire/structured-agent-session-orca-note'
import { agentJournalItemKey } from '../../../shared/agent-session/journal/agent-session-journal-item-key'
import { canonicalAgentSessionDigest } from '../../../shared/agent-session/lifecycle/operations/agent-session-mutation-envelope'
import { sameAutomationCloseoutBinding } from './automation-run-closeout'
import { observeStructuredSend } from '../../native-chat/agent-session-wire/delivery/structured-agent-session-send-observation'
import { structuredAgentSessionSendTurn } from '../../../shared/structured-agent-session-send-turn'
import { readAgentJournalTurnOutcome } from '../../../shared/agent-session/lifecycle/records/agent-session-turn-record'

const noteId = (run: AutomationRun) => `automation-closeout:${run.id}`

export async function readAutomationCloseoutJournal(
  host: StructuredAgentSessionHost,
  run: AutomationRun
): Promise<AutomationRunCloseout | null> {
  if (!run.chatSessionId || !run.closeout) {
    return null
  }
  const row = await (
    await host.journalReads(run.chatSessionId)
  ).item(agentJournalItemKey({ provider: 'orca', clientMessageId: noteId(run) }))
  if (!row || row.body.kind !== 'status' || !('automationCloseout' in row.body)) {
    return null
  }
  const raw = row.body.automationCloseout
  if (
    !raw ||
    typeof raw !== 'object' ||
    !('binding' in raw) ||
    !('schemaVersion' in raw) ||
    raw.schemaVersion !== 2
  ) {
    throw new Error('Automation closeout journal evidence is unreadable.')
  }
  // oxlint-disable-next-line typescript/consistent-type-assertions -- SAFETY: this private host-authored status record is accepted only under its exact native binding and stored content hash.
  const closeout = raw as AutomationRunCloseout
  if (
    !sameAutomationCloseoutBinding(closeout.binding, run.closeout.binding) ||
    !('automationCloseoutSha256' in row.body) ||
    row.body.automationCloseoutSha256 !== canonicalAgentSessionDigest(closeout)
  ) {
    throw new Error('Automation closeout journal identity or hash changed.')
  }
  return structuredClone(closeout)
}

export async function writeAutomationCloseoutJournal(
  host: StructuredAgentSessionHost,
  run: AutomationRun,
  closeout: AutomationRunCloseout
): Promise<void> {
  await writeStructuredAgentSessionOrcaNote(host, closeout.binding.sessionId, noteId(run), {
    kind: 'status',
    text: `Automation closeout: ${closeout.state} (${closeout.reason})`,
    automationCloseout: closeout,
    automationCloseoutSha256: canonicalAgentSessionDigest(closeout)
  })
  const saved = await readAutomationCloseoutJournal(host, { ...run, closeout })
  if (!saved || canonicalAgentSessionDigest(saved) !== canonicalAgentSessionDigest(closeout)) {
    throw new Error('Automation closeout commit did not read back.')
  }
}

export async function automationFinalTurn(
  host: StructuredAgentSessionHost,
  closeout: AutomationRunCloseout
): Promise<AutomationRunCloseout['finalTurn'] | null> {
  const send = {
    sessionId: closeout.binding.sessionId,
    clientMessageId: closeout.binding.promptMessageId
  }
  const observed = await observeStructuredSend(host, send, { withoutToolOutput: true })
  const submission = observed.journal.submissions.find(
    (entry) => entry.clientMessageId === send.clientMessageId
  )
  if (!submission) {
    return null
  }
  const placed = structuredAgentSessionSendTurn(observed.journal, {
    ...send,
    fingerprint: submission.payloadFingerprint
  })
  if (observed.card || placed.kind === 'pending' || placed.kind === 'unsent') {
    return null
  }
  if (placed.kind !== 'turn' || (await observed.asking(placed.itemId))) {
    throw new Error('Automation opening prompt has no exclusive successful final turn.')
  }
  if (submission?.fence !== closeout.binding.runtimeFence) {
    throw new Error('Automation execution fence changed.')
  }
  if (placed.turn.state === 'running') {
    return null
  }
  if (
    observed.journal.items.some(
      (item) => item.body.kind === 'tool-call' && item.body.state === 'running'
    )
  ) {
    throw new Error('Automation has running or unknown native tool work.')
  }
  const outcome = readAgentJournalTurnOutcome(placed.turn)
  return {
    promptMessageId: send.clientMessageId,
    turnItemId: placed.itemId,
    journalCursor: JSON.stringify(observed.journal.cursor),
    outcome:
      outcome === 'success' ? 'success' : outcome === 'cancellation' ? 'interrupted' : 'failed'
  }
}
