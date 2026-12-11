import { defineMethod } from '../../core'
import { AutomationCloseoutConfigure } from '../../../../../shared/rpc-contract/automations/automation-params'
import { AutomationReceiptRegistrationParam } from '../../../../../shared/rpc-contract/automations/automation-completion-receipt-params'

export const AUTOMATION_CLOSEOUT_METHODS = [
  defineMethod({
    name: 'automation.closeout.configure',
    permission: 'workspace',
    share: 'not-shared',
    params: AutomationCloseoutConfigure,
    handler: async (params, context) => {
      if (
        context.pairedDeviceId ||
        (context.caller?.kind !== 'local-cli' && context.caller?.kind !== 'desktop')
      ) {
        throw new Error(
          'Configure receipt closure on the local execution host with an updated owner client.'
        )
      }
      return {
        automation: await context.runtime.configureAutomationReceiptCloseout(
          params.id,
          params.enabled,
          params.expectedOwner,
          params.returnTo
        )
      }
    }
  }),
  defineMethod({
    name: 'automation.closeout.receipt',
    permission: 'workspace',
    share: 'not-shared',
    params: AutomationReceiptRegistrationParam,
    handler: (params, context) => {
      const caller = context.orchestrationCaller
      if (
        !caller ||
        !('sessionId' in caller) ||
        !context.runtime.automationCloseout ||
        context.pairedDeviceId ||
        context.caller?.kind !== 'local-cli'
      ) {
        throw new Error('A receipt requires the actual local automation session caller.')
      }
      if ('context' in params) {
        return context.runtime.automationCloseout.receiptContext(
          caller.sessionId,
          params.spawnToken
        )
      }
      return context.runtime.automationCloseout.register(
        caller.sessionId,
        params.receipt,
        params.spawnToken,
        params.resultFile
      )
    }
  })
]
