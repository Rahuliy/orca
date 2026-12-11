import { turnActsForOwner } from '../../../../../bots/bot-request-asker'
import { botOfSession } from '../../../../../bots/bot-session-tabs'
import { parseOrcaSessionAddress } from '../../../../../../shared/agent-session/identity/orca-session-address'
import type { HomeTaskCommissionInput } from '../../../../../../shared/rpc-contract/orchestration/home-task-commission'
import type { OrcaRuntimeService } from '../../../../orca-runtime'
import type { OrchestrationDb } from '../../../../orchestration/db/orchestration-db'
import { OrchestrationError } from '../../../../orchestration/orchestration-error'
import { readBotTurn, type ActingSender } from './bot-recipient'

export async function readHomeRequestSelection(args: {
  runtime: OrcaRuntimeService
  db: OrchestrationDb
  params: { homeSelection?: Omit<HomeTaskCommissionInput, 'request'>; type?: string }
  acting: ActingSender
  pairedSender?: unknown
  receiving: { newChat?: boolean }
}) {
  const { params, acting } = args
  if (!params.homeSelection) {
    return undefined
  }
  const turn = acting.sessionId
    ? (await readBotTurn(args.runtime, args.db, acting.sessionId)).turn
    : undefined
  if (
    params.type !== 'handoff' ||
    !acting.sessionId ||
    acting.worker ||
    !turn?.rootItemId ||
    !turnActsForOwner(turn) ||
    args.pairedSender ||
    args.receiving.newChat
  ) {
    throw new OrchestrationError(
      'forbidden',
      'Only a resolved local owner-authorized turn can select a keyed Home commission.',
      { effectsApplied: false }
    )
  }
  return {
    ...params.homeSelection,
    sourceSessionId: acting.sessionId,
    sourceItemId: turn.rootItemId
  }
}

export function selectHomeRecipient(
  runtime: OrcaRuntimeService,
  source: NonNullable<Awaited<ReturnType<typeof readHomeRequestSelection>>>,
  address: string,
  botId: string,
  recipient: { to: string; runId?: string }
) {
  const selected = parseOrcaSessionAddress(address)
  if (!selected || botOfSession(runtime.bots, selected)?.id !== botId) {
    throw new OrchestrationError(
      'forbidden',
      'Keyed commission requires the exact server-selected Home recipient.',
      { effectsApplied: false }
    )
  }
  return {
    ...source,
    recipientSessionId: selected,
    recipientMailbox: recipient.to,
    recipientRunId: recipient.runId ?? null
  }
}
