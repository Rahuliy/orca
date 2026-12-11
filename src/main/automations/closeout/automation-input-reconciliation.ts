import { randomUUID } from 'node:crypto'
import type { RuntimeAutomationCloseout } from './runtime-automation-closeout'
import type { AutomationInputLeaseReply } from '../../../shared/automations/automation-input-lease'
import { getRuntimeDesktopSurface } from '../../runtime/construction/runtime-desktop-surface'

/** A new desktop document checks its private store after hydration; bodies never cross this boundary. */
export async function reconcileAutomationDesktopInput(
  owner: RuntimeAutomationCloseout,
  windowId: number,
  documentId: string
): Promise<boolean> {
  const desktop = getRuntimeDesktopSurface()
  const current = () =>
    desktop
      .automationInputClients?.()
      ?.some((client) => client.windowId === windowId && client.documentId === documentId)
  for (const run of owner.store.listAutomationRuns()) {
    const closeout = run.closeout
    if (!closeout || closeout.state !== 'closed' || !current()) {
      continue
    }
    const token = randomUUID()
    const reply = await desktop
      .requestRenderer<AutomationInputLeaseReply>(windowId, {
        channel: 'ui:automationInputLease',
        replyChannel: 'ui:automationInputLeaseReply',
        mainFrameOnly: true,
        payload: {
          phase: 'reconcile',
          token,
          sessionId: closeout.binding.sessionId,
          worktreeId: closeout.binding.workspaceId,
          contextGeneration: closeout.binding.contextGeneration
        },
        timeoutMs: 5_000,
        timeoutMessage: 'Automation draft reconciliation is unavailable.'
      })
      .catch(() => null)
    if (!reply) {
      owner.noteSessionInput(
        closeout.binding.sessionId,
        undefined,
        'private-draft-reconciliation-unavailable'
      )
      return false
    }
    if (
      !current() ||
      reply.protocolVersion !== 2 ||
      reply.token !== token ||
      reply.sessionId !== closeout.binding.sessionId ||
      typeof reply.dirty !== 'boolean' ||
      reply.frozen !== false
    ) {
      owner.noteSessionInput(
        closeout.binding.sessionId,
        undefined,
        'private-draft-reconciliation-unavailable'
      )
      return false
    }
    if (
      current() &&
      reply?.protocolVersion === 2 &&
      reply.token === token &&
      reply.sessionId === closeout.binding.sessionId &&
      reply.dirty === true
    ) {
      owner.noteSessionInput(
        closeout.binding.sessionId,
        undefined,
        'private-input-reconciled-after-retirement'
      )
    }
  }
  return current() === true
}
