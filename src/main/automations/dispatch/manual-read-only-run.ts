import { mkdtemp } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import type { Store } from '../../persistence/loading-store/store'
import type { AutomationRunWriter } from '../run-history/run-writer'
import {
  captureLegacyRunTarget,
  type AutomationRunTargetResult
} from '../ownership/run-target-resolution'
import { latestAutomationEvent } from '../automation-trigger-runs'
import { isDeepStrictEqual } from 'node:util'
import { automationActsFor } from '../../../shared/bots/bot-home-of'
import type { BotAutomationSessions } from '../bot-automation-launch'
import type { AutomationLaunch, AutomationBotLauncher } from '../launch/automation-launch'
import { randomUUID } from 'node:crypto'
import type { Automation } from '../../../shared/automations/automation-definition'
import type { AutomationRun } from '../../../shared/automations/history/automation-run'
import { createAutomationLaunchGate } from '../launch/automation-launch-gate'
import {
  type ManualRunRequest,
  type ManualRunAdmission,
  type ManualReadOnlyScope,
  manualReadOnlySessionId,
  manualNotionPage,
  manualReadOnlyScope
} from '../../../shared/automations/manual-run-effects'
import { computeAgentSessionPayloadFingerprint } from '../../../shared/agent-session/lifecycle/operations/agent-session-mutation-envelope'

export class ManualReadOnlyRuns {
  private readonly scopes = new Map<
    string,
    { scope: ManualReadOnlyScope; current: () => boolean }
  >()

  source(sessionId: string): ManualReadOnlyScope | null {
    const entry = this.scopes.get(sessionId)
    return entry?.current() ? structuredClone(entry.scope) : null
  }

  forget(sessionId: string): void {
    this.scopes.delete(sessionId)
  }

  async admit(
    sessionId: string,
    automation: Automation,
    workspaceId: string,
    caller: ManualRunAdmission,
    current: () => boolean
  ): Promise<void> {
    if (!caller.callerKey || caller.signal?.aborted || !current()) {
      throw new Error('The restricted invocation has no current authenticated caller.')
    }
    const identity = manualReadOnlyScope(sessionId)
    if (!identity) {
      throw new Error('Invalid restricted invocation identity.')
    }
    const outputDirectory = await mkdtemp(join(tmpdir(), 'orca-manual-read-only-'))
    if (caller.signal?.aborted || !current()) {
      throw new Error('The restricted invocation was withdrawn before launch.')
    }
    this.scopes.set(sessionId, {
      scope: {
        workflowId: automation.id,
        workspaceId,
        pageId: identity.pageId,
        callerKey: caller.callerKey,
        outputDirectory,
        ...(caller.providerExecutable ? { providerExecutable: caller.providerExecutable } : {}),
        definition: computeAgentSessionPayloadFingerprint({
          method: 'manualReadOnlyRun',
          sessionId,
          fields: { automation, callerKey: caller.callerKey, outputDirectory }
        })
      },
      current
    })
  }
}

export async function manualReadOnlyRun(input: {
  automation: Automation
  target: AutomationRunTargetResult
  dispatcher: AutomationBotLauncher | null
  stillCurrent: () => boolean
  admission: ManualRunAdmission
  reviews: ManualReadOnlyRuns
}): Promise<AutomationRun> {
  const { automation, target, dispatcher } = input
  if (!target.ok) {
    throw new Error(target.error)
  }
  if (!('bot' in target) || target.bot.agent !== 'codex' || !dispatcher) {
    throw new Error('Read-only manual runs require a native Codex bot conversation.')
  }
  const pageId = manualNotionPage(automation.prompt)
  if (!pageId) {
    throw new Error('Read-only manual runs require one fixed native Notion source.')
  }
  const now = Date.now()
  const run: AutomationRun = {
    id: randomUUID(),
    automationId: automation.id,
    title: `${automation.name} read-only review`,
    scheduledFor: now,
    status: 'pending',
    trigger: 'manual',
    workspaceId: target.workspaceId,
    sessionKind: 'chat',
    chatSessionId: null,
    terminalSessionId: null,
    terminalPaneKey: null,
    terminalPtyId: null,
    outputSnapshot: null,
    precheckResult: null,
    usage: null,
    error: null,
    startedAt: null,
    dispatchedAt: null,
    createdAt: now
  }
  const sessionId = manualReadOnlySessionId(run.id, automation.id, pageId)
  await input.reviews.admit(
    sessionId,
    automation,
    target.workspaceId,
    input.admission,
    input.stillCurrent
  )
  const gate = createAutomationLaunchGate(
    () => !input.admission.signal?.aborted && input.stillCurrent()
  )
  gate.check()
  let launched: AutomationLaunch
  try {
    launched = await dispatcher({ automation, run, target, gate, effects: 'read-only' })
  } catch (error) {
    input.reviews.forget(sessionId)
    throw error
  }
  return {
    ...run,
    ...launched,
    status: 'dispatched',
    startedAt: now,
    dispatchedAt: Date.now(),
    effects: 'read-only'
  }
}

