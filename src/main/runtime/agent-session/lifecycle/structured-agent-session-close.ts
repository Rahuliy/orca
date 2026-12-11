import {
  settleCancelledStart,
  retireClosedChatTabs,
  structuredSessionRetirementSettled
} from './structured-session-close-settlement'
export { structuredSessionRetirementSettled }
export { captureInstalledStructuredSessionSurface } from './structured-session-close-settlement'
import type { StructuredAgentSessionCloseWork } from '../../../native-chat/agent-session-wire/termination/structured-agent-session-close-work'
import type { StructuredAgentSessionHost } from '../../../native-chat/agent-session-wire/host/structured-agent-session-host'
import { getStructuredAgentSessionHost } from '../../../native-chat/agent-session-wire/host/structured-agent-session-registry'
import type { OrcaRuntimeService } from '../../orca-runtime'
import { prepareClosingBotSideChatHandover } from '../../../bots/bot-side-chat-handover'
import {
  observeStructuredSession,
  structuredSessionCloseSettled
} from '../../orchestration/terminal-authority/structured-sessions/structured-worker-authority'

export type StructuredAgentSessionCloseOutcome = {
  stopped: boolean
  /** Provider settlement alone does not prove that its live and saved tabs retired. */
  retired?: boolean
  closeAttempted: boolean
  reason?: string
  /** The close cut a start whose acquire had not returned: true once that start has ended and its
   *  exit is proven, false when it ended without that proof. */
  whenStartEnds?: Promise<boolean>
  whenStartRetires?: Promise<boolean>
}

export type StructuredSessionSurfaceRuntime = Pick<
  OrcaRuntimeService,
  | 'currentLocalStructuredSessionPresentation'
  | 'captureStructuredAgentSessionPresentation'
  | 'retireStructuredAgentSessionTabFromSnapshot'
  | 'removeCapturedStructuredSessionSavedTabs'
  | 'chatTabPersonOf'
  | 'chatTabPeople'
  | 'closeChatTabs'
> &
  Partial<Pick<OrcaRuntimeService, 'whenStructuredAgentSessionTabChangesSettled'>>

export type StructuredSessionSurface = {
  tableId: string | null
  /** The teammate's own workspace it landed in: the host's tab is not this write's. */
  personList?: string
  presentation?: Omit<
    ReturnType<StructuredSessionSurfaceRuntime['captureStructuredAgentSessionPresentation']>,
    'saved'
  > & { saved: readonly { worktreeId: string; tabId: string }[] }
}

export type StructuredAgentSessionCloseOptions = {
  runtime?: StructuredSessionSurfaceRuntime
  surface?: StructuredSessionSurface | null
  afterClose?: () => void
  // Last word in the session lane before Stop.
  admitClose?: (work: StructuredAgentSessionCloseWork) => boolean
  /** Callers that handle bot handover on their own boundary (delete, Home `/new`, member close) skip it here. */
  skipBotHandover?: boolean
  /** The chat stops existing (it is deleted): its tab closes in every person's list. */
  chatGone?: true
  admitRetirement?: () => boolean
  deferRetirement?: true
  acknowledgeRetirement?: true
}

export async function closeStructuredAgentSessionChild(
  sessionId: string,
  options: StructuredAgentSessionCloseOptions = {}
): Promise<StructuredAgentSessionCloseOutcome> {
  const host = getStructuredAgentSessionHost()
  if (!host) {
    return {
      stopped: false,
      retired: false,
      closeAttempted: false,
      reason: 'The structured agent-session host is not installed; no session was closed.'
    }
  }
  const surface =
    options.surface === undefined
      ? captureStructuredSessionSurface(host, sessionId, options.runtime)
      : options.surface
  const handOver = prepareClosingBotSideChatHandover(
    host,
    sessionId,
    options.runtime,
    options.skipBotHandover
  )
  const admitClose = options.admitClose
  const startingOrWindingDown = () =>
    host.reads.agentStarting(sessionId) || host.reads.startWindingDown(sessionId)
  const wasStarting = startingOrWindingDown()
  let admitted = admitClose === undefined
  let closeFailure: string | undefined
  try {
    await host.close(
      sessionId,
      'evict',
      admitClose
        ? (work) => {
            admitted = admitClose(work)
            return admitted
          }
        : undefined
    )
  } catch (error) {
    closeFailure = error instanceof Error ? error.message : String(error)
  } finally {
    // A refused close leaves the live worker's ownership and retry edges intact.
    if (admitted) {
      options.afterClose?.()
    }
  }
  if (
    admitted &&
    // A start may also have registered after that read, before this close's lane cut it.
    (wasStarting || startingOrWindingDown()) &&
    closeFailure === undefined &&
    !structuredSessionCloseSettled(sessionId)
  ) {
    // The aborted start refuses its late child, but an acquire may return long after: never wait on it.
    const settlement = settleCancelledStart(
      host,
      sessionId,
      surface,
      options.runtime,
      options.admitRetirement,
      options.deferRetirement,
      options.acknowledgeRetirement,
      async () => {
        await retireClosedChatTabs(host, sessionId, surface, options.runtime, options.chatGone)
        await handOver?.()
      }
    )
    return {
      stopped: false,
      retired: false,
      closeAttempted: true,
      reason: STARTING_AGENT_STOPPING_REASON,
      whenStartEnds: settlement.then((result) => result.stopped),
      whenStartRetires: settlement.then((result) => result.retired)
    }
  }
  if (!admitted || !structuredSessionCloseSettled(sessionId)) {
    return {
      stopped: false,
      retired: false,
      closeAttempted: true,
      reason:
        closeFailure ??
        observeStructuredSession(sessionId).reason ??
        'The structured session is still attached after close.'
    }
  }
  if (options.deferRetirement) {
    return { stopped: true, retired: false, closeAttempted: true }
  }
  if (!options.acknowledgeRetirement && !options.admitRetirement) {
    await retireClosedChatTabs(host, sessionId, surface, options.runtime, options.chatGone)
    await handOver?.()
    return {
      stopped: true,
      closeAttempted: true,
      ...(wasStarting ? { reason: STARTING_AGENT_STOPPED_REASON } : {})
    }
  }
  const retirement = await retireCapturedStructuredSessionSurface(
    host,
    sessionId,
    surface,
    options.runtime,
    false,
    options.admitRetirement,
    options.acknowledgeRetirement
  )
  await handOver?.()
  return {
    stopped: true,
    retired:
      retirement.committed && structuredSessionRetirementSettled(host, sessionId, options.runtime),
    closeAttempted: true,
    ...(wasStarting ? { reason: STARTING_AGENT_STOPPED_REASON } : {})
  }
}

