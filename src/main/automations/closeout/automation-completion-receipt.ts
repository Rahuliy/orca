import { createHash } from 'node:crypto'
import { AutomationCompletionReceiptParam } from '../../../shared/rpc-contract/automations/automation-completion-receipt-params'
import type { AutomationCompletionReceipt } from '../../../shared/automations/history/automation-run-closeout'
import { canonicalAgentSessionDigest } from '../../../shared/agent-session/lifecycle/operations/agent-session-mutation-envelope'

/** Parse only business evidence; native identity is supplied separately by the host. */
export function parseAutomationCompletionReceipt(value: unknown): AutomationCompletionReceipt {
  return AutomationCompletionReceiptParam.parse(value)
}

export function automationCompletionReceiptHash(receipt: AutomationCompletionReceipt): string {
  return canonicalAgentSessionDigest(receipt)
}

/** Artifact bytes must be read at ingress; a path and a self-reported hash are not verification. */
export async function verifyAutomationReceiptArtifacts(
  receipt: AutomationCompletionReceipt,
  readArtifact: (uri: string) => Promise<Uint8Array>
): Promise<void> {
  if (receipt.artifacts.reduce((bytes, artifact) => bytes + artifact.size, 0) > 64 * 1024 * 1024) {
    throw new Error('Receipt artifacts exceed the verification byte budget.')
  }
  for (const artifact of receipt.artifacts) {
    const bytes = await readArtifact(artifact.uri)
    if (
      bytes.byteLength !== artifact.size ||
      createHash('sha256').update(bytes).digest('hex') !== artifact.sha256
    ) {
      throw new Error('Automation receipt artifact does not match its stored bytes.')
    }
  }
}