export function capturedManualReadOnlyRun(input: {
  effects: unknown
  admission?: ManualRunAdmission
  reviews: ManualReadOnlyRuns
  automation: Automation
  resolveTarget: (automation: Automation) => AutomationRunTargetResult
  current: () => Automation | undefined
  active: () => boolean
  dispatcher: AutomationBotLauncher | null
}): Promise<AutomationRun> {
  if (input.effects !== 'read-only') {
    throw new Error('Unsupported manual run effect restriction.')
  }
  if (!input.admission) {
    throw new Error('The restricted invocation has no authenticated caller admission.')
  }
  const snapshot = structuredClone(input.automation)
  return manualReadOnlyRun({
    automation: snapshot,
    admission: input.admission,
    reviews: input.reviews,
    target: input.resolveTarget(snapshot),
    dispatcher: input.dispatcher,
    stillCurrent: () => input.active() && isDeepStrictEqual(snapshot, input.current())
  })
}

export async function dispatchManualReadOnlyRun(
  sessions: BotAutomationSessions,
  input: Parameters<AutomationBotLauncher>[0]
): Promise<AutomationLaunch> {
  const { automation, run, target, gate, effects } = input
  if (effects !== 'read-only' || target.bot.agent !== 'codex') {
    throw new Error('This provider cannot enforce a read-only manual invocation.')
  }
  gate.check()
  const pageId = manualNotionPage(automation.prompt)
  if (!pageId) {
    throw new Error('The invocation requires one fixed native Notion Workboard source.')
  }
  const sent = await sessions.startConversation(target.bot, {
    text: automation.prompt,
    title: run.title,
    sessionId: manualReadOnlySessionId(run.id, automation.id, pageId),
    actsFor: { actsFor: automationActsFor(target.bot, automation.bot) },
    beforeFirstMessage: () => gate.check(),
    beforeDelivery: () => gate.open()
  })
  const launch: AutomationLaunch = {
    sessionKind: 'chat',
    chatSessionId: sent.sessionId,
    workspaceId: target.workspaceId,
    terminalSessionId: null
  }
  gate.accept(launch)
  return launch
}

export async function runAutomationManually(input: {
  request: ManualRunRequest
  reviews: ManualReadOnlyRuns
  store: Store
  runs: AutomationRunWriter
  allowRemoteHostScheduling: boolean
  resolveTarget: (automation: Automation) => AutomationRunTargetResult
  dispatcher: AutomationBotLauncher | null
  active: () => boolean
  launch: (automation: Automation, run: AutomationRun, target: AutomationRunTargetResult) => void
}): Promise<AutomationRun> {
  const [automationId, effects, admission] = input.request
  const current = () => input.store.listAutomations().find((entry) => entry.id === automationId)
  const listed = current()
  if (!listed) {
    throw new Error('Automation not found.')
  }
  if (effects !== undefined) {
    return capturedManualReadOnlyRun({
      ...input,
      effects,
      admission,
      automation: listed,
      current
    })
  }
  const automation = captureLegacyRunTarget(input.store, listed, input.allowRemoteHostScheduling)
  const target = input.resolveTarget(automation)
  const event = latestAutomationEvent(input.store, automation)
  const run = await input.runs.createRun(automation, Date.now(), 'manual', event)
  input.launch(automation, run, target)
  return run
}
