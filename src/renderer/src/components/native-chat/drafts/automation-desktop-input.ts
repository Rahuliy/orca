import { AutomationDesktopInputLease } from '../../../../../shared/automations/automation-desktop-input-lease'
import { structuredAgentSessionDraftScopeKey } from './native-chat-draft-scope'
import { records } from './native-chat-composer-draft-memory'
import {
  hydrateNativeChatComposerDraftCustody,
  onNativeChatComposerDraftCustodyReady
} from './native-chat-composer-draft-load'

export const automationDesktopInput = new AutomationDesktopInputLease({
  hydrate: () => hydrateNativeChatComposerDraftCustody(),
  hasPrivateInput: (sessionId) => {
    const scope = structuredAgentSessionDraftScopeKey(sessionId)
    const draft = records.get(scope)
    return (
      !!draft?.text || !!draft?.images.length || !!draft?.unsavedText || !!draft?.targetSelection
    )
  },
  cancel: async (sessionId, token) => window.api.ui.cancelAutomationInputLease(sessionId, token),
  retire: async (...args) =>
    (await import('./automation-desktop-retirement')).retireAutomationDesktopTabs(...args)
})

export function installAutomationDesktopInput(): () => void {
  if (
    typeof window.api?.ui?.onAutomationInputLease !== 'function' ||
    typeof window.api?.ui?.replyAutomationInputLease !== 'function' ||
    typeof window.api?.ui?.cancelAutomationInputLease !== 'function'
  ) {
    return () => {}
  }
  const ready = onNativeChatComposerDraftCustodyReady(() => {
    void window.api.ui.reconcileAutomationInput?.().catch(() => {})
  })
  const unsubscribe = window.api.ui.onAutomationInputLease((request) => {
    void automationDesktopInput.request(request).then(
      (reply) => window.api.ui.replyAutomationInputLease(reply),
      () =>
        window.api.ui.replyAutomationInputLease({
          protocolVersion: 2,
          requestId: request.requestId,
          token: request.token,
          sessionId: request.sessionId,
          frozen: false
        })
    )
  })
  return () => {
    ready()
    unsubscribe()
  }
}
