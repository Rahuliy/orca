import { randomUUID } from 'node:crypto'
import type {
  AutomationInputClient,
  AutomationInputLeaseReply,
  AutomationInputLeaseRequest
} from '../../../shared/automations/automation-input-lease'
import type { RuntimeDesktopSurface } from '../../runtime/construction/runtime-desktop-surface'

type Desktop = Pick<
  RuntimeDesktopSurface,
  'requestRenderer' | 'automationInputClients' | 'automationInputEpoch'
>

/** A per-run lease over the native census, never an idle/subscriber-count inference. */
export class AutomationInputLease {
  readonly token = randomUUID()
  private readonly clients: readonly AutomationInputClient[] | null
  private revoked = false
  private prepared = false
  failureReason: string | undefined
  private readonly epoch: number | undefined

  constructor(
    private readonly desktop: Desktop,
    readonly sessionId: string,
    private readonly contextGeneration: number,
    private readonly worktreeId: string
  ) {
    this.clients = desktop.automationInputClients?.() ?? null
    this.epoch = desktop.automationInputEpoch?.()
  }

  revoke(windowId: number, documentId: string, token: string): boolean {
    if (
      token !== this.token ||
      !this.clients?.some(
        (client) => client.windowId === windowId && client.documentId === documentId
      )
    ) {
      return false
    }
    this.revoked = true
    this.failureReason = 'desktop-input-intent'
    return true
  }

  current(): boolean {
    if (this.revoked || !this.prepared || !this.clients) {
      return false
    }
    const now = this.desktop.automationInputClients?.()
    const current =
      this.epoch !== undefined &&
      this.epoch === this.desktop.automationInputEpoch?.() &&
      !!now &&
      JSON.stringify(now) === JSON.stringify(this.clients)
    if (!current) {
      this.failureReason ??= 'input-document-census-changed'
    }
    return current
  }

  async prepare(): Promise<boolean> {
    this.prepared = await this.ask('prepare')
    return this.current()
  }

  async confirm(): Promise<boolean> {
    return this.current() && (await this.ask('confirm')) && this.current()
  }

  async release(): Promise<boolean> {
    const accepted = await this.ask('release')
    return accepted && this.current()
  }

  async retire(targets: NonNullable<AutomationInputLeaseRequest['targets']>): Promise<boolean> {
    if (targets.some((target) => target.worktreeId !== this.worktreeId)) {
      this.failureReason = 'input-retirement-workspace-changed'
      return false
    }
    return this.current() && (await this.ask('retire', targets)) && this.current()
  }

  private async ask(
    phase: AutomationInputLeaseRequest['phase'],
    targets?: AutomationInputLeaseRequest['targets']
  ): Promise<boolean> {
    if (!this.clients) {
      this.failureReason = 'input-client-census-unknown'
      return false
    }
    const answers = await Promise.allSettled(
      this.clients.map(async (client) => {
        const reply = await this.desktop.requestRenderer<AutomationInputLeaseReply>(
          client.windowId,
          {
            channel: 'ui:automationInputLease',
            mainFrameOnly: true,
            replyChannel: 'ui:automationInputLeaseReply',
            payload: {
              phase,
              token: this.token,
              sessionId: this.sessionId,
              worktreeId: this.worktreeId,
              contextGeneration: this.contextGeneration,
              ...(targets ? { targets } : {})
            },
            timeoutMs: 5_000,
            timeoutMessage: 'Automation input client did not acknowledge its lease.'
          }
        )
        return (
          reply.protocolVersion === 2 &&
          reply.token === this.token &&
          reply.sessionId === this.sessionId &&
          reply.frozen === true
        )
      })
    )
    const accepted = answers.every((answer) => answer.status === 'fulfilled' && answer.value)
    if (!accepted) {
      this.revoked = true
      const rejected = answers.find((answer) => answer.status === 'rejected')
      this.failureReason ??= rejected
        ? `input-client-ack-unavailable:${rejected.reason instanceof Error ? rejected.reason.message : 'unknown'}`
        : 'input-client-refused-or-replayed-ack'
    }
    return accepted
  }
}
