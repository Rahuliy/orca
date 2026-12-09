import { expect, it, vi } from 'vitest'
import { B } from '../../runtime/agent-session/lifecycle/structured-agent-session-tab-authority.test-support'
import { nativeCloseoutFixture, C } from './automation-native-closeout.test-fixture'
import { reconcileAutomationDesktopInput } from './automation-input-reconciliation'

it('persists personal participation before any freeze lease is offered', async () => {
  const rig = await nativeCloseoutFixture()
  expect(rig.client.intent(C)).toBe(false)
  await vi.waitFor(() =>
    expect(rig.current().closeout?.revoked?.reason).toBe('desktop-input-intent')
  )
  await rig.receipt()
  await rig.finish()
  await rig.finalize()
  expect(rig.current().closeout?.state).toBe('retained')
  expect(rig.stop).toHaveBeenCalledTimes(0)
})

it.each(['prepare', 'before-stop', 'after-stop', 'retire', 'release'] as const)(
  'aborts for target typing/activation at %s without discarding private text',
  async (at) => {
    const rig = await nativeCloseoutFixture()
    await rig.receipt()
    await rig.finish()
    let confirmations = 0,
      activated = false,
      requested = false
    rig.afterRequest((phase) => {
      if (phase === 'confirm') {
        confirmations++
      }
      const reached =
        phase === at ||
        (phase === 'confirm' &&
          confirmations === (at === 'before-stop' ? 1 : 2) &&
          at.endsWith('stop'))
      if (!reached || requested) {
        return
      }
      requested = true
      rig.drafts.set(C, 'Keep this unsent text')
      rig.client.intent(C, () => {
        activated = true
      })
      expect(activated).toBe(false)
    })
    await rig.finalize()
    await vi.waitFor(() => expect(activated).toBe(true))
    expect(rig.current().closeout?.revoked?.reason).toBe('desktop-input-intent')
    expect(rig.current().closeout?.state).not.toBe('closed')
    expect(rig.host.getSessionTabId(C)).not.toBeNull()
    expect(rig.host.getSessionTabId(B)).not.toBeNull()
    expect(rig.drafts.get(C)).toBe('Keep this unsent text')
    expect(rig.stop.mock.calls.length).toBe(
      at === 'after-stop' || at === 'retire' || at === 'release' ? 1 : 0
    )
  }
)

it('leaves unrelated chat editing usable while the candidate freezes and closes', async () => {
  const rig = await nativeCloseoutFixture()
  await rig.receipt()
  await rig.finish()
  rig.afterRequest(() => {
    rig.drafts.set(B, 'Unrelated Home draft')
    expect(rig.client.intent(B)).toBe(false)
  })
  await rig.finalize()
  expect(rig.current().closeout?.state).toBe('closed')
  expect(rig.drafts.get(B)).toBe('Unrelated Home draft')
})

it('restores a retired conversation on late target reopen intent', async () => {
  const rig = await nativeCloseoutFixture()
  await rig.receipt()
  await rig.finish()
  await rig.finalize()
  expect(rig.host.getSessionTabId(C)).toBeNull()
  let activated = false
  rig.client.intent(C, () => {
    activated = true
  })
  await vi.waitFor(() => expect(activated).toBe(true))
  expect(rig.host.getSessionTabId(C)).not.toBeNull()
  expect(rig.current().closeout?.reason).toBe('personal-takeover')
  await rig.finalize()
  expect(rig.stop).toHaveBeenCalledTimes(1)
})

it('reopens a retired run when a reconnecting updated desktop reports preserved private input', async () => {
  const rig = await nativeCloseoutFixture()
  await rig.receipt()
  await rig.finish()
  await rig.finalize()
  rig.drafts.set(C, 'Persisted before the desktop restarted')
  await reconcileAutomationDesktopInput(rig.owner, 1, 'document-1')
  await vi.waitFor(() =>
    expect(rig.current().closeout?.revoked?.reason).toBe(
      'private-input-reconciled-after-retirement'
    )
  )
  await vi.waitFor(() => expect(rig.host.getSessionTabId(C)).not.toBeNull())
  expect(rig.drafts.get(C)).toBe('Persisted before the desktop restarted')
  expect(rig.stop).toHaveBeenCalledTimes(1)
})

it.each(['disconnect', 'old-peer', 'held-input', 'policy-off'] as const)(
  'retains on %s during acknowledged admission',
  async (fault) => {
    const rig = await nativeCloseoutFixture()
    await rig.receipt()
    await rig.finish()
    let injected = false,
      disabling: Promise<unknown> | undefined
    rig.afterRequest((phase) => {
      if (injected || phase !== 'prepare') {
        return
      }
      injected = true
      if (fault === 'disconnect') {
        rig.disconnect()
      }
      if (fault === 'old-peer') {
        throw new Error('legacy client has no custody acknowledgement')
      }
      if (fault === 'held-input') {
        rig.owner.noteSessionInput(C)
      }
      if (fault === 'policy-off') {
        disabling = rig.owner.configure(rig.current().automationId, false, () => {})
      }
    })
    await rig.finalize()
    await disabling
    expect(rig.stop).toHaveBeenCalledTimes(0)
    expect(rig.host.getSessionTabId(C)).not.toBeNull()
    expect(rig.current().closeout?.state).not.toBe('closed')
  }
)
