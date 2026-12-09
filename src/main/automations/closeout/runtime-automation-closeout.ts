import type { AutomationReturnSelection } from '../../../shared/automations/automation-return-target'
import { configureAutomationCloseoutPolicy } from './automation-closeout-policy'
import {
  resolveAutomationReceiptBinding,
  resolveAutomationReceiptCaller
} from './automation-receipt-binding'
import { recoverAutomationCloseouts } from './automation-closeout-recovery'
import { reconcileAutomationDesktopInput } from './automation-input-reconciliation'
import { captureFreshAutomationCloseout } from './automation-closeout-launch'
import type { Store } from '../../persistence/loading-store/store'
import type { OrcaRuntimeService } from '../../runtime/orca-runtime'
import type { AutomationService } from '../automation-service'
import type { Automation } from '../../../shared/automations/automation-definition'
import type { AutomationRun } from '../../../shared/automations/history/automation-run'
import type { AutomationRunCloseout } from '../../../shared/automations/history/automation-run-closeout'
import type { StructuredSessionOpening } from '../../native-chat/agent-session-wire/acquisition/structured-agent-session-create-options'
import { getStructuredAgentSessionHost } from '../../native-chat/agent-session-wire/host/structured-agent-session-registry'
import { getRuntimeDesktopSurface } from '../../runtime/construction/runtime-desktop-surface'
import { registerAutomationCompletionReceipt } from './automation-run-closeout'
import { createAutomationRunWriter } from '../run-history/run-writer'
import {
  readAutomationCloseoutJournal,
  writeAutomationCloseoutJournal
} from './automation-closeout-journal'
import { readAutomationReceiptArtifact } from './automation-receipt-artifacts'
import { finalizeRuntimeAutomationCloseout } from './runtime-automation-finalizer'
import type { AutomationInputLease } from './automation-input-lease'

export class RuntimeAutomationCloseout {
  private externalEpoch = 0
  private hasOwnedRuns: boolean
  private readonly pending = new Set<string>()
  private readonly dirty = new Set<string>()
  readonly disabling = new Set<string>()
  private readonly reconcilingDocuments = new Set<string>()
  private readonly reconciledDocuments = new Set<string>()
  readonly leases = new Map<string, AutomationInputLease>()
  readonly revoked = new Set<string>()
  readonly writer: ReturnType<typeof createAutomationRunWriter>

  constructor(
    readonly store: Store,
    readonly runtime: OrcaRuntimeService,
    readonly service: AutomationService
  ) {
    this.hasOwnedRuns = store.listAutomationRuns().some((run) => run.closeout !== undefined)
    this.writer = createAutomationRunWriter(store, (payload) =>
      runtime.notifyAutomationsChanged(payload)
    )
  }

  async configure(
    id: string,
    enabled: boolean,
    beforeWrite: () => void,
    returnTo?: AutomationReturnSelection
  ): Promise<Automation> {
    return configureAutomationCloseoutPolicy(this, id, enabled, beforeWrite, returnTo)
  }

  async ownFresh(
    automation: Automation,
    requested: AutomationRun,
    opening: StructuredSessionOpening
  ): Promise<void> {
    const closeout = captureFreshAutomationCloseout(
      this,
      automation,
      requested,
      opening,
      this.externalEpoch
    )
    if (closeout) {
      if (closeout.binding.destination.kind === 'receipt-file') {
        const directory =
          opening.record.launchDirectory ??
          (await this.host().deps.resolveWorkspacePath?.(opening.record.location.workspaceId))
        if (!directory || !opening.pinLaunchDirectory) {
          throw new Error('The fresh automation launch directory is unavailable.')
        }
        opening.pinLaunchDirectory(directory)
      }
      this.hasOwnedRuns = true
      await this.writer.updateRun({
        runId: requested.id,
        status: this.read(requested.id)!.status,
        closeout
      })
    }
  }

  read(runId: string): AutomationRun | null {
    return this.store.listAutomationRuns().find((run) => run.id === runId) ?? null
  }

  host() {
    const host = getStructuredAgentSessionHost()
    if (!host) {
      throw new Error('Structured automation host is unavailable.')
    }
    return host
  }

  async write(runId: string, closeout: AutomationRunCloseout): Promise<void> {
    const run = this.read(runId)
    if (!run) {
      throw new Error('Automation run disappeared.')
    }
    await writeAutomationCloseoutJournal(
      this.host(),
      { ...run, chatSessionId: closeout.binding.sessionId, closeout },
      closeout
    )
    const latest = this.read(runId)
    if (!latest) {
      throw new Error('Automation run disappeared during closeout commit.')
    }
    await this.writer.updateRun({ runId, status: latest.status, error: latest.error, closeout })
  }

  receiptContext(sessionId: string, spawnToken: string) {
    return { binding: resolveAutomationReceiptCaller(this, sessionId, spawnToken) }
  }

