import { canonicalAgentSessionDigest } from '../../../shared/agent-session/lifecycle/operations/agent-session-mutation-envelope'
import type { RuntimeAutomationCloseout } from './runtime-automation-closeout'
import { readAutomationCloseoutJournal } from './automation-closeout-journal'
import { structuredSessionRetirementSettled } from '../../runtime/agent-session/lifecycle/structured-agent-session-close'
import { structuredSessionTabRetired } from '../../runtime/orchestration/terminal-authority/structured-sessions/structured-worker-custody'
import { isUnsettledQueuedMessage } from '../../native-chat/agent-session-journal/queued-messages/queued-message-table'

export function recoverAutomationCloseouts(owner: RuntimeAutomationCloseout): void {
  for (const run of owner.store.listAutomationRuns()) {
    if (!run.closeout) {
      continue
    }
    if (run.closeout.state !== 'closed') {
      owner.revoked.add(run.closeout.binding.sessionId)
    }
    void owner.service
      .runInAutomationLane(run.automationId, async () => {
        await owner.runtime.ensureStructuredAgentSessionHost()
        const committed = await readAutomationCloseoutJournal(owner.host(), run)
        if (!committed && run.closeout?.state === 'closed') {
          throw new Error('Canonical closed evidence is unavailable.')
        }
        const canonical = committed ?? run.closeout!
        if (
          canonical.state === 'closed' &&
          !canonical.revoked &&
          run.closeout?.state === 'closed' &&
          !run.closeout.revoked &&
          !owner.revoked.has(canonical.binding.sessionId) &&
          canonicalAgentSessionDigest(canonical) === canonicalAgentSessionDigest(run.closeout)
        ) {
          const binding = canonical.binding
          const record = owner.host().deps.store.requireWritableRecord(binding.sessionId)
          const queued = await (
            await owner.host().journalReads(binding.sessionId)
          ).queue({ kind: 'list', facts: { reopenFloor: null } })
          if (
            run.status === 'completed' &&
            !run.error &&
            !owner.revoked.has(binding.sessionId) &&
            queued.kind === 'list' &&
            !queued.cards.some(isUnsettledQueuedMessage) &&
            record.lease.claimStatus === 'released' &&
            !record.lease.unreconciled &&
            record.lease.deathEvidence?.ownerFence === binding.runtimeFence &&
            (record.providerContextBoundary?.afterFence ?? 0) === binding.contextGeneration &&
            structuredSessionTabRetired(owner.host(), binding.sessionId) &&
            structuredSessionRetirementSettled(owner.host(), binding.sessionId, owner.runtime)
          ) {
            return
          }
        }
        if (canonical.state === 'closed') {
          owner.revoked.add(canonical.binding.sessionId)
        }
        const revoked = canonical.revoked ?? run.closeout?.revoked
        await owner.write(run.id, {
          ...canonical,
          state: canonical.close ? 'close-pending' : 'retained',
          reason: revoked ? 'personal-takeover' : 'input-custody-unavailable',
          holdDetail:
            canonical.state === 'closed' && run.closeout?.state !== 'closed'
              ? 'canonical-closed-profile-not-closed-after-restart'
              : canonical.holdDetail,
          revoked: revoked ?? {
            reason: 'host-restarted-without-input-lease',
            at: Date.now()
          }
        })
        if (canonical.close) {
          await owner.reveal(run)
        }
      })
      .catch((error: unknown) => {
        owner.revoked.add(run.closeout!.binding.sessionId)
        console.warn('[automations] recovering closeout retained', error)
        void owner.service
          .runInAutomationLane(run.automationId, async () => {
            const current = owner.read(run.id)
            if (!current?.closeout) {
              return
            }
            await owner.writer.updateRun({
              runId: run.id,
              status: current.status,
              error: current.error,
              closeout: {
                ...current.closeout,
                state: current.closeout.close ? 'close-pending' : 'retained',
                reason: 'input-custody-unavailable',
                holdDetail: 'native-recovery-evidence-unavailable',
                revoked: { reason: 'recovery-input-unverifiable', at: Date.now() }
              }
            })
            await owner.reveal(current)
          })
          .catch((failure: unknown) =>
            console.warn('[automations] recovery projection unavailable', failure)
          )
      })
  }
}
