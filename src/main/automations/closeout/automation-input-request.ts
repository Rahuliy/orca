import type { OrcaRuntimeService } from '../../runtime/orca-runtime'
import type { RpcRequest } from '../../runtime/rpc/core'
import type { RpcDispatchStreamingOptions } from '../../runtime/rpc/dispatch/dispatcher-stream-options'

const PERSONAL_INPUT = new Set(
  [
    'send',
    'reveal',
    'close',
    'delete',
    'rename',
    'rewind',
    'conversationCommand',
    'ensure',
    'restartContinue',
    'continueInterrupted',
    'restartResume',
    'queuedMessageUpdate',
    'queuedMessageEditHold',
    'queuedMessageSend',
    'queuedMessageDelete',
    'queuedMessageMove',
    'queuedMessagesResume',
    'respondToApproval',
    'respondToQuestion',
    'setOption',
    'approveAutoReviewDenial',
    'skipAsyncQuestions'
  ].map((name) => `agentSession.${name}`)
)

/** Conservative revocation only; request IDs never grant closure authority. Runs before async admission. */
export function observeAutomationInputRequest(
  runtime: OrcaRuntimeService,
  request: RpcRequest,
  options?: RpcDispatchStreamingOptions
): void {
  const owner = runtime.automationCloseout
  if (!owner) {
    return
  }
  if (
    options?.pairedDeviceId ||
    (options?.clientKind !== undefined &&
      options?.caller?.kind !== 'desktop' &&
      options?.caller?.kind !== 'local-cli')
  ) {
    owner.noteExternalParticipation()
  }
  if (!PERSONAL_INPUT.has(request.method)) {
    return
  }
  const params = request.params
  if (!params || typeof params !== 'object') {
    return
  }
  const envelope = 'envelope' in params ? params.envelope : params
  if (
    envelope &&
    typeof envelope === 'object' &&
    'sessionId' in envelope &&
    typeof envelope.sessionId === 'string'
  ) {
    owner.noteSessionInput(envelope.sessionId)
  }
}
