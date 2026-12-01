import type { AutomationRunCloseout } from '../../../shared/automations/history/automation-run-closeout'
import type { Automation } from '../../../shared/automations/automation-definition'
import type { Bot } from '../../../shared/bot-types'
import type { StructuredAgentSessionHost } from '../../native-chat/agent-session-wire/host/structured-agent-session-host'
import {
  automationResultNoteBody,
  automationResultNoteClientMessageId,
  makeAutomationResultNote
} from '../../../shared/bots/bot-automation-result-note'
import { agentJournalItemKey } from '../../../shared/agent-session/journal/agent-session-journal-item-key'
import { writeStructuredAgentSessionOrcaNote } from '../../native-chat/agent-session-wire/structured-agent-session-orca-note'
import { canonicalAgentSessionDigest } from '../../../shared/agent-session/lifecycle/operations/agent-session-mutation-envelope'

export async function commitAutomationHomeReturn(
  host: StructuredAgentSessionHost,
  automation: Automation,
  bot: Bot,
  closeout: AutomationRunCloseout
): Promise<NonNullable<AutomationRunCloseout['homeReturn']>> {
  const receipt = closeout.receipt
  if (!receipt || bot.chatSessionId !== closeout.binding.homeSessionId) {
    throw new Error('The existing Home changed.')
  }
  const { homeSessionId, sessionId, runId, automationId } = closeout.binding
  const journal = (await host.conversation(homeSessionId)).journal
  const messageId = automationResultNoteClientMessageId(runId)
  const itemId = agentJournalItemKey({ provider: 'orca', clientMessageId: messageId })
  const context = {
    binding: closeout.binding,
    receipt: receipt.body,
    receiptSha256: receipt.sha256,
    finalTurn: closeout.finalTurn
  }
  const sha256 = canonicalAgentSessionDigest(context)
  const existing = await journal.reads.item(itemId)
  if (
    existing &&
    'automationReceiptSha256' in existing.body &&
    existing.body.automationReceiptSha256 !== sha256
  ) {
    throw new Error('The Home already has a different receipt return for this run.')
  }
  if (!existing || !('automationReceiptSha256' in existing.body)) {
    const note = makeAutomationResultNote({
      automationId,
      automationName: automation.name,
      botName: bot.name,
      runId,
      sessionId,
      trigger: 'schedule',
      outcome: 'finished',
      result: receipt.body.summary,
      at: receipt.body.completedAt
    })
    await writeStructuredAgentSessionOrcaNote(host, homeSessionId, messageId, {
      ...automationResultNoteBody(note),
      automationReceipt: context,
      automationReceiptSha256: sha256
    })
  }
  const saved = await journal.reads.item(itemId)
  const returned = saved && 'automationReceipt' in saved.body ? saved.body.automationReceipt : null
  if (
    !returned ||
    typeof returned !== 'object' ||
    Array.isArray(returned) ||
    canonicalAgentSessionDigest({ ...returned }) !== sha256
  ) {
    throw new Error('The Home receipt return did not read back.')
  }
  return {
    homeSessionId,
    itemId,
    journalCursor: JSON.stringify(journal.cursor()),
    receiptSha256: receipt.sha256
  }
}
