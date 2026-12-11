export type AutomationInputClient = { windowId: number; documentId: string }

export type AutomationInputLeaseRequest = {
  requestId: string
  token: string
  sessionId: string
  worktreeId: string
  contextGeneration: number
  phase: 'prepare' | 'confirm' | 'retire' | 'release' | 'reconcile'
  targets?: readonly { worktreeId: string; tabId: string }[]
}

export type AutomationInputLeaseReply = {
  protocolVersion: 2
  requestId: string
  token: string
  sessionId: string
  frozen: boolean
  dirty?: boolean
}
