import { expect, it, vi } from 'vitest'
import { nativeCloseoutFixture, C } from './automation-native-closeout.test-fixture'
import { B } from '../../runtime/agent-session/lifecycle/structured-agent-session-tab-authority.test-support'
import { runtimeBotRunResults } from '../../bots/bot-run-results'
import { agentJournalItemKey } from '../../../shared/agent-session/journal/agent-session-journal-item-key'
import { receiptFixture } from './automation-closeout.test-fixture'

it.each([
  'provider-failure',
  'no-receipt',
  'failed-receipt',
  'policy-off',
  'old-client',
  'takeover'
] as const)(
  'preserves the real bot delivery Home note for %s without another message identity',
  async (reason) => {
    const rig = await nativeCloseoutFixture()
    vi.spyOn(rig.runtime, 'dispatchOwnerNotice').mockImplementation(() => {})
    if (reason === 'failed-receipt') {
      await rig.register({ ...receiptFixture(), outcome: 'failed' })
    }
    if (reason === 'policy-off') {
      await rig.owner.configure(rig.current().automationId, false, () => {})
    }
    if (reason === 'old-client') {
      rig.disconnect()
    }
    if (reason === 'takeover') {
      await rig.owner.cancelInput(C, '', 1, 'document-1')
    }
    const automation = rig.profile
      .listAutomations()
      .find((entry) => entry.id === rig.current().automationId)!
    const result = {
      automation,
      bot: rig.bot,
      run: rig.current(),
      target: { runsIn: 'new' as const, resultsTo: 'chat' as const },
      sessionId: C,
      ended: {
        outcome: reason === 'provider-failure' ? ('failure' as const) : ('success' as const),
        message: 'A nonquiet result that must reach Home'
      }
    }
    const deliver = runtimeBotRunResults(rig.runtime).deliver
    const completion = await deliver(result)
    expect(completion.status).toBe(reason === 'provider-failure' ? 'dispatch_failed' : 'completed')
    const journal = (await rig.host.conversation(B)).journal
    const key = agentJournalItemKey({
      provider: 'orca',
      clientMessageId: `automation-result:${rig.runId}`
    })
    const saved = await journal.reads.item(key)
    expect(saved?.body).toHaveProperty(
      'automationResult.outcome',
      reason === 'provider-failure' ? 'couldNotFinish' : 'finished'
    )
    expect(saved?.body).toHaveProperty('automationResult.result', result.ended.message)
    await deliver(result)
    expect((await journal.reads.item(key))?.itemId).toBe(saved?.itemId)
    expect(rig.stop).toHaveBeenCalledTimes(0)
  }
)

it('enriches the stable ordinary Home note and preserves receipt detail if delivery is retried', async () => {
  const rig = await nativeCloseoutFixture()
  const automation = rig.profile
    .listAutomations()
    .find((entry) => entry.id === rig.current().automationId)!
  const result = {
    automation,
    bot: rig.bot,
    run: rig.current(),
    target: { runsIn: 'new' as const, resultsTo: 'chat' as const },
    sessionId: C,
    ended: { outcome: 'success' as const, message: 'Completed work' }
  }
  const deliver = runtimeBotRunResults(rig.runtime).deliver
  await deliver(result)
  await rig.receipt()
  await rig.finish()
  await rig.finalize()
  await deliver(result)
  const saved = await (
    await rig.host.conversation(B)
  ).journal.reads.item(
    agentJournalItemKey({ provider: 'orca', clientMessageId: `automation-result:${rig.runId}` })
  )
  expect(saved?.body).toHaveProperty('automationReceiptSha256')
  expect(saved?.body).toHaveProperty('automationResult.result', 'Completed work')
  expect(rig.stop).toHaveBeenCalledTimes(1)
})
