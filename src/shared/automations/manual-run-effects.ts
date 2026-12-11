// The immutable session identity keeps the restriction across acquisition, reopen and provider changes.
const READ_ONLY_SESSION_PREFIX = 'manual-read-only-'
const UUID = /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/

export type ManualRunEffects = 'read-only'

export function manualReadOnlySessionId(id: string, workflowId: string, pageId: string): string {
  return `${READ_ONLY_SESSION_PREFIX}${workflowId}_${pageId}_${id}`
}

export function isManualReadOnlySession(sessionId: string): boolean {
  return sessionId.startsWith(READ_ONLY_SESSION_PREFIX)
}

export function manualReadOnlyScope(
  sessionId: string
): { workflowId: string; pageId: string } | null {
  const parts = sessionId.slice(READ_ONLY_SESSION_PREFIX.length).split('_')
  return isManualReadOnlySession(sessionId) &&
    parts.length === 3 &&
    UUID.test(parts[0]) &&
    /^[a-f0-9]{32}$/.test(parts[1]) &&
    UUID.test(parts[2])
    ? { workflowId: parts[0], pageId: parts[1] }
    : null
}

export function manualNotionPage(prompt: string): string | null {
  const matches = [...prompt.matchAll(/\bWorkboard\s+([a-f0-9]{32})\b/gi)]
  return matches.length === 1 ? matches[0][1].toLowerCase() : null
}

export function manualCreationContext(
  input: {
    envelope: { sessionId: string }
    agent: string
    resumeFrom?: unknown
    forkFrom?: unknown
  },
  source: (sessionId: string) => ManualReadOnlyScope | null
): { purpose: 'read' | 'launch'; manual: ManualReadOnlyScope | null } {
  if (!isManualReadOnlySession(input.envelope.sessionId)) {
    return { purpose: 'launch', manual: null }
  }
  if (
    !manualReadOnlyScope(input.envelope.sessionId) ||
    input.agent !== 'codex' ||
    input.resumeFrom ||
    input.forkFrom
  ) {
    throw new Error('Restricted manual creation requires a fresh native Codex session.')
  }
  const manual = source(input.envelope.sessionId)
  if (!manual) {
    throw new Error('No current host-owned manual invocation admission.')
  }
  return { purpose: 'read', manual }
}

export type ManualRunAdmission = {
  callerKey: string
  providerExecutable?: string
  signal?: AbortSignal
}

export type ManualReadOnlyScope = {
  workflowId: string
  workspaceId: string
  pageId: string
  definition: string
  callerKey: string
  outputDirectory: string
  providerExecutable?: string
}

export type ManualRunRequest = [
  automationId: string,
  effects?: ManualRunEffects,
  admission?: ManualRunAdmission
]
