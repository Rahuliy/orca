import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { readFile } from 'node:fs/promises'
import type { CommandHandler } from '../dispatch/dispatch'
import type { RuntimeStatus } from '../../shared/remote-runtime/session-graph/runtime-session-contracts'
import {
  AUTOMATION_RECEIPT_CLOSE_RUNTIME_CAPABILITY,
  AUTOMATION_RESULT_FILE_CLOSE_RUNTIME_CAPABILITY
} from '../../shared/automations/automation-runtime-capabilities'
import {
  AutomationCompletionReceiptParam,
  AutomationStoredResultParam
} from '../../shared/rpc-contract/automations/automation-completion-receipt-params'
import { getOptionalStringFlag, getRequiredStringFlag } from '../arguments/flags'
import { getEnabledFlag } from './automation-handler-flags'
import { printResult } from '../output/command-result-output'
import type { AutomationShowPayload } from './automation-format'
import { ORCA_AGENT_SESSION_SPAWN_TOKEN_ENV } from '../../shared/agent-session/lifecycle/launch/agent-session-caller-env'

async function supported(
  client: Parameters<CommandHandler>[0]['client'],
  resultFile = false
): Promise<void> {
  const status = await client.call<RuntimeStatus>('status.get')
  if (
    !status.result.capabilities?.includes(AUTOMATION_RECEIPT_CLOSE_RUNTIME_CAPABILITY) ||
    (resultFile &&
      !status.result.capabilities.includes(AUTOMATION_RESULT_FILE_CLOSE_RUNTIME_CAPABILITY))
  ) {
    throw new Error('Receipt closure requires an updated local Orca execution host.')
  }
}

export const AUTOMATION_CLOSEOUT_HANDLERS: Record<string, CommandHandler> = {
  'automations close-policy': async ({ flags, client, json }) => {
    const resultFileOnly = flags.get('result-file-only') === true
    await supported(client, resultFileOnly)
    const id = getRequiredStringFlag(flags, 'id'),
      enabled = getEnabledFlag(flags)
    if (enabled === undefined) {
      throw new Error('Choose --enabled or --disabled explicitly.')
    }
    const returnSession = getOptionalStringFlag(flags, 'return-session')
    const returnRun = getOptionalStringFlag(flags, 'return-run')
    if ([returnSession, returnRun, resultFileOnly].filter(Boolean).length > 1) {
      throw new Error('Choose one return session, Run mailbox or result-file-only mode.')
    }
    const returnTo = resultFileOnly
      ? { kind: 'receipt-file' }
      : returnSession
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
    if (flags.get('context') === true && flags.has('file')) {
      throw new Error('Choose --context or --file explicitly.')
    }
    await supported(client, flags.get('context') === true)
    const spawnToken = process.env[ORCA_AGENT_SESSION_SPAWN_TOKEN_ENV]
    if (!spawnToken) {
      throw new Error('Receipt registration requires this native provider’s launch credential.')
    }
    if (flags.get('context') === true) {
      const result = await client.call('automation.closeout.receipt', { context: true, spawnToken })
      printResult(result, json, (value) => JSON.stringify(value))
      return
    }
    const file = resolve(getRequiredStringFlag(flags, 'file'))
    const value: unknown = JSON.parse(await readFile(file, 'utf8'))
    const envelope = AutomationStoredResultParam.safeParse(value)
    if (envelope.success) {
      await supported(client, true)
    }
    const receipt = envelope.success
      ? envelope.data.receipt
      : AutomationCompletionReceiptParam.parse(value)
    const result = await client.call('automation.closeout.receipt', {
      receipt,
      spawnToken,
      ...(envelope.success ? { resultFile: pathToFileURL(file).href } : {})
    })
    printResult(result, json, (value) => JSON.stringify(value))
  }
}
