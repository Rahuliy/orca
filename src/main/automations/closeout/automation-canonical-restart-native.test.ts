import { expect, it, vi } from 'vitest'
import { nativeCloseoutFixture, C } from './automation-native-closeout.test-fixture'
import { physicalReload } from '../../runtime/agent-session/lifecycle/structured-agent-session-tab-authority.test-support'
import { writeAutomationCloseoutJournal } from './automation-closeout-journal'
import { RuntimeAutomationCloseout } from './runtime-automation-closeout'
import { AutomationService } from '../automation-service'
import {
  removeStructuredAgentSessionOrcaNote,
  writeStructuredAgentSessionOrcaNote
} from '../../native-chat/agent-session-wire/structured-agent-session-orca-note'

it.each([
  'activation-ahead',
  'dirty-ahead',
  'missing',
  'unreadable',
  'changed',
  'consistent'
] as const)(
  'reads canonical %s evidence before a new profile/host accepts projected closure',
  async (change) => {
    const rig = await nativeCloseoutFixture()
    await rig.receipt()
    await rig.finish()
    await rig.finalize()
    expect(rig.current().closeout?.state).toBe('closed')
    if (change.endsWith('ahead')) {
      await writeAutomationCloseoutJournal(rig.host, rig.current(), {
        ...rig.current().closeout!,
        state: 'retained',
        reason: 'personal-takeover',
        revoked: { reason: change, at: 1_800_000_000_000 }
      })
    } else if (change === 'missing') {
      await removeStructuredAgentSessionOrcaNote(rig.host, C, `automation-closeout:${rig.runId}`)
    }
    if (change === 'unreadable' || change === 'changed') {
      await writeStructuredAgentSessionOrcaNote(rig.host, C, `automation-closeout:${rig.runId}`, {
        kind: 'status',
        text: 'Unreadable custody evidence',
        automationCloseout: change === 'unreadable' ? null : rig.current().closeout,
        automationCloseoutSha256: 'changed-hash'
      })
    }
    expect(rig.current().closeout?.state).toBe('closed')
    const fresh = await physicalReload(rig)
    const service = new AutomationService(fresh.profile)
    const owner = new RuntimeAutomationCloseout(fresh.profile, fresh.runtime, service)
    fresh.runtime.automationCloseout = owner
    owner.recover()
    await service.runInAutomationLane(rig.current().automationId, async () => {})
    if (change === 'consistent') {
      expect(owner.read(rig.runId)?.closeout?.state).toBe('closed')
      expect(fresh.host.getSessionTabId(C)).toBeNull()
    } else {
      await vi.waitFor(() => expect(fresh.host.getSessionTabId(C)).not.toBeNull())
      expect(owner.read(rig.runId)?.closeout?.state).not.toBe('closed')
      if (change.endsWith('ahead')) {
        expect(owner.read(rig.runId)?.closeout?.revoked?.reason).toBe(change)
      }
    }
    expect(rig.stop).toHaveBeenCalledTimes(1)
  }
)
