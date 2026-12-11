import type { AutomationShowPayload } from './automation-format'
import type { CommandHandler } from '../dispatch/dispatch'
import type { AutomationRun } from '../../shared/automations/history/automation-run'
import { getRequiredStringFlag, getOptionalStringFlag } from '../arguments/flags'
import { printResult } from '../output/command-result-output'
import { formatAutomationRun } from './automation-format'

export const runAutomation: CommandHandler = async ({ flags, client, json }) => {
  const id = getRequiredStringFlag(flags, 'id')
  const effects = getOptionalStringFlag(flags, 'effects')
  const providerExecutable = getOptionalStringFlag(flags, 'provider-executable')
  if (providerExecutable && !effects) {
    throw new Error('--provider-executable requires --effects read-only.')
  }
  if (effects !== undefined && effects !== 'read-only') {
    throw new Error('--effects must be read-only.')
  }
  const { owner: expectedOwner } = await resolveAutomationMutationState(client, id)
  // A separate method makes older hosts refuse rather than silently discard the restriction.
  const result = await client.call<{ run: AutomationRun }>(
    effects ? 'automation.runReadOnly' : 'automation.runNow',
    {
      id,
      ...(effects ? { effects, ...(providerExecutable ? { providerExecutable } : {}) } : {}),
      ...(expectedOwner ? { expectedOwner } : {})
    }
  )
  const environment = getOptionalStringFlag(flags, 'environment') ?? process.env.ORCA_ENVIRONMENT
  const preserveConnectionSettings = Boolean(
    (client.isRemote && !environment) || process.env.ORCA_USER_DATA_PATH
  )
  printResult(
    { ...result, result: { ...result.result, runId: result.result.run.id } },
    json,
    (value) => formatAutomationRun(value, { environment, preserveConnectionSettings })
  )
}
// Read the authoritative owner for fencing; older hosts omit it and impose no precondition.
export async function resolveAutomationMutationState(
  client: Parameters<CommandHandler>[0]['client'],
  id: string
): Promise<AutomationShowPayload> {
  const result = await client.call<AutomationShowPayload>('automation.show', { id })
  return result.result
}
