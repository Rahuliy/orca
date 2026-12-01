import { randomUUID } from 'node:crypto'
import type { Automation } from '../../../shared/automations/automation-definition'
import type { RuntimeAutomationCloseout } from './runtime-automation-closeout'

export function automationSupportsReceiptClosure(automation: Automation): boolean {
  return (
    automation.executionTargetType === 'local' &&
    !!automation.bot &&
    !automation.reuseSession &&
    automation.bot.runsIn === 'new' &&
    !automation.bot.chat &&
    (automation.bot.resultsTo ?? 'chat') === 'chat' &&
    !automation.bot.letBotReact
  )
}

export async function configureAutomationCloseoutPolicy(
  owner: RuntimeAutomationCloseout,
  id: string,
  enabled: boolean,
  beforeWrite: () => void
): Promise<Automation> {
  if (!enabled) {
    owner.disabling.add(id)
  }
  return owner.service.runInAutomationLane(id, async () => {
    beforeWrite()
    const automation = owner.store.listAutomations().find((entry) => entry.id === id)
    if (!automation) {
      throw new Error('Automation not found.')
    }
    if (enabled && !automationSupportsReceiptClosure(automation)) {
      throw new Error(
        'Receipt closure requires fresh local bot conversations returning to their existing Home.'
      )
    }
    const updated = owner.store.updateAutomation(id, {
      receiptClosePolicy: enabled ? { activationId: randomUUID(), activatedAt: Date.now() } : null
    })
    await owner.store.flushPendingOrThrowAsync()
    if (enabled) {
      owner.disabling.delete(id)
    }
    if (!enabled) {
      for (const run of owner.store.listAutomationRuns(id)) {
        if (run.closeout) {
          void owner.leases.get(run.chatSessionId ?? '')?.release()
          owner.schedule(run)
        }
      }
    }
    owner.runtime.notifyAutomationsChanged()
    return updated
  })
}
