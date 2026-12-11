import { createHash } from 'node:crypto'
import { AutomationStoredResultParam } from '../../../shared/rpc-contract/automations/automation-completion-receipt-params'
import { canonicalAgentSessionDigest } from '../../../shared/agent-session/lifecycle/operations/agent-session-mutation-envelope'
import type {
  AutomationCompletionReceipt,
  AutomationCloseoutBinding,
  AutomationReceiptFile,
  AutomationRunCloseout
} from '../../../shared/automations/history/automation-run-closeout'
import {
  automationCompletionReceiptHash,
  parseAutomationCompletionReceipt
} from './automation-completion-receipt'

/** Verify original result bytes, not a caller's pointer or verification assertion. */
export async function readAutomationResultFile(
  read: (uri: string) => Promise<Uint8Array>,
  uri: string,
  receipt: AutomationCompletionReceipt,
  binding: AutomationCloseoutBinding
): Promise<AutomationReceiptFile> {
  const bytes = await read(uri)
  if (bytes.byteLength > 2 * 1024 * 1024) {
    throw new Error('The original result receipt exceeds 2 MiB.')
  }
  const value: unknown = JSON.parse(new TextDecoder().decode(bytes))
  let stored: AutomationCompletionReceipt
  const envelope = AutomationStoredResultParam.safeParse(value)
  if (binding.destination.kind === 'receipt-file' || envelope.success) {
    const original = AutomationStoredResultParam.parse(value)
    if (canonicalAgentSessionDigest(original.binding) !== canonicalAgentSessionDigest(binding)) {
      throw new Error('The original result file belongs to a different native run or turn.')
    }
    stored = original.receipt
  } else {
    stored = parseAutomationCompletionReceipt(value)
  }
  if (automationCompletionReceiptHash(stored) !== automationCompletionReceiptHash(receipt)) {
    throw new Error('The original result file does not match this receipt.')
  }
  return { uri, size: bytes.byteLength, sha256: createHash('sha256').update(bytes).digest('hex') }
}

export async function automationResultFileCurrent(
  closeout: AutomationRunCloseout,
  read: (uri: string) => Promise<Uint8Array>
): Promise<boolean> {
  if (closeout.binding.destination.kind !== 'receipt-file' && !closeout.receipt?.resultFile) {
    return true
  }
  const receipt = closeout.receipt
  if (!receipt?.resultFile) {
    return false
  }
  try {
    const current = await readAutomationResultFile(
      read,
      receipt.resultFile.uri,
      receipt.body,
      closeout.binding
    )
    return JSON.stringify(current) === JSON.stringify(receipt.resultFile)
  } catch {
    return false
  }
}