export const STARTING_AGENT_STOPPED_REASON =
  'Its agent was still starting; Orca cancelled the start.'

export const STARTING_AGENT_STOPPING_REASON =
  'Its agent was still starting; Orca will close it as soon as it comes up.'

/** Capture actual presentation independently: a failed SHOW can leave Retry with no table row. */
export function captureStructuredSessionSurface(
  host: StructuredAgentSessionHost,
  sessionId: string,
  runtime?: StructuredSessionSurfaceRuntime
): StructuredSessionSurface | null {
  try {
    return {
      tableId: host.getSessionTabId(sessionId),
      ...(runtime
        ? { presentation: runtime.captureStructuredAgentSessionPresentation(sessionId) }
        : {})
    }
  } catch (error) {
    host.deps.logger.warn('reading the closing chat surface failed', {
      scope: 'tab-close-capture',
      sessionId,
      error
    })
    return null
  }
}

export function structuredSessionSurfaceIsCurrent(
  host: StructuredAgentSessionHost,
  sessionId: string,
  surface: StructuredSessionSurface | null,
  runtime?: StructuredSessionSurfaceRuntime,
  hidden = false
): boolean {
  if (!surface) {
    return false
  }
  try {
    if (host.getSessionTabId(sessionId) !== (hidden ? null : surface.tableId)) {
      return false
    }
    if (!surface.presentation) {
      return !runtime
    }
    if (!runtime) {
      return false
    }
    const raw = runtime.currentLocalStructuredSessionPresentation(sessionId)
    const captured = surface.presentation.raw
    return (
      raw === null ||
      (captured !== null && raw.worktreeId === captured.worktreeId && raw.tabId === captured.tabId)
    )
  } catch {
    return false
  }
}

/** Bookkeeping cannot invalidate native proof or reach a surface created after admission.
 *  `background`: the chat keeps working with no tab, so it stays open. */
export async function retireCapturedStructuredSessionSurface(
  host: StructuredAgentSessionHost,
  sessionId: string,
  surface: StructuredSessionSurface | null,
  runtime?: StructuredSessionSurfaceRuntime,
  background = false,
  admitRetirement?: () => boolean,
  acknowledgeRetirement?: true
): Promise<{ committed: boolean; error?: unknown }> {
  const current = (hidden = false) =>
    (admitRetirement?.() ?? true) &&
    structuredSessionSurfaceIsCurrent(host, sessionId, surface, runtime, hidden)
  if (!current()) {
    return { committed: false }
  }
  let committed = false
  let failure: unknown
  const obsolete = new Error('Chat tab was replaced')
  try {
    await host.setSessionTabVisibility(sessionId, false, undefined, {
      deferHiddenNotice: true,
      ...(background ? { background } : {}),
      check: () => {
        if (!current()) {
          throw obsolete
        }
      }
    })
    committed = true
  } catch (error) {
    if (error === obsolete || !current()) {
      return { committed: false }
    }
    failure = error
    host.deps.logger.warn('recording a closed chat tab failed', {
      scope: 'tab-close-hide',
      sessionId,
      error
    })
  }
  if (!current(committed)) {
    return { committed: false }
  }
  const presentation = surface?.presentation
  try {
    if (presentation?.raw) {
      runtime?.retireStructuredAgentSessionTabFromSnapshot(
        sessionId,
        presentation.raw.tabId,
        presentation.raw.worktreeId
      )
    }
    if (committed && current(true)) {
      if (presentation) {
        runtime?.removeCapturedStructuredSessionSavedTabs(sessionId, presentation.saved)
      }
      host.notifySessionTabHidden?.(sessionId)
    }
    if (acknowledgeRetirement) {
      await runtime?.whenStructuredAgentSessionTabChangesSettled?.()
    }
  } catch (error) {
    host.deps.logger.warn('cleaning up a closed chat presentation failed', {
      scope: 'tab-close-presentation-cleanup',
      sessionId,
      error
    })
  }
  return { committed, ...(failure === undefined ? {} : { error: failure }) }
}
