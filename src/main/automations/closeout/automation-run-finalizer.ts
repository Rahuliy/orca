import { randomUUID } from 'node:crypto'
import type { AutomationRun } from '../../../shared/automations/history/automation-run'
import type { AutomationRunCloseout } from '../../../shared/automations/history/automation-run-closeout'
import type { StructuredAgentSessionCloseWork } from '../../native-chat/agent-session-wire/termination/structured-agent-session-close-work'
import type {
  StructuredAgentSessionCloseOutcome,
  StructuredSessionSurface
} from '../../runtime/agent-session/lifecycle/structured-agent-session-close'
import type { AutomationInputLease } from './automation-input-lease'
import { automationCloseoutHold, type AutomationReceiptPolicy } from './automation-run-closeout'

export type AutomationFinalizerPorts = {
  run(): AutomationRun
  readCommitted(): Promise<AutomationRunCloseout | null>
  write(closeout: AutomationRunCloseout): Promise<void>
  policy(): AutomationReceiptPolicy
  identityCurrent(allowStopped: boolean): boolean
  homeCurrent(): boolean
  workCurrent(): boolean
  resultCurrent(closeout: AutomationRunCloseout): Promise<boolean>
  inputCurrent(): boolean
  lease(): AutomationInputLease
  finalTurn(): Promise<AutomationRunCloseout['finalTurn'] | null>
  homeReturn(
    closeout: AutomationRunCloseout
  ): Promise<NonNullable<AutomationRunCloseout['homeReturn']>>
  captureSurface(): StructuredSessionSurface | null
  close(
    surface: StructuredSessionSurface,
    admit: (work: StructuredAgentSessionCloseWork) => boolean,
    admitRetirement: () => boolean
  ): Promise<StructuredAgentSessionCloseOutcome>
  stopped(): boolean
  retired(): boolean
  retire(surface: StructuredSessionSurface, admit: () => boolean): Promise<boolean>
  reveal(): Promise<void>
}