  async register(sessionId: string, payload: unknown, spawnToken: string, resultFileUri?: string) {
    const { runId } = resolveAutomationReceiptCaller(this, sessionId, spawnToken)
    const currentBinding = () => resolveAutomationReceiptBinding(this, runId, sessionId, spawnToken)
    const receipt = await registerAutomationCompletionReceipt(
      {
        inAutomationLane: (id, operation) => this.service.runInAutomationLane(id, operation),
        readRun: (_id, run) => this.read(run),
        currentBinding,
        writeCloseout: (run, closeout) => this.write(run.id, closeout),
        readCommittedCloseout: async (_id, run) =>
          readAutomationCloseoutJournal(this.host(), this.read(run)!),
        readArtifact: (uri) =>
          readAutomationReceiptArtifact(
            uri,
            this.host().deps.store.requireWritableRecord(sessionId).launchDirectory ?? ''
          )
      },
      payload,
      resultFileUri
    )
    const run = this.read(runId)
    if (run) {
      this.schedule(run)
    }
    const { body, sha256, binding, resultFile } = receipt
    return { receiptId: body.receiptId, sha256, binding, ...(resultFile ? { resultFile } : {}) }
  }

  schedule(run: AutomationRun): void {
    if (!run.closeout) {
      return
    }
    if (this.pending.has(run.id)) {
      this.dirty.add(run.id)
      return
    }
    this.pending.add(run.id)
    queueMicrotask(() => {
      void this.service
        .runInAutomationLane(run.automationId, () =>
          finalizeRuntimeAutomationCloseout(this, run.id)
        )
        .catch((error: unknown) => console.warn('[automations] closeout remains pending', error))
        .finally(() => {
          this.pending.delete(run.id)
          if (this.dirty.delete(run.id)) {
            const current = this.read(run.id)
            if (current) {
              this.schedule(current)
            }
          }
        })
    })
  }

  noteExternalParticipation(): void {
    this.externalEpoch++
  }

  inputCurrent(closeout: AutomationRunCloseout): boolean {
    const desktop = getRuntimeDesktopSurface()
    const census = closeout.inputCensus
    return (
      !!census &&
      !this.revoked.has(closeout.binding.sessionId) &&
      census.externalEpoch === this.externalEpoch &&
      !(this.runtime.subscriptionConnectionIds?.() ?? []).some(
        (id) => !id.startsWith('desktop-renderer:')
      ) &&
      census.epoch === desktop.automationInputEpoch?.() &&
      JSON.stringify(census.clients) === JSON.stringify(desktop.automationInputClients?.())
    )
  }

  async cancelInput(
    sessionId: string,
    token: string,
    windowId: number,
    documentId: string
  ): Promise<void> {
    if (!this.hasOwnedRuns) {
      return
    }
    const lease = this.leases.get(sessionId)
    const run = this.store
      .listAutomationRuns()
      .find((entry) => entry.closeout?.binding.sessionId === sessionId)
    if (!run?.closeout) {
      return
    }
    if (
      lease
        ? !lease.revoke(windowId, documentId, token || lease.token)
        : !run.closeout.inputCensus?.clients.some(
            (client) => client.windowId === windowId && client.documentId === documentId
          )
    ) {
      throw new Error('Automation input lease no longer belongs to this document.')
    }
    this.revoked.add(sessionId)
    await this.service.runInAutomationLane(run.automationId, async () => {
      const current = this.read(run.id)!
      await this.write(run.id, {
        ...current.closeout!,
        state: 'retained',
        reason: 'personal-takeover',
        revoked: { reason: 'desktop-input-intent', at: Date.now() }
      })
      if (current.closeout?.close) {
        await this.reveal(current)
      }
    })
  }

  noteSessionInput(
    sessionId: string,
    messageId?: string,
    reason = 'personal-or-foreign-input',
    afterFinalTurn = false
  ): void {
    if (!this.hasOwnedRuns || this.revoked.has(sessionId)) {
      return
    }
    const run = this.store
      .listAutomationRuns()
      .find((entry) => entry.closeout?.binding.sessionId === sessionId)
    if (
      !run?.closeout ||
      (afterFinalTurn && !run.closeout.finalTurn) ||
      messageId === run.closeout.binding.promptMessageId
    ) {
      return
    }
    this.revoked.add(sessionId)
    void this.service
      .runInAutomationLane(run.automationId, async () => {
        const current = this.read(run.id)!
        await this.write(run.id, {
          ...current.closeout!,
          state: 'retained',
          reason: 'personal-takeover',
          revoked: { reason, at: Date.now() }
        })
        if (current.closeout?.close) {
          await this.reveal(current)
        }
      })
      .catch((error: unknown) =>
        console.warn('[automations] input revocation remains pending', error)
      )
  }

  async reveal(run: AutomationRun): Promise<void> {
    const record = this.host().deps.store.getConversation(
      run.chatSessionId ?? run.closeout!.binding.sessionId
    )
    if (!record) {
      throw new Error('The preserved automation conversation is unavailable.')
    }
    await this.host().revealSession(record.sessionId)
    await this.runtime.publishStructuredAgentSessionTab({
      workspaceId: record.location.workspaceId,
      sessionId: record.sessionId,
      agent: record.provider,
      activate: false
    })
  }

  recover(): void {
    recoverAutomationCloseouts(this)
  }

  reconcileDesktop(windowId: number, documentId: string): void {
    const key = `${windowId}:${documentId}`
    if (this.reconciledDocuments.has(key) || this.reconcilingDocuments.has(key)) {
      return
    }
    this.reconcilingDocuments.add(key)
    void reconcileAutomationDesktopInput(this, windowId, documentId)
      .then((success) => {
        if (success) {
          this.reconciledDocuments.add(key)
        }
      })
      .catch((error: unknown) =>
        console.warn('[automations] desktop input reconciliation retained', error)
      )
      .finally(() => this.reconcilingDocuments.delete(key))
  }
}
