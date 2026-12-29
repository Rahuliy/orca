import type { AutomationRunCloseout } from '../../../shared/automations/history/automation-run-closeout'
import type { Automation } from '../../../shared/automations/automation-definition'
import type { Bot } from '../../../shared/bot-types'
import type { RuntimeAutomationCloseout } from './runtime-automation-closeout'
import { automationReturnTargetCurrent } from './automation-return-target'
import {
  automationResultNoteBody,
  automationResultNoteClientMessageId,
  makeAutomationResultNote
} from '../../../shared/bots/bot-automation-result-note'
import { agentJournalItemKey } from '../../../shared/agent-session/journal/agent-session-journal-item-key'
import { writeStructuredAgentSessionOrcaNote } from '../../native-chat/agent-session-wire/structured-agent-session-orca-note'
import { canonicalAgentSessionDigest } from '../../../shared/agent-session/lifecycle/operations/agent-session-mutation-envelope'

export async function commitAutomationHomeReturn(
  owner: RuntimeAutomationCloseout,
  automation: Automation,
  bot: Bot | undefined,
  closeout: AutomationRunCloseout
): Promise<NonNullable<AutomationRunCloseout['homeReturn']>> {
  const receipt = closeout.receipt
  const { destination, sessionId, runId, automationId } = closeout.binding
  if (destination.kind === 'receipt-file') {
    throw new Error('A result-file policy does not return to Home.')
  }
  if (!receipt || !automationReturnTargetCurrent(owner, destination)) {
    throw new Error('The selected existing return target changed.')
  }
  const messageId = automationResultNoteClientMessageId(runId)
  const context = {
    binding: closeout.binding,
    receipt: receipt.body,
    receiptSha256: receipt.sha256,
    ...(receipt.resultFile ? { resultFile: receipt.resultFile } : {}),
    finalTurn: closeout.finalTurn
  }
  const sha256 = canonicalAgentSessionDigest(context)
  if (destination.kind === 'run-mailbox') {
    const db = owner.runtime.getOrchestrationDb()
    const payload = JSON.stringify({ automationReceipt: context, automationReceiptSha256: sha256 })
    const existing = db.getMessageById(messageId)
    const to = `run:${destination.runId}`
    const from = `orca_session_id:${sessionId}`
    if (
      existing &&
      (existing.payload !== payload ||
        existing.to_handle !== to ||
        existing.from_handle !== from ||
        existing.run_id !== destination.runId)
    ) {
      throw new Error('The Run mailbox already has a different automation return.')
    }
    if (!existing) {
      db.insertMessage({
        id: messageId,
        runId: destination.runId,
        from,
        to,
        type: 'status',
        subject: `Automation completed: ${automation.name}`,
        body: receipt.body.summary,
        payload
      })
    }
    const saved = db.getMessageById(messageId)
    if (
      !saved ||
      saved.payload !== payload ||
      saved.to_handle !== to ||
      !automationReturnTargetCurrent(owner, destination)
    ) {
      throw new Error('The Run mailbox return did not read back under its current owner.')
    }
    owner.runtime.notifyMessageArrived(to, 'status')
    return {
      destination,
      itemId: messageId,
      journalCursor: String(saved.sequence),
      receiptSha256: receipt.sha256
    }
  }
  const host = owner.host()
  const journal = (await host.conversation(destination.sessionId)).journal
  const itemId = agentJournalItemKey({ provider: 'orca', clientMessageId: messageId })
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
      botName: bot?.name ?? automation.name,
      runId,
      sessionId,
      trigger: 'schedule',
      outcome: 'finished',
      result: receipt.body.summary,
      at: receipt.body.completedAt
    })
    await writeStructuredAgentSessionOrcaNote(host, destination.sessionId, messageId, {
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
    canonicalAgentSessionDigest({ ...returned }) !== sha256 ||
    !automationReturnTargetCurrent(owner, destination)
  ) {
    throw new Error('The Home receipt return did not read back.')
  }
  return {
    destination,
    itemId,
    journalCursor: JSON.stringify(journal.cursor()),
    receiptSha256: receipt.sha256
  }
}
