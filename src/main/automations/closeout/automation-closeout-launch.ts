import {
  automationReturnTargetCurrent,
  resolveAutomationReturnTarget
} from './automation-return-target'
import type { RuntimeAutomationCloseout } from './runtime-automation-closeout'
import type { Automation } from '../../../shared/automations/automation-definition'
import type { AutomationRun } from '../../../shared/automations/history/automation-run'
import type { AutomationRunCloseout } from '../../../shared/automations/history/automation-run-closeout'
import type { StructuredSessionOpening } from '../../native-chat/agent-session-wire/acquisition/structured-agent-session-create-options'
import { nextAgentSessionFence } from '../../../shared/agent-session/lifecycle/leases/agent-session-next-fence'
import { getRuntimeDesktopSurface } from '../../runtime/construction/runtime-desktop-surface'
import { captureAutomationRunCloseout } from './automation-run-closeout'
import { automationSupportsReceiptClosure } from './automation-closeout-policy'

export async function persistFreshAutomationCloseout(
  owner: RuntimeAutomationCloseout,
  requested: AutomationRun,
  opening: StructuredSessionOpening,
  closeout: AutomationRunCloseout
): Promise<void> {
  const directory =
    opening.record.launchDirectory ??
    (await owner.host().deps.resolveWorkspacePath?.(opening.record.location.workspaceId))
  if (directory && opening.pinLaunchDirectory) {
    opening.pinLaunchDirectory(directory)
  } else if (closeout.binding.destination.kind === 'receipt-file') {
    throw new Error('The fresh automation launch directory is unavailable.')
  }
  await owner.writer.updateRun({
    runId: requested.id,
    status: owner.read(requested.id)!.status,
    sessionKind: 'chat',
    chatSessionId: closeout.binding.sessionId,
    workspaceId: closeout.binding.workspaceId,
    terminalSessionId: null,
    terminalPaneKey: null,
    terminalPtyId: null,
    closeout
  })
}

/** Called only from the host's actual unreplayed founding branch, before prompt admission. */
export function captureFreshAutomationCloseout(
  owner: RuntimeAutomationCloseout,
  automation: Automation,
  requested: AutomationRun,
  opening: StructuredSessionOpening,
  externalEpoch: number
): AutomationRunCloseout | undefined {
  if (
    !opening.fresh ||
    !automationSupportsReceiptClosure(automation) ||
    !requested.receiptCloseRequested ||
    !automation.receiptClosePolicy
  ) {
    return
  }
  const run = owner.read(requested.id)
  const home = automation.bot
    ? owner.store.getBots().find((bot) => bot.id === automation.bot!.botId)?.chatSessionId
    : undefined
  let destination = requested.receiptCloseRequested.returnTarget
  if (automation.bot && home) {
    try {
      destination = resolveAutomationReturnTarget(owner, { kind: 'structured', sessionId: home })
    } catch {
      return
    }
  }
  const desktop = getRuntimeDesktopSurface()
  const clients = desktop.automationInputClients?.()
  const epoch = desktop.automationInputEpoch?.()
  if (
    !run ||
    (!automation.bot && opening.record.location.workspaceId !== automation.workspaceId) ||
    !destination ||
    !automationReturnTargetCurrent(owner, destination) ||
    (destination.kind === 'structured' && destination.sessionId === opening.record.sessionId) ||
    opening.record.location.executionHostId !== 'local' ||
    opening.record.location.wslDistro ||
    opening.record.providerHandleChain.length ||
    opening.record.forkedFrom ||
    automation.receiptClosePolicy.activationId !== requested.receiptCloseRequested.activationId
  ) {
    return
  }
  const closeout = captureAutomationRunCloseout(
    run,
    { enabled: true, ...requested.receiptCloseRequested },
    {
      origin: 'fresh-local-chat',
      protectedSession: false,
      binding: {
        automationId: automation.id,
        origin: automation.bot
          ? { kind: 'bot', botId: automation.bot.botId }
          : { kind: 'workspace' },
        destination,
        runId: run.id,
        workspaceId: opening.record.location.workspaceId,
        sessionId: opening.record.sessionId,
        launchOperationId: opening.operationId,
        promptMessageId: opening.messageId,
        runtimeFence: nextAgentSessionFence(opening.record.lease),
        contextGeneration: opening.record.providerContextBoundary?.afterFence ?? 0
      }
    }
  )
  if (!closeout) {
    return
  }
  if (clients && epoch !== undefined) {
    closeout.inputCensus = {
      epoch,
      clients: structuredClone(clients),
      externalEpoch: externalEpoch
    }
  } else {
    closeout.revoked = { reason: 'input-client-census-unknown', at: Date.now() }
  }
  return closeout
}
