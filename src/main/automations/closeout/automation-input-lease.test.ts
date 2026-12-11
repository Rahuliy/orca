import { expect, it } from 'vitest'
import { AutomationDesktopInputLease } from '../../../shared/automations/automation-desktop-input-lease'
import type { AutomationInputLeaseRequest } from '../../../shared/automations/automation-input-lease'

const request = (
  phase: AutomationInputLeaseRequest['phase'],
  token = 'token-1'
): AutomationInputLeaseRequest => ({
  requestId: `${phase}-${token}`,
  phase,
  token,
  sessionId: 'native-run',
  worktreeId: 'workspace',
  contextGeneration: 0,
  targets: []
})

it('does not freeze a late prepare after its release or accept replayed confirmation', async () => {
  const hydration = Promise.withResolvers<void>()
  const client = new AutomationDesktopInputLease({
    hydrate: () => hydration.promise,
    hasPrivateInput: () => false,
    cancel: async () => {}
  })
  const prepare = client.request(request('prepare'))
  expect((await client.request(request('release'))).frozen).toBe(false)
  hydration.resolve()
  expect((await prepare).frozen).toBe(false)
  expect((await client.request(request('confirm'))).frozen).toBe(false)
  expect((await client.request(request('prepare', 'new-token'))).frozen).toBe(true)
  expect((await client.request(request('confirm', 'replayed-token'))).frozen).toBe(false)
})

it('defers target activation until native cancellation and then admits the normal action once', async () => {
  const cancelled = Promise.withResolvers<void>()
  let text = '',
    activated = 0
  const client = new AutomationDesktopInputLease({
    hydrate: async () => {},
    hasPrivateInput: () => !!text,
    cancel: () => cancelled.promise
  })
  expect((await client.request(request('prepare'))).frozen).toBe(true)
  text = 'Never discard'
  expect(
    client.intent('native-run', () => {
      expect(client.intent('native-run')).toBe(false)
      activated++
    })
  ).toBe(true)
  expect(activated).toBe(0)
  expect((await client.request(request('confirm'))).frozen).toBe(false)
  cancelled.resolve()
  await cancelled.promise
  await Promise.resolve()
  await Promise.resolve()
  expect(activated).toBe(1)
  expect(text).toBe('Never discard')
  expect((await client.request(request('prepare', 'new-token'))).frozen).toBe(false)
})
