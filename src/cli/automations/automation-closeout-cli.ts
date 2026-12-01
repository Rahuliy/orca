import { readFile } from 'node:fs/promises'
import type { CommandHandler } from '../dispatch/dispatch'
import type { RuntimeStatus } from '../../shared/remote-runtime/session-graph/runtime-session-contracts'
import { AUTOMATION_RECEIPT_CLOSE_RUNTIME_CAPABILITY } from '../../shared/automations/automation-runtime-capabilities'
import { AutomationCompletionReceiptParam } from '../../shared/rpc-contract/automations/automation-completion-receipt-params'
import { getRequiredStringFlag } from '../arguments/flags'
import { getEnabledFlag } from './automation-handler-flags'
import { printResult } from '../output/command-result-output'
import type { AutomationShowPayload } from './automation-format'
import { ORCA_AGENT_SESSION_SPAWN_TOKEN_ENV } from '../../shared/agent-session/lifecycle/launch/agent-session-caller-env'

async function supported(client: Parameters<CommandHandler>[0]['client']): Promise<void> {
  const status = await client.call<RuntimeStatus>('status.get')
  if (!status.result.capabilities?.includes(AUTOMATION_RECEIPT_CLOSE_RUNTIME_CAPABILITY)) {
    throw new Error('Receipt closure requires an updated local Orca execution host.')
  }
}

export const AUTOMATION_CLOSEOUT_HANDLERS: Record<string, CommandHandler> = {
  'automations close-policy': async ({ flags, client, json }) => {
    await supported(client)
    const id = getRequiredStringFlag(flags, 'id'),
      enabled = getEnabledFlag(flags)
    if (enabled === undefined) {
      throw new Error('Choose --enabled or --disabled explicitly.')
    }
    const returnSession =
      typeof flags['return-session'] === 'string' ? flags['return-session'] : undefined
    const returnRun = typeof flags['return-run'] === 'string' ? flags['return-run'] : undefined
    if (returnSession && returnRun) {
      throw new Error('Choose one existing return session or Run mailbox.')
    }
    const returnTo = returnSession
      ? { kind: 'structured', sessionId: returnSession }
      : returnRun
        ? { kind: 'run-mailbox', runId: returnRun }
        : undefined
    const shown = await client.call<AutomationShowPayload>('automation.show', { id })
    const result = await client.call('automation.closeout.configure', {
      id,
      enabled,
      expectedOwner: shown.result.owner,
      ...(returnTo ? { returnTo } : {})
    })
    printResult(result, json, (value) => JSON.stringify(value))
  },
  'automations receipt': async ({ flags, client, json }) => {
    await supported(client)
    const receipt = AutomationCompletionReceiptParam.parse(
      JSON.parse(await readFile(getRequiredStringFlag(flags, 'file'), 'utf8'))
    )
    const spawnToken = process.env[ORCA_AGENT_SESSION_SPAWN_TOKEN_ENV]
    if (!spawnToken) {
      throw new Error('Receipt registration requires this native provider’s launch credential.')
    }
    const result = await client.call('automation.closeout.receipt', { receipt, spawnToken })
    printResult(result, json, (value) => JSON.stringify(value))
  }
}
