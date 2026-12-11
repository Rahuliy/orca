import { botHomes } from '../../../shared/bots/bot-home-of'
import { automationResultFileCurrent } from './automation-receipt-file'
import { readAutomationReceiptArtifact } from './automation-receipt-artifacts'
import { automationReturnTargetCurrent } from './automation-return-target'
import type { RuntimeAutomationCloseout } from './runtime-automation-closeout'
import { finalizeAutomationRun } from './automation-run-finalizer'
import { automationFinalTurn, readAutomationCloseoutJournal } from './automation-closeout-journal'
import { commitAutomationHomeReturn } from './automation-home-return'
import { AutomationInputLease } from './automation-input-lease'
import { getRuntimeDesktopSurface } from '../../runtime/construction/runtime-desktop-surface'
import {
  captureStructuredSessionSurface,
  closeStructuredAgentSessionChild,
  retireCapturedStructuredSessionSurface,
  structuredSessionRetirementSettled
} from '../../runtime/agent-session/lifecycle/structured-agent-session-close'
import { structuredSessionTabRetired } from '../../runtime/orchestration/terminal-authority/structured-sessions/structured-worker-custody'
import {
  resolveStructuredWorkerIdentityForSession,
  structuredSessionCloseSettled
} from '../../runtime/orchestration/terminal-authority/structured-sessions/structured-worker-authority'
import { isOrcaSessionId } from '../../../shared/agent-session/identity/orca-session-address'
import { automationSupportsReceiptClosure } from './automation-closeout-policy'

export async function finalizeRuntimeAutomationCloseout(
  owner: RuntimeAutomationCloseout,
  runId: string
): Promise<void> {
  const { runtime, store } = owner
  const run = () => {
    const current = owner.read(runId)
    if (!current?.closeout) {
      throw new Error('The automation closeout disappeared.')
    }
    return current
  }
  const binding = run().closeout!.binding
  const host = owner.host()
  const definition = () =>
    store.listAutomations().find((entry) => entry.id === binding.automationId)
  const bot = () => store.getBots().find((entry) => entry.id === definition()?.bot?.botId)
  const homeCurrent = () =>
    automationReturnTargetCurrent(owner, binding.destination) &&
    (binding.origin.kind === 'bot'
      ? definition()?.bot?.botId === binding.origin.botId &&
        binding.destination.kind === 'structured' &&
        bot()?.chatSessionId === binding.destination.sessionId
      : !definition()?.bot &&
        definition()?.workspaceId === binding.workspaceId &&
        JSON.stringify(definition()?.receiptClosePolicy?.returnTarget) ===
          JSON.stringify(binding.destination))
  const stopped = () => {
    const record = host.deps.store.requireWritableRecord(binding.sessionId)
    return (
      record.lease.claimStatus === 'released' &&
      record.lease.deathEvidence?.ownerFence === binding.runtimeFence &&
      structuredSessionCloseSettled(binding.sessionId)
    )
  }
  const identityCurrent = (allowStopped: boolean) => {
    const current = run()
    const record = host.deps.store.requireWritableRecord(binding.sessionId)
    const db = runtime.getOrchestrationDb()
    return (
      current.chatSessionId === binding.sessionId &&
      current.workspaceId === binding.workspaceId &&
      current.sessionKind === 'chat' &&
      record.location.executionHostId === 'local' &&
      !record.location.wslDistro &&
      record.location.workspaceId === binding.workspaceId &&
      !record.lease.unreconciled &&
      (record.providerContextBoundary?.afterFence ?? 0) === binding.contextGeneration &&
      (record.lease.runtimeFence === binding.runtimeFence || (allowStopped && stopped())) &&
      !store
        .getBots()
        .some((entry) => botHomes(entry).some((home) => home.sessionId === binding.sessionId)) &&
      runtime.chatTabPeople(binding.sessionId).every((person) => person === 'owner') &&
      !resolveStructuredWorkerIdentityForSession(binding.sessionId, db) &&
      !(
        isOrcaSessionId(binding.sessionId) &&
        db.getCurrentRunForCoordinator({
          orcaSessionId: binding.sessionId,
          paneKey: null,
          terminalHandle: null
        })
      )
    )
  }
  const retired = () =>
    structuredSessionTabRetired(host, binding.sessionId) &&
    structuredSessionRetirementSettled(host, binding.sessionId, runtime)
  const lease = new AutomationInputLease(
    getRuntimeDesktopSurface(),
    binding.sessionId,
    binding.contextGeneration,
    binding.workspaceId
  )
  owner.leases.set(binding.sessionId, lease)
  try {
    await finalizeAutomationRun({
      run,
      readCommitted: () => readAutomationCloseoutJournal(host, run()),
      write: (closeout) => owner.write(runId, closeout),
      policy: () => {
        const automation = definition()
        const policy = automation?.receiptClosePolicy
        return automation &&
          automationSupportsReceiptClosure(automation) &&
          policy &&
          !owner.disabling.has(binding.automationId)
          ? { enabled: true, ...policy }
          : { enabled: false }
      },
      identityCurrent,
      homeCurrent,
      workCurrent: () =>
        !runtime
          .getOrchestrationDb()
          .listDispatchLinksCreatedByAny({
            orcaSessionIds: [binding.sessionId],
            paneKeys: []
          })
          .some((dispatch) => dispatch.status === 'pending' || dispatch.status === 'dispatched'),
      resultCurrent: async (closeout) => {
        if (binding.destination.kind === 'receipt-file' || closeout.receipt?.resultFile) {
          try {
            if ((await automationFinalTurn(host, closeout))?.outcome !== 'success') {
              return false
            }
          } catch {
            return false
          }
        }
        return automationResultFileCurrent(closeout, (uri) =>
          readAutomationReceiptArtifact(
            uri,
            host.deps.store.requireWritableRecord(binding.sessionId).launchDirectory ?? ''
          )
        )
      },
      stopped,
      retired,
      inputCurrent: () => owner.inputCurrent(run().closeout!),
      lease: () => lease,
      finalTurn: () => automationFinalTurn(host, run().closeout!),
      homeReturn: (closeout) => {
        const automation = definition(),
          existingBot = bot()
        if (!automation || !homeCurrent()) {
          throw new Error('The original Home is unavailable.')
        }
        return commitAutomationHomeReturn(owner, automation, existingBot, closeout)
      },
      captureSurface: () => captureStructuredSessionSurface(host, binding.sessionId, runtime),
      close: (surface, admitClose, admitRetirement) =>
        closeStructuredAgentSessionChild(binding.sessionId, {
          runtime,
          surface,
          admitClose,
          admitRetirement,
          deferRetirement: true,
          skipBotHandover: true
        }),
      retire: async (surface, admit) => {
        const result = await retireCapturedStructuredSessionSurface(
          host,
          binding.sessionId,
          surface,
          runtime,
          false,
          admit,
          true
        )
        if (
          !result.committed ||
          !(await lease.retire([
            ...(surface.presentation?.saved ?? []),
            ...(surface.presentation?.raw ? [surface.presentation.raw] : [])
          ]))
        ) {
          return false
        }
        await runtime.whenStructuredAgentSessionTabChangesSettled()
        return retired()
      },
      reveal: () => owner.reveal(run())
    })
  } finally {
    if (owner.leases.get(binding.sessionId) === lease) {
      owner.leases.delete(binding.sessionId)
    }
  }
}
