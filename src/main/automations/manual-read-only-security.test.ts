import { execFileSync, spawnSync } from 'node:child_process'
import { mkdtemp, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { AutomationService } from './automation-service'
import { closeTestStores, testState } from '../persistence/persistence-test-harness'
import { storeWith, bot } from './automation-launch.test-fixture'
import { manualCreationContext } from '../../shared/automations/manual-run-effects'
import { AutomationReadOnlyRun } from '../../shared/rpc-contract/automations/automation-params'
import { manualHookProgram } from '../codex/structured/session-lifecycle/codex-manual-run-boundary'
import type { ManualNativeToolPolicy } from '../codex/structured/session-lifecycle/codex-manual-native-policy'

const PAGE = '11111111111111111111111111111111'
const policy: ManualNativeToolPolicy = {
  pageId: PAGE,
  connectorId: 'synthetic-connector',
  identity: 'mcp__codex_apps__notion__notion_get_self',
  fetch: 'mcp__codex_apps__notion__fetch',
  accountDigest: 'synthetic-account',
  catalogDigest: 'synthetic-catalog'
}
const directories = new Set<string>()

beforeEach(async () => {
  testState.dir = await mkdtemp(join(tmpdir(), 'orca-manual-security-'))
  directories.add(testState.dir)
})

afterEach(async () => {
  vi.restoreAllMocks()
  await closeTestStores()
  await Promise.all([...directories].map((path) => rm(path, { recursive: true, force: true })))
  directories.clear()
})

function hook(name: string, args: unknown) {
  return JSON.parse(
    execFileSync(process.execPath, ['-e', manualHookProgram(policy)], {
      input: JSON.stringify({ hook_event_name: 'PreToolUse', tool_name: name, tool_input: args }),
      encoding: 'utf8'
    })
  )
}

it('admits only the two bound reads in the executable hook and refuses malformed input', () => {
  expect(hook(policy.identity, {})).toEqual({})
  expect(hook(policy.fetch, { id: PAGE })).toEqual({})
  for (const [name, args] of [
    ['mcp__codex_apps__notion__update_page', { id: PAGE }],
    ['mcp__codex_apps__gmail__send_email', {}],
    ['shell', { command: 'true' }],
    ['spawn_agent', {}],
    [policy.identity, { extra: true }],
    [policy.fetch, { id: '22222222222222222222222222222222' }],
    [policy.fetch, { id: PAGE, extra: true }],
    ['unknown', {}]
  ] as const) {
    expect(hook(name, args)).toEqual({
      hookSpecificOutput: {
        hookEventName: 'PreToolUse',
        permissionDecision: 'deny',
        permissionDecisionReason: 'Restricted manual invocation.'
      }
    })
  }
  const malformed = spawnSync(process.execPath, ['-e', manualHookProgram(policy)], {
    input: '{',
    encoding: 'utf8'
  })
  expect(malformed.status).toBe(2)
})

it('does not accept caller-supplied authority fields or an unrestricted effect value', () => {
  expect(
    AutomationReadOnlyRun.safeParse({ id: 'synthetic-job', effects: 'read-only' }).success
  ).toBe(true)
  expect(
    AutomationReadOnlyRun.safeParse({ id: 'synthetic-job', effects: 'read-only', verified: true })
      .success
  ).toBe(false)
  expect(AutomationReadOnlyRun.safeParse({ id: 'synthetic-job', effects: 'write' }).success).toBe(
    false
  )
})

it('requires current host custody for creation and never turns a restricted identity into a resume', async () => {
  const { store, automation } = await storeWith({
    agentId: 'codex',
    prompt: `Workboard ${PAGE}`,
    bot: { botId: bot.id, runsIn: 'new', resultsTo: 'chat' }
  })
  vi.spyOn(store, 'getBots').mockReturnValue([{ ...bot, agent: 'codex' }])
  const before = structuredClone(store.listAutomations())
  const history = structuredClone(store.listAutomationRuns(automation.id))
  let id = ''
  let output = ''
  const service = new AutomationService(store, {
    botDispatcher: async ({ run, gate }) => {
      id = `manual-read-only-${automation.id}_${PAGE}_${run.id}`
      const scope = service.manualReadOnly.source(id)
      if (!scope) {
        throw new Error('Missing host custody')
      }
      output = scope.outputDirectory
      directories.add(output)
      gate.check()
      const launched = {
        sessionKind: 'chat' as const,
        chatSessionId: id,
        workspaceId: scope.workspaceId,
        terminalSessionId: null
      }
      gate.accept(launched)
      return launched
    }
  })
  try {
    const run = await service.runNow(automation.id, 'read-only', { callerKey: 'synthetic-local' })
    expect(run.effects).toBe('read-only')
    expect(store.listAutomations()).toEqual(before)
    expect(store.listAutomationRuns(automation.id)).toEqual(history)
    const input = { envelope: { sessionId: id }, agent: 'codex' }
    expect(manualCreationContext(input, (key) => service.manualReadOnly.source(key))).toMatchObject(
      {
        purpose: 'read',
        manual: { pageId: PAGE, outputDirectory: output, callerKey: 'synthetic-local' }
      }
    )
    expect(() =>
      manualCreationContext({ ...input, resumeFrom: {} }, (key) =>
        service.manualReadOnly.source(key)
      )
    ).toThrow('fresh native Codex')
    expect(() => manualCreationContext(input, () => null)).toThrow('host-owned')
    store.updateAutomation(automation.id, { prompt: `Workboard ${PAGE}\nChanged definition` })
    expect(service.manualReadOnly.source(id)).toBeNull()
    expect(store.listAutomationRuns(automation.id)).toEqual(history)
  } finally {
    service.stop()
  }
})

it('refuses a cancelled caller before creating a persistent run', async () => {
  const { store, automation } = await storeWith({
    agentId: 'codex',
    prompt: `Workboard ${PAGE}`,
    bot: { botId: bot.id, runsIn: 'new', resultsTo: 'chat' }
  })
  vi.spyOn(store, 'getBots').mockReturnValue([{ ...bot, agent: 'codex' }])
  const service = new AutomationService(store, {
    botDispatcher: async () => {
      throw new Error('Cancelled invocation reached dispatch')
    }
  })
  const controller = new AbortController()
  controller.abort()
  try {
    await expect(
      service.runNow(automation.id, 'read-only', {
        callerKey: 'synthetic-local',
        signal: controller.signal
      })
    ).rejects.toThrow('current authenticated caller')
    expect(store.listAutomationRuns(automation.id)).toEqual([])
  } finally {
    service.stop()
  }
})