/** Receipt ingress never invokes this synchronously from a provider's last tool call. */
export async function finalizeAutomationRun(ports: AutomationFinalizerPorts): Promise<void> {
  let run = ports.run()
  let closeout = (await ports.readCommitted()) ?? run.closeout
  if (!closeout) {
    return
  }
  if (closeout.state === 'closed') {
    if (run.status === 'completed' && !run.error) {
      return
    }
    await ports.reveal()
    await ports.write({
      ...closeout,
      state: 'retained',
      reason: run.error ? 'return-failed' : 'failed-run'
    })
    return
  }
  const save = async (change: Partial<AutomationRunCloseout>) => {
    closeout = { ...closeout!, ...change }
    await ports.write(closeout)
    run = ports.run()
  }
  const retain = (reason: AutomationRunCloseout['reason'], holdDetail?: string) =>
    save({ state: closeout!.close ? 'close-pending' : 'retained', reason, holdDetail })
  if (closeout.revoked) {
    await retain('personal-takeover')
    return
  }
  if (!ports.workCurrent()) {
    await retain('active-work', 'native-child-dispatch-pending-or-active')
    return
  }
  if (!ports.inputCurrent()) {
    await retain('input-custody-unavailable', 'input-census-changed-or-unreconciled-client')
    return
  }
  if (!ports.identityCurrent(!!closeout.close) || !ports.homeCurrent()) {
    await retain('identity-changed')
    return
  }
  const policy = ports.policy()
  if (
    !policy.enabled ||
    policy.activationId !== closeout.policy.activationId ||
    policy.activatedAt !== closeout.policy.activatedAt
  ) {
    await retain('policy-disabled')
    return
  }
  if (!closeout.receipt) {
    await retain('awaiting-receipt')
    return
  }
  if (!closeout.close) {
    let turn: Awaited<ReturnType<AutomationFinalizerPorts['finalTurn']>>
    try {
      turn = await ports.finalTurn()
    } catch {
      await retain('awaiting-final-turn', 'final-turn-not-exclusive-or-open-prompt')
      return
    }
    if (!turn) {
      await retain('awaiting-final-turn')
      return
    }
    if (
      closeout.finalTurn &&
      (closeout.finalTurn.turnItemId !== turn.turnItemId ||
        closeout.finalTurn.outcome !== turn.outcome)
    ) {
      await retain('identity-changed')
      return
    }
    if (!closeout.finalTurn) {
      await save({ finalTurn: turn })
    }
    const hold = automationCloseoutHold(
      { ...run, closeout: { ...closeout, returnError: undefined } },
      policy,
      closeout.binding
    )
    if (hold !== 'awaiting-home-return' && hold !== 'input-custody-unavailable') {
      await retain(hold)
      return
    }
    if (
      closeout.binding.destination.kind !== 'receipt-file' &&
      (!closeout.homeReturn || closeout.returnError)
    ) {
      try {
        await save({ homeReturn: await ports.homeReturn(closeout), returnError: undefined })
      } catch (error) {
        await save({ returnError: String(error), state: 'retained', reason: 'return-failed' })
        return
      }
    }
  }
  const resultCurrent = async () => {
    if (await ports.resultCurrent(closeout!)) {
      return true
    }
    if (closeout!.close) {
      await ports.reveal()
    }
    await retain('result-unavailable', 'original-result-or-final-turn-evidence-unavailable')
    return false
  }
  if (!(await resultCurrent())) {
    return
  }
  const lease = ports.lease()
  let released = false
  const boundaryHold = (): AutomationRunCloseout['reason'] => {
    const now = ports.policy(),
      current = ports.run()
    if (
      !now.enabled ||
      now.activationId !== closeout!.policy.activationId ||
      now.activatedAt !== closeout!.policy.activatedAt
    ) {
      return 'policy-disabled'
    }
    if (!ports.workCurrent()) {
      return 'active-work'
    }
    if (current.error) {
      return 'return-failed'
    }
    if (current.status !== 'completed') {
      return 'failed-run'
    }
    if (!ports.identityCurrent(ports.stopped()) || !ports.homeCurrent()) {
      return 'identity-changed'
    }
    return 'input-custody-unavailable'
  }
  const admitted = () => {
    const now = ports.policy()
    const current = ports.run()
    return (
      current.status === 'completed' &&
      !current.error &&
      !closeout!.revoked &&
      ports.inputCurrent() &&
      ports.workCurrent() &&
      ports.identityCurrent(ports.stopped()) &&
      ports.homeCurrent() &&
      now.enabled &&
      now.activationId === closeout!.policy.activationId &&
      now.activatedAt === closeout!.policy.activatedAt &&
      lease.current()
    )
  }
  try {
    if (!(await lease.prepare())) {
      await retain('input-custody-unavailable', lease.failureReason)
      return
    }
    if (!(await lease.confirm()) || !admitted()) {
      await retain(boundaryHold(), lease.failureReason ?? 'admission-veto')
      return
    }
    if (!(await resultCurrent())) {
      return
    }
    if (!admitted()) {
      if (closeout.close) {
        await ports.reveal()
      }
      await retain(boundaryHold(), 'admission-changed-during-result-readback')
      return
    }
    if (!closeout.close) {
      const surface = ports.captureSurface()
      if (!surface || surface.tableId === null) {
        await retain('identity-changed', 'the-captured-native-tab-is-absent')
        return
      }
      await save({
        close: { intentId: randomUUID(), phase: 'intent', surface },
        state: 'close-pending',
        reason: 'close-pending'
      })
      let admissionHold: string | undefined
      const outcome = await ports.close(
        surface,
        (work) => {
          if (work.sessionId !== closeout!.binding.sessionId) {
            admissionHold = 'session-lane-replaced'
          } else if (work.inputState !== 'empty') {
            admissionHold = `native-input-custody-${work.inputState ?? 'unknown'}`
          } else if (work.state !== 'idle') {
            admissionHold = `native-input-or-work-${work.state}`
          } else if (!admitted()) {
            admissionHold = 'policy-input-or-ownership-changed-at-admission'
          }
          return admissionHold === undefined
        },
        admitted
      )
      if (!outcome.stopped || !ports.stopped()) {
        await retain(
          'close-pending',
          admissionHold ?? outcome.reason ?? 'owned-provider-exit-proof-unavailable'
        )
        return
      }
      await save({ close: { ...closeout.close!, phase: 'stopped' } })
    } else if (!ports.stopped()) {
      // An intent without durable native stop proof is ambiguous; never repeat Stop after a crash.
      await retain('close-pending')
      return
    }
    if (!(await lease.confirm()) || !admitted()) {
      await ports.reveal()
      await retain(boundaryHold(), lease.failureReason ?? 'admission-veto')
      return
    }
    if (!(await resultCurrent())) {
      return
    }
    if (!admitted()) {
      if (closeout.close) {
        await ports.reveal()
      }
      await retain(boundaryHold(), 'admission-changed-during-result-readback')
      return
    }
    if (!ports.retired() && !(await ports.retire(closeout.close!.surface, admitted))) {
      await ports.reveal()
      await retain('close-pending')
      return
    }
    await save({ close: { ...closeout.close!, phase: 'retired' } })
    const releaseAccepted = await lease.release()
    released = true
    if (!ports.retired() || !ports.homeCurrent() || !releaseAccepted || !admitted()) {
      await ports.reveal()
      await retain('input-custody-unavailable')
      return
    }
    await save({ state: 'closed', reason: 'closed' })
    if (!admitted() || !ports.retired() || !ports.homeCurrent()) {
      await ports.reveal()
      await retain('input-custody-unavailable', 'custody-changed-during-close-commit')
    }
  } finally {
    if (!released) {
      await lease.release()
    }
  }
}
