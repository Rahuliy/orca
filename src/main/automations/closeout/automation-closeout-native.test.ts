import { afterEach, expect, it } from 'vitest'
import {
  B,
  physicalReload,
  savedIds
} from '../../runtime/agent-session/lifecycle/structured-agent-session-tab-authority.test-support'
import { nativeCloseoutFixture, C } from './automation-native-closeout.test-fixture'
import { finalizeRuntimeAutomationCloseout } from './runtime-automation-finalizer'
import { readAutomationCloseoutJournal } from './automation-closeout-journal'
import { agentJournalItemKey } from '../../../shared/agent-session/journal/agent-session-journal-item-key'

let resetDesktop: (() => void) | undefined
afterEach(() => {
  resetDesktop?.()
  resetDesktop = undefined
})

async function fixture(desktop = true) {
  const rig = await nativeCloseoutFixture(desktop)
  resetDesktop = rig.resetDesktop
  return {
    ...rig,
    finalize: () =>
      rig.service.runInAutomationLane(rig.current().automationId, () =>
        finalizeRuntimeAutomationCloseout(rig.owner, rig.runId)
      )
  }
}

it('retires exactly a fresh local run after receipt, final turn and Home readback with a passive updated desktop', async () => {
  const rig = await fixture()
  await rig.receipt()
  await rig.finalize()
  expect(rig.current().closeout?.reason).toBe('awaiting-final-turn')
  expect(rig.stop).toHaveBeenCalledTimes(0)
  await rig.finish()
  await rig.finalize()
  expect(rig.current().closeout?.state, JSON.stringify(rig.current().closeout)).toBe('closed')
  expect(rig.stop).toHaveBeenCalledTimes(1)
  expect(rig.host.getSessionTabId(C)).toBeNull()
  expect(rig.host.getSessionTabId(B)).not.toBeNull()
  expect(savedIds(rig)).toEqual([B])
  const home = (await rig.host.conversation(B)).journal
  const item = await home.reads.item(
    agentJournalItemKey({ provider: 'orca', clientMessageId: `automation-result:${rig.runId}` })
  )
  expect(item?.body.kind).toBe('status')
  expect(item?.body).toHaveProperty('automationReceiptSha256')
  expect(await readAutomationCloseoutJournal(rig.host, rig.current())).toMatchObject({
    state: 'closed',
    close: { phase: 'retired' }
  })
  await rig.finalize()
  expect(rig.stop).toHaveBeenCalledTimes(1)
  const fresh = await physicalReload(rig)
  expect(savedIds(fresh)).toEqual([B])
  expect(
    fresh.profile
      .listAutomations()
      .find((automation) => automation.id === rig.current().automationId)?.receiptClosePolicy
      ?.activationId
  ).toBe(rig.current().closeout?.policy.activationId)
  expect(
    fresh.profile.listAutomationRuns().find((run) => run.id === rig.runId)?.closeout?.state
  ).toBe('closed')
  expect(await fresh.host.journalReads(C)).toBeDefined()
})

it('closes a non-delivering no-output run with an empty artifact list without a desktop', async () => {
  const rig = await fixture(false)
  await rig.finish()
  await rig.receipt()
  await rig.finalize()
  expect(rig.current().closeout?.state, JSON.stringify(rig.current().closeout)).toBe('closed')
  expect(rig.current().outputSnapshot?.content).toBe('NO_REPLY')
  expect(rig.stop).toHaveBeenCalledTimes(1)
})

it('refuses self-attested run identity and another provider’s launch credential through native RPC', async () => {
  const rig = await fixture()
  await expect(rig.register({ schemaVersion: 1, runId: rig.runId }, rig.proof())).rejects.toThrow()
  await expect(
    rig.register(
      (await import('./automation-closeout.test-fixture')).receiptFixture(),
      'wrong-native-launch'
    )
  ).rejects.toThrow('no native run binding')
  expect(rig.current().closeout?.receipt).toBeUndefined()
  expect(rig.stop).toHaveBeenCalledTimes(0)
})
