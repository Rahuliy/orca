import type {
  AutomationReceiptClosePolicy,
  AutomationReturnTarget
} from '../automation-return-target'

/** Native-only closeout evidence. No RPC may accept this record from a job. */
export type AutomationReceiptCloseRequest = AutomationReceiptClosePolicy & {
  retentionReason?: string
}

export function captureAutomationReceiptCloseRequest(
  policy: AutomationReceiptClosePolicy | null | undefined,
  now: number
): { receiptCloseRequested?: AutomationReceiptCloseRequest } {
  return policy && now >= policy.activatedAt
    ? {
        receiptCloseRequested: {
          ...policy,
          retentionReason: 'fresh-local-ownership-unconfirmed-or-unsupported'
        }
      }
    : {}
}

export type AutomationCloseoutBinding = {
  automationId: string
  origin: { kind: 'bot'; botId: string } | { kind: 'workspace' }
  destination: AutomationReturnTarget
  runId: string
  workspaceId: string
  sessionId: string
  launchOperationId: string
  promptMessageId: string
  runtimeFence: number
  contextGeneration: number
}

export type AutomationCompletionReceipt = {
  schemaVersion: 1
  receiptId: string
  jobKey: string
  kind: 'completion' | 'delivered'
  outcome: 'success' | 'no-work' | 'failed'
  completedAt: number
  summary: string
  openWork: readonly { summary: string; owner: string }[]
  sources: readonly string[]
  evidence: readonly { uri: string; messageId?: string }[]
  artifacts: readonly { uri: string; sha256: string; size: number }[]
  recovery: string
}

export type AutomationReceiptFile = { uri: string; sha256: string; size: number }

export type AutomationCloseoutHold =
  | 'active-work'
  | 'result-unavailable'
  | 'awaiting-receipt'
  | 'failed-receipt'
  | 'failed-run'
  | 'awaiting-final-turn'
  | 'return-failed'
  | 'awaiting-home-return'
  | 'identity-changed'
  | 'policy-disabled'
  | 'input-custody-unavailable'
  | 'personal-takeover'
  | 'close-pending'

export type AutomationRunCloseout = {
  schemaVersion: 2
  /** Captured at the trusted fresh launch, never inferred for retained runs. */
  binding: AutomationCloseoutBinding
  policy: { activationId: string; activatedAt: number }
  inputCensus?: {
    epoch: number
    clients: readonly { windowId: number; documentId: string }[]
    externalEpoch: number
  }
  receipt?: {
    binding: AutomationCloseoutBinding
    body: AutomationCompletionReceipt
    resultFile?: AutomationReceiptFile
    sha256: string
  }
  finalTurn?: {
    promptMessageId: string
    turnItemId: string
    journalCursor: string
    outcome: 'success' | 'failed' | 'interrupted'
  }
  homeReturn?: {
    destination: AutomationReturnTarget
    itemId: string
    journalCursor: string
    receiptSha256: string
  }
  /** Storage acceptance, never evidence that Home or a person read the result. */
  returnError?: string
  revoked?: { reason: string; at: number }
  close?: {
    intentId: string
    phase: 'intent' | 'stopped' | 'retired'
    surface: {
      tableId: string | null
      presentation?: {
        raw: { worktreeId: string; tabId: string } | null
        saved: readonly { worktreeId: string; tabId: string }[]
      }
    }
  }
  state: 'retained' | 'close-pending' | 'closed'
  reason: AutomationCloseoutHold | 'closed'
  holdDetail?: string
}

/** The marker survives policy rollback; legacy cleanup never owns these resources. */
export function hasAutomationReceiptCloseout(run: {
  closeout?: unknown
  receiptCloseRequested?: unknown
}): boolean {
  return run.closeout !== undefined || run.receiptCloseRequested !== undefined
}
