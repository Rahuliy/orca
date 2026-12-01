export type AutomationReturnSelection =
  | { kind: 'structured'; sessionId: string }
  | { kind: 'run-mailbox'; runId: string }

export type AutomationReturnTarget = { schemaVersion: 1 } & (
  | { kind: 'structured'; sessionId: string; workspaceId: string; contextGeneration: number }
  | {
      kind: 'run-mailbox'
      runId: string
      consumerGeneration: number
      runtimeId: string
      ptyId: string
      terminalHandle: string
      paneKey: string
      processIncarnation: string
      workspaceId: string
    }
)

export type AutomationReceiptClosePolicy = {
  activationId: string
  activatedAt: number
  returnTarget?: AutomationReturnTarget
}
