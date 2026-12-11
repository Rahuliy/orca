import { automationReturnTargetCurrent } from '../automations/closeout/automation-return-target'
import { agentJournalItemKey } from '../../shared/agent-session/journal/agent-session-journal-item-key'
// An automation run's result as a note in its bot's Chat: the person sees it, the bot reads it later.

import type { OrcaRuntimeService } from '../runtime/orca-runtime'
import type { AutomationBotTarget } from '../../shared/automations/automation-definition'
import { hasAutomationSchedule } from '../../shared/automation-event-triggers'
import {
  automationResultNoteBody,
  automationResultNoteClientMessageId,
  makeAutomationResultNote,
  type AutomationResultNote
} from '../../shared/bots/bot-automation-result-note'
import { writeStructuredAgentSessionOrcaNote } from '../native-chat/agent-session-wire/structured-agent-session-orca-note'
import { requireStructuredHost, type runtimeBotChats } from './bot-chat-session'
import type { Bot } from '../../shared/bot-types'
import type { BotRunResult } from './bot-run-results'
import { botHome, type BotHomeOf } from '../../shared/bots/bot-home-of'

export type BotRunNoteDependencies = {
  /** An Orca note in that person's Home Chat: the agent reads it only with their next message. */
  noteToChat(bot: Bot, home: BotHomeOf, note: AutomationResultNote): Promise<unknown>
  /** Whose Home an automation's results use. */
  homeOf(bot: Bot, target: AutomationBotTarget | undefined): BotHomeOf
}

/** A run in its own conversation leaves a note in the Chat, unless the bot is to react to it. */
export function takesNote(
  target: Pick<AutomationBotTarget, 'runsIn' | 'resultsTo' | 'letBotReact'>
): boolean {
  return target.resultsTo === 'chat' && target.runsIn === 'new' && !target.letBotReact
}

/** Nothing for a target that takes no note. Writing can fail; the run still ended, so its history
 *  records only the miss. */
export async function leave(
  deps: BotRunNoteDependencies,
  result: BotRunResult,
  outcome: AutomationResultNote['outcome'],
  text: string
): Promise<{ error?: string }> {
  if (!takesNote(result.target)) {
    return {}
  }
  try {
    await deps.noteToChat(
      result.bot,
      deps.homeOf(result.bot, result.automation.bot),
      botRunResultNote(result, outcome, text)
    )
    return {}
  } catch (error) {
    console.warn('[bots] could not add a run result note to the Chat', error)
    return { error: "The result couldn't be added to the bot's Chat." }
  }
}

function botRunResultNote(
  { automation, bot, run, sessionId }: BotRunResult,
  outcome: AutomationResultNote['outcome'],
  result: string
): AutomationResultNote {
  return makeAutomationResultNote({
    automationId: automation.id,
    automationName: automation.name,
    botName: bot.name,
    runId: run.id,
    sessionId,
    trigger: hasAutomationSchedule(automation) ? 'schedule' : 'event',
    outcome,
    result,
    at: Date.now()
  })
}

export function runtimeNoteToChat(
  runtime: OrcaRuntimeService,
  chats: ReturnType<typeof runtimeBotChats>
): BotRunNoteDependencies['noteToChat'] {
  return async (bot, home, note) => {
    const owner = runtime.automationCloseout
    const run = owner?.read(note.runId)
    const write = async () => {
      const host = await requireStructuredHost(runtime)
      const target = run?.closeout?.binding.destination
      if (
        target &&
        (!owner ||
          target.kind !== 'structured' ||
          target.sessionId !== botHome(bot, home) ||
          !automationReturnTargetCurrent(owner, target))
      ) {
        throw new Error('The original bot Home is unavailable.')
      }
      const sessionId =
        target?.kind === 'structured' ? target.sessionId : await chats.ensure(bot.id, home)
      const messageId = automationResultNoteClientMessageId(note.runId)
      const existing = await (
        await host.conversation(sessionId)
      ).journal.reads.item(agentJournalItemKey({ provider: 'orca', clientMessageId: messageId }))
      return writeStructuredAgentSessionOrcaNote(host, sessionId, messageId, {
        ...(existing?.body.kind === 'status' && 'automationReceipt' in existing.body
          ? {
              automationReceipt: existing.body.automationReceipt,
              automationReceiptSha256: existing.body.automationReceiptSha256
            }
          : {}),
        ...automationResultNoteBody(note)
      })
    }
    return owner && run?.closeout
      ? owner.service.runInAutomationLane(run.automationId, write)
      : write()
  }
}
