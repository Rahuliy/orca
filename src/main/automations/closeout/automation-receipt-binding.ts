import { timingSafeEqual } from 'node:crypto'
import type { RuntimeAutomationCloseout } from './runtime-automation-closeout'
import type { AutomationCloseoutBinding } from '../../../shared/automations/history/automation-run-closeout'

export function resolveAutomationReceiptContext(
  owner: RuntimeAutomationCloseout,
  sessionId: string,
  spawnToken: string
) {
  const binding = resolveAutomationReceiptCaller(owner, sessionId, spawnToken)
  const launchDirectory = owner.host().deps.store.requireWritableRecord(sessionId).launchDirectory
  if (!launchDirectory) {
    throw new Error('The native automation launch directory is unavailable.')
  }
  return { binding, launchDirectory }
}

export function resolveAutomationReceiptBinding(
  owner: RuntimeAutomationCloseout,
  runId: string,
  sessionId: string,
  spawnToken: string
): AutomationCloseoutBinding | null {
  const run = owner.read(runId)
  const record = owner.host().deps.store.requireWritableRecord(sessionId)
  const binding = run?.closeout?.binding
  const nativeToken = record.lease.ownerProcess?.spawnToken
  const proof = typeof spawnToken === 'string' ? Buffer.from(spawnToken) : null
  if (
    !nativeToken ||
    !proof ||
    proof.length !== Buffer.byteLength(nativeToken) ||
    !timingSafeEqual(proof, Buffer.from(nativeToken))
  ) {
    return null
  }
  return binding &&
    record.lease.runtimeFence === binding.runtimeFence &&
    record.location.workspaceId === binding.workspaceId &&
    (record.providerContextBoundary?.afterFence ?? 0) === binding.contextGeneration &&
    !record.lease.unreconciled
    ? binding
    : null
}

export function resolveAutomationReceiptCaller(
  owner: RuntimeAutomationCloseout,
  sessionId: string,
  spawnToken: string
): AutomationCloseoutBinding {
  const candidates = owner.store
    .listAutomationRuns()
    .filter((run) => run.closeout?.binding.sessionId === sessionId)
  if (candidates.length !== 1) {
    throw new Error('The calling session has no exclusive native automation run.')
  }
  const binding = resolveAutomationReceiptBinding(owner, candidates[0].id, sessionId, spawnToken)
  if (!binding) {
    throw new Error('Automation receipt caller has no native run binding.')
  }
  return binding
}
