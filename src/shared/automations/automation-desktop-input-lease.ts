import type {
  AutomationInputLeaseReply,
  AutomationInputLeaseRequest
} from './automation-input-lease'

/** Body-free, per-document custody; an edit/activation never restores automation ownership. */
export class AutomationDesktopInputLease {
  private readonly participated = new Set<string>()
  private readonly releasedTokens = new Set<string>()
  private readonly frozen = new Map<
    string,
    {
      token: string
      revoked: boolean
      released: boolean
      cancelled?: boolean
      cancelling?: Promise<void>
    }
  >()

  constructor(
    private readonly deps: {
      hydrate(): Promise<void>
      hasPrivateInput(sessionId: string): boolean
      cancel(sessionId: string, token: string): Promise<void>
      retire?(
        sessionId: string,
        targets: NonNullable<AutomationInputLeaseRequest['targets']>
      ): Promise<boolean>
    }
  ) {}

  intent(sessionId: string, afterCancellation?: () => void): boolean {
    const first = !this.participated.has(sessionId)
    this.participated.add(sessionId)
    const lease = this.frozen.get(sessionId)
    if (!lease) {
      if (first) {
        void this.deps.cancel(sessionId, '').catch(() => {})
      }
      return false
    }
    if (lease.cancelled) {
      return false
    }
    lease.revoked = true
    lease.cancelling ??= this.deps
      .cancel(sessionId, lease.token)
      .then(() => {
        lease.cancelled = true
      })
      .catch((error: unknown) => {
        lease.cancelling = undefined
        throw error
      })
    if (afterCancellation) {
      void lease.cancelling.then(afterCancellation).catch(() => {})
    } else {
      void lease.cancelling.catch(() => {})
    }
    return true
  }

  async request(request: AutomationInputLeaseRequest): Promise<AutomationInputLeaseReply> {
    const { sessionId, token, phase } = request
    if (phase === 'reconcile') {
      await this.deps.hydrate()
      return {
        protocolVersion: 2,
        requestId: request.requestId,
        token,
        sessionId,
        frozen: false,
        dirty: this.participated.has(sessionId) || this.deps.hasPrivateInput(sessionId)
      }
    }
    if (phase === 'prepare') {
      await this.deps.hydrate()
      if (
        !this.participated.has(sessionId) &&
        !this.releasedTokens.has(token) &&
        !this.deps.hasPrivateInput(sessionId) &&
        (!this.frozen.has(sessionId) || this.frozen.get(sessionId)?.released)
      ) {
        this.frozen.set(sessionId, { token, revoked: false, released: false })
      }
    }
    const lease = this.frozen.get(sessionId)
    if (
      phase === 'retire' &&
      lease?.token === token &&
      !lease.revoked &&
      !lease.released &&
      !this.participated.has(sessionId) &&
      !this.deps.hasPrivateInput(sessionId)
    ) {
      try {
        if (!request.targets || !(await this.deps.retire?.(sessionId, request.targets))) {
          lease.revoked = true
        }
      } catch {
        lease.revoked = true
      }
    }
    const frozen =
      !!lease &&
      lease.token === token &&
      (phase === 'release' || !lease.released) &&
      !lease.revoked &&
      !this.participated.has(sessionId) &&
      !this.deps.hasPrivateInput(sessionId)
    // Keep the run token after release: a late edit must reopen its retired conversation.
    if (phase === 'release') {
      this.releasedTokens.add(token)
      if (lease?.token === token) {
        lease.released = true
      }
    }
    return { protocolVersion: 2, requestId: request.requestId, sessionId, token, frozen }
  }
}
