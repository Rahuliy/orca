import type { RuntimeAutomationCloseout } from './runtime-automation-closeout'
import { automationFinalTurn } from './automation-closeout-journal'
import { sameAutomationCloseoutBinding } from './automation-run-closeout'
import { observeStructuredSend } from '../../native-chat/agent-session-wire/delivery/structured-agent-session-send-observation'
import { resolveChatAutomationRun } from '../observation/automation-chat-run-observation'

export function scheduleAutomationCommittedTurn(
  owner: RuntimeAutomationCloseout,
  sessionId: string
): void {
  const run = owner.store
    .listAutomationRuns()
    .find((run) => run.closeout?.binding.sessionId === sessionId)
  if (run) {
    owner.schedule(run)
  }
}

/** Reconcile only a host-owned opening turn, using the existing completion writer and lane. */
export async function reconcileAutomationNativeCompletion(
  owner: RuntimeAutomationCloseout,
  runId: string
): Promise<void> {
  const run = owner.read(runId)
  const binding = run?.closeout?.binding
  if (
    !run?.closeout ||
    !binding ||
    binding.origin.kind !== 'workspace' ||
    run.status !== 'dispatched'
  ) {
    return
  }
  const host = owner.host()
  const record = host.deps.store.requireWritableRecord(binding.sessionId)
  if (
    record.lease.unreconciled ||
    record.lease.runtimeFence !== binding.runtimeFence ||
    record.location.workspaceId !== binding.workspaceId ||
    (record.providerContextBoundary?.afterFence ?? 0) !== binding.contextGeneration
  ) {
    return
  }
  const final = await automationFinalTurn(host, run.closeout)
  if (!final) {
    return
  }
  const observed = await observeStructuredSend(
    host,
    {
      sessionId: binding.sessionId,
      clientMessageId: binding.promptMessageId
    },
    { withoutToolOutput: true }
  )
  const { observation } = resolveChatAutomationRun(
    observed.journal,
    binding.promptMessageId,
    record.provider
  )
  const current = owner.read(runId)
  if (
    !observation ||
    !current?.closeout ||
    current.status !== 'dispatched' ||
    !sameAutomationCloseoutBinding(current.closeout.binding, binding)
  ) {
    return
  }
  await owner.service.markDispatchResult({
    runId,
    ...observation,
    error: current.error ?? observation.error
  })
}
