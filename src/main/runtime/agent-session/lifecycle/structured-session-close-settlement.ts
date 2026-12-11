import { getStructuredAgentSessionHost } from '../../../native-chat/agent-session-wire/host/structured-agent-session-registry'
import type { StructuredAgentSessionHost } from '../../../native-chat/agent-session-wire/host/structured-agent-session-host'
import { structuredSessionCloseSettled } from '../../orchestration/terminal-authority/structured-sessions/structured-worker-authority'
import {
  captureStructuredSessionSurface,
  retireCapturedStructuredSessionSurface,
  type StructuredSessionSurface,
  type StructuredSessionSurfaceRuntime
} from './structured-agent-session-close'

export async function settleCancelledStart(
  host: StructuredAgentSessionHost,
  sessionId: string,
  surface: StructuredSessionSurface | null,
  runtime: StructuredSessionSurfaceRuntime | undefined,
  admitRetirement?: () => boolean,
  deferRetirement?: true,
  acknowledgeRetirement?: true,
  retireLegacy?: () => Promise<void>
): Promise<{ stopped: boolean; retired: boolean }> {
  try {
    await host.reads.startAttemptsEnded(sessionId)
    if (!structuredSessionCloseSettled(sessionId)) {
      return { stopped: false, retired: false }
    }
    if (deferRetirement) {
      return { stopped: true, retired: false }
    }
    if (!acknowledgeRetirement && !admitRetirement && retireLegacy) {
      await retireLegacy()
      return {
        stopped: true,
        retired: structuredSessionRetirementSettled(host, sessionId, runtime)
      }
    }
    const retirement = await retireCapturedStructuredSessionSurface(
      host,
      sessionId,
      surface,
      runtime,
      false,
      admitRetirement,
      acknowledgeRetirement
    )
    return {
      stopped: true,
      retired: retirement.committed && structuredSessionRetirementSettled(host, sessionId, runtime)
    }
  } catch (error) {
    host.deps.logger.warn('settling a cancelled start failed', {
      scope: 'cancelled-start-close',
      sessionId,
      error
    })
    return { stopped: false, retired: false }
  }
}

export function structuredSessionRetirementSettled(
  host: Pick<StructuredAgentSessionHost, 'getSessionTabId'>,
  sessionId: string,
  runtime?: Pick<StructuredSessionSurfaceRuntime, 'captureStructuredAgentSessionPresentation'>
): boolean {
  if (host.getSessionTabId(sessionId) !== null) {
    return false
  }
  const presentation = runtime?.captureStructuredAgentSessionPresentation(sessionId)
  return (
    !runtime || (!!presentation && presentation.raw === null && presentation.saved.length === 0)
  )
}

export function captureInstalledStructuredSessionSurface(
  sessionId: string,
  runtime: StructuredSessionSurfaceRuntime
): StructuredSessionSurface | null {
  const host = getStructuredAgentSessionHost()
  return host ? captureStructuredSessionSurface(host, sessionId, runtime) : null
}

/** A gone chat closes in every person's list; otherwise only in the stamped owner's list. */
export async function retireClosedChatTabs(
  host: StructuredAgentSessionHost,
  sessionId: string,
  surface: StructuredSessionSurface | null,
  runtime: StructuredSessionSurfaceRuntime | undefined,
  chatGone: true | undefined
): Promise<void> {
  const person = runtime && !chatGone ? runtime.chatTabPersonOf(sessionId) : 'no-one'
  const closed = !runtime
    ? { hostList: true }
    : await runtime.closeChatTabs({
        people: person === 'no-one' ? runtime.chatTabPeople(sessionId) : [person],
        sessionId
      })
  if (closed.hostList) {
    await retireCapturedStructuredSessionSurface(host, sessionId, surface, runtime)
  }
}
