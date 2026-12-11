import { expect, it, vi } from 'vitest'
import { RuntimeClient } from '../../../cli/runtime/client'
import { dispatch } from '../../../cli/dispatch/dispatch'
import { parseArgs, validateCommandAndFlags } from '../../../cli/arguments/args'
import { AUTOMATION_COMMAND_SPECS } from '../../../cli/specs/automations'
import { AUTOMATION_RUNTIME_CAPABILITIES } from '../../../shared/automations/automation-runtime-capabilities'
import { ORCA_AGENT_SESSION_SPAWN_TOKEN_ENV } from '../../../shared/agent-session/lifecycle/launch/agent-session-caller-env'
import { resultFileFixture } from './automation-result-file.test-fixture'
import { C } from './automation-native-closeout.test-fixture'
import {
  B,
  root
} from '../../runtime/agent-session/lifecycle/structured-agent-session-tab-authority.test-support'

it('closes through parsed CLI context and original-file registration backed by the native dispatcher and journal', async () => {
  const rig = await resultFileFixture()
  const client = new RuntimeClient(root, undefined, null, null, 'isolated-cli')
  vi.spyOn(client, 'call').mockImplementation(async (method, params) => ({
    id: 'isolated-call',
    ok: true,
    result:
      method === 'status.get'
        ? { capabilities: AUTOMATION_RUNTIME_CAPABILITIES }
        : await rig.callReceipt(params),
    _meta: { runtimeId: 'isolated-runtime' }
  }))
  vi.spyOn(console, 'log').mockImplementation(() => {})
  vi.stubEnv(ORCA_AGENT_SESSION_SPAWN_TOKEN_ENV, rig.proof())
  try {
    for (const args of [
      ['automations', 'receipt', '--context'],
      ['automations', 'receipt', '--file', rig.path]
    ]) {
      const parsed = parseArgs(args, [['automations', 'receipt']])
      validateCommandAndFlags(AUTOMATION_COMMAND_SPECS, parsed)
      await dispatch(parsed.commandPath, { flags: parsed.flags, client, cwd: root, json: true })
    }
    await rig.finish()
    await rig.finalize()
    expect(rig.current().closeout?.state).toBe('closed')
    expect(rig.current().closeout?.receipt?.binding).toEqual(rig.current().closeout?.binding)
    expect(rig.host.getSessionTabId(C)).toBeNull()
    expect(rig.host.getSessionTabId(B)).not.toBeNull()
    expect(rig.stop).toHaveBeenCalledTimes(1)
  } finally {
    vi.unstubAllEnvs()
  }
})
