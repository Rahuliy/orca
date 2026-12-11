import type { OrcaRuntimeService } from '../../../orca-runtime'
import { getStructuredAgentSessionHost } from '../../../../native-chat/agent-session-wire/host/structured-agent-session-registry'
import { readNewestBotActingTurn } from '../../../../bots/bot-acting-turn-read'
import { botRequestActsFor } from './messaging/bot-request-record'
import type { OrchestrationEntryCaller } from '../../../orchestration/addressing/orchestration-caller-identity'
import { botOfHome } from '../../../../bots/bot-home-membership'
import type { HomeTaskCommissionInput } from '../../../../../shared/rpc-contract/orchestration/home-task-commission'
import {
  homeTaskByKey,
  homeTaskByTask,
  requireHomeTaskIdentity,
  refuseHomeTask,
  readHomeTaskSelection,
  isHomeCommissionRequest
} from '../../../orchestration/db/tasks/home-task-admission'

export function requireNativeHome(
  runtime: OrcaRuntimeService,
  caller: OrchestrationEntryCaller | undefined,
  commission: HomeTaskCommissionInput
) {
  if (!caller || caller.kind === 'peer') {
    refuseHomeTask('Keyed Home admission requires a resolved local Orca session.')
  }
  const bot = botOfHome(runtime.bots, caller)
  if (!runtime.bots.enabled() || !bot) {
    refuseHomeTask(
      'Only the exact admitted coordinating chat can admit or dispatch this commission.'
    )
  }
  const db = runtime.getOrchestrationDb()
  const selected = readHomeTaskSelection(db, commission)
  if (selected.botId !== bot.id || selected.recipientSessionId !== caller.orcaSessionId) {
    refuseHomeTask(
      'This commission requires a native admitted handoff addressed to the selected Home.'
    )
  }
  return { botId: bot.id, owner: caller.orcaSessionId }
}

type KeyedStart = {
  homeCommission?: HomeTaskCommissionInput
  task?: string
  run?: string
  spec?: string
  on?: string
  retryOf?: string
  adoptTaskId?: string
  parent?: string
  deps?: string
  forQuestion?: string
}

export async function requireActiveHomeCommission(
  runtime: OrcaRuntimeService,
  params: KeyedStart,
  caller: OrchestrationEntryCaller | undefined
): Promise<void> {
  if (!caller || caller.kind === 'peer' || !botOfHome(runtime.bots, caller)) {
    return
  }
  const host = getStructuredAgentSessionHost()
  if (!host?.journalReads) {
    return
  }
  const db = runtime.getOrchestrationDb()
  const turn = await readNewestBotActingTurn(
    await host.journalReads(caller.sessionId),
    {
      isBotRequest: (id) => db.getBotRequest(id) !== undefined,
      botRequestActsFor: (id) => botRequestActsFor(db, id),
      conversationActsFor: [],
      conversationWorkspaceId: null,
      automationPlace: () => null
    },
    undefined,
    false
  )
  const keyed = turn.requestIds.filter((id) => isHomeCommissionRequest(db, id))
  if (keyed.length > 1 || (keyed.length === 1 && params.homeCommission?.request !== keyed[0])) {
    refuseHomeTask(
      'This active native turn received a keyed Home commission; exact unambiguous keyed admission is required before starting work.'
    )
  }
}

export function requireKeyedHomeStart(
  runtime: OrcaRuntimeService,
  params: KeyedStart,
  caller: OrchestrationEntryCaller | undefined
) {
  if (!params.homeCommission && !params.task && !params.forQuestion) {
    return undefined
  }
  const db = runtime.getOrchestrationDb()
  const row = params.task ? homeTaskByTask(db, params.task) : undefined
  if (!params.homeCommission && !row && !isHomeCommissionRequest(db, params.forQuestion)) {
    return undefined
  }
  if (
    !params.homeCommission ||
    !params.task ||
    !params.run ||
    params.spec ||
    params.on ||
    params.retryOf ||
    params.adoptTaskId ||
    params.parent ||
    params.deps ||
    (params.forQuestion && params.forQuestion !== params.homeCommission.request)
  ) {
    refuseHomeTask(
      'Keyed Home start requires its admitted key, target, Run and exact prebound Task; inline spec, remote placement and retry are refused.'
    )
  }
  const home = requireNativeHome(runtime, caller, params.homeCommission)
  const bound = row ?? homeTaskByKey(db, params.homeCommission.key)
  if (!bound || bound.bot_id !== home.botId) {
    refuseHomeTask('No native Home admission binds this Task.')
  }
  requireHomeTaskIdentity(db, bound, params.homeCommission, home.owner, params.task, params.run)
  return bound
}

export function replayKeyedHomeStart(
  runtime: OrcaRuntimeService,
  params: KeyedStart,
  caller: OrchestrationEntryCaller | undefined,
  identity: { callerFingerprint: string; requestId: string; method: string; payloadHash: string }
) {
  const bound = requireKeyedHomeStart(runtime, params, caller)
  if (!bound?.dispatch_id) {
    return undefined
  }
  const db = runtime.getOrchestrationDb()
  if (
    !bound.caller_fingerprint ||
    !bound.mutation_request_id ||
    !bound.payload_hash ||
    identity.callerFingerprint !== bound.caller_fingerprint ||
    identity.payloadHash !== bound.payload_hash
  ) {
    refuseHomeTask('Original keyed Home mutation does not match; no launch is authorized.')
  }
  const original = db.getMutationReceipt(bound.caller_fingerprint, bound.mutation_request_id)
  if (
    !original ||
    original.method !== 'orchestration.workerStart' ||
    original.payload_hash !== bound.payload_hash
  ) {
    refuseHomeTask('Original Home mutation receipt is absent or mismatched; hold.')
  }
  let stored: {
    accepted?: { taskId?: string; dispatchId?: string }
    taskId?: string
    runId?: string
    dispatchId?: string
    state?: string
    mutation?: { requestId?: string }
  } | null = null
  try {
    stored = JSON.parse(original.receipt ?? 'null')
  } catch {
    /* malformed receipts hold */
  }
  const accepted = original.state === 'pending' ? stored?.accepted : stored
  const dispatch = db.getDispatchContextById(bound.dispatch_id)
  const worker = db.getWorkerDispatch(bound.dispatch_id)
  if (
    !stored ||
    accepted?.taskId !== bound.task_id ||
    accepted.dispatchId !== bound.dispatch_id ||
    dispatch?.task_id !== bound.task_id ||
    dispatch.run_id !== bound.run_id ||
    dispatch.creator_orca_session_id !== bound.owner_session_id ||
    db.getDispatchContext(bound.task_id)?.id !== bound.dispatch_id ||
    !worker ||
    !['starting', 'ready', 'succeeded'].includes(worker.state)
  ) {
    refuseHomeTask(
      'Original Home acceptance cannot be verified against native Dispatch state; hold.'
    )
  }
  if (original.state === 'completed') {
    if (
      stored.runId !== bound.run_id ||
      stored.state !== 'ready' ||
      stored.mutation?.requestId !== bound.mutation_request_id ||
      !['ready', 'succeeded'].includes(worker.state)
    ) {
      refuseHomeTask('Completed Home receipt is unknown, failed or mismatched; hold.')
    }
    return { receipt: stored, requestId: bound.mutation_request_id }
  }
  return {
    receipt: {
      runId: bound.run_id,
      taskId: bound.task_id,
      dispatchId: bound.dispatch_id,
      state: worker.state === 'starting' ? 'outcome_unknown' : 'ready',
      stage: worker.stage
    },
    requestId: bound.mutation_request_id
  }
}
