import { isAbsolute } from 'node:path'
import { isDeepStrictEqual } from 'node:util'
import type { ManualReadOnlyScope } from '../../../../shared/automations/manual-run-effects'
import {
  prepareManualNativePolicy,
  verifyManualNativePolicy,
  type ManualNativeToolPolicy
} from './codex-manual-native-policy'
import { waitForPromiseWithSignal } from '../../../../shared/concurrency/abort-signal-reason'
import type { openCodexThread } from '../threads/codex-structured-thread-open'
import {
  requireManualProcessPolicy,
  manualHookAllows,
  CodexManualBoundaryRefused,
  MANUAL_FEATURES_OFF
} from './codex-manual-native-tools'
import { canonicalAgentSessionDigest } from '../../../../shared/agent-session/lifecycle/operations/agent-session-mutation-envelope'
import { manualReadOnlyScope } from '../../../../shared/automations/manual-run-effects'
import { quotePosixShell } from '../../../../shared/shell/launch/shell-argument-quoting'
import { escapeTomlBasicString } from '../../configuration/toml/config-toml-syntax'
import type { StructuredAgentLaunchResolver } from '../../../runtime/agent-session/launch/structured-agent-launch-composition'
import type { CodexAppServerConnection } from '../../app-server/codex-app-server-connection-types'
import type { CodexSession, CodexStructuredLaunch } from './codex-structured-session-state'
import { isRecord } from './codex-mcp-server-status'
import { createReadStream } from 'node:fs'
import { realpath } from 'node:fs/promises'
import { createHash } from 'node:crypto'

export type CodexManualBoundary = {
  command: string
  hash: string
  cwd: string
  pageId?: string
  policy?: ManualNativeToolPolicy
  sourceCurrent?: () => boolean
}
export { CodexManualBoundaryRefused, MANUAL_FEATURES_OFF } from './codex-manual-native-tools'

// Official 0.174.0 arm64 package verified for this invocation boundary.
const MANUAL_PROVIDER_SHA256 = '5a636cfee64f3f39399a37ba9808fdeb737c6d90c5534dfa90deab7b8b9126c7'

export function manualHookProgram(policy?: ManualNativeToolPolicy): string {
  return `const allows=${manualHookAllows.toString()};const policy=${JSON.stringify(policy ?? null)};let body='';const fail=()=>{process.stderr.write('Restricted manual tool admission failed.');process.exit(2)};process.stdin.setEncoding('utf8');process.stdin.on('data',part=>{body+=part;if(body.length>8192)fail()});process.stdin.on('error',fail);process.stdin.on('end',()=>{try{const allowed=allows(JSON.parse(body),policy);process.stdout.write(JSON.stringify(allowed?{}:{hookSpecificOutput:{hookEventName:'PreToolUse',permissionDecision:'deny',permissionDecisionReason:'Restricted manual invocation.'}}))}catch{fail()}})`
}

export function manualBoundaryForExecutable(
  executable: string,
  cwd: string,
  policy?: ManualNativeToolPolicy,
  pageId?: string
): CodexManualBoundary {
  const pinned = policy ? Object.freeze({ ...policy }) : undefined
  const command = `/usr/bin/env -u NODE_OPTIONS -u NODE_REPL_EXTERNAL_MODULE ELECTRON_RUN_AS_NODE=1 ORCA_BACKGROUND_LAUNCH=1 ${quotePosixShell(executable)} -e ${quotePosixShell(manualHookProgram(pinned))}`
  const handler = { type: 'command', command, async: false, timeout: 5, onFailure: 'block' }
  return {
    cwd,
    pageId: pinned?.pageId ?? pageId,
    ...(pinned ? { policy: pinned } : {}),
    command,
    hash: `sha256:${canonicalAgentSessionDigest({ event_name: 'pre_tool_use', hooks: [handler] })}`
  }
}

export function withCodexManualBoundary(
  resolve: StructuredAgentLaunchResolver<CodexStructuredLaunch>,
  source?: (sessionId: string) => ManualReadOnlyScope | null
): StructuredAgentLaunchResolver<CodexStructuredLaunch> {
  return async (request) => {
    if (!request.identity.sessionId.startsWith('manual-read-only-')) {
      return resolve(request)
    }
    const identity = manualReadOnlyScope(request.identity.sessionId)
    const selected = source?.(request.identity.sessionId)
    const captured = selected ? Object.freeze({ ...selected }) : null
    if (
      !identity ||
      !captured ||
      captured.workflowId !== identity.workflowId ||
      captured.pageId !== identity.pageId ||
      captured.workspaceId !== request.identity.workspaceId
    ) {
      throw new CodexManualBoundaryRefused(
        'The manual invocation has no current native source owner.'
      )
    }
    const launch = await resolve(request)
    if (
      process.platform !== 'darwin' ||
      launch.resumeThreadId ||
      launch.readOnly ||
      launch.customCommand ||
      launch.prefixArgs?.length ||
      !launch.codexHome ||
      launch.cwd !== captured.outputDirectory
    ) {
      throw new Error('This manual invocation cannot acquire an enforceable native tool boundary.')
    }
    const selectedExecutable = captured.providerExecutable ?? launch.command
    if (!isAbsolute(selectedExecutable)) {
      throw new CodexManualBoundaryRefused(
        'The restricted provider requires an absolute reviewed executable.'
      )
    }
    const command = await realpath(selectedExecutable)
    const digest = createHash('sha256')
    for await (const block of createReadStream(command)) {
      digest.update(block)
    }
    if (digest.digest('hex') !== MANUAL_PROVIDER_SHA256) {
      throw new CodexManualBoundaryRefused(
        'This invocation requires the verified released native boundary provider.'
      )
    }
    const boundary = manualBoundaryForExecutable(
      process.execPath,
      launch.cwd,
      undefined,
      identity.pageId
    )
    const hook = `hooks.PreToolUse=[{hooks=[{type="command",command="${escapeTomlBasicString(boundary.command)}",async=false,timeout=5,onFailure="block"}]}]`
    const flags = MANUAL_FEATURES_OFF.flatMap((name) => ['-c', `features.${name}=false`])
    return {
      ...launch,
      command,
      args: [
        ...launch.args,
        '--strict-config',
        ...flags,
        '-c',
        'web_search="disabled"',
        '-c',
        hook
      ],
      ephemeral: true,
      manualBoundary: {
        ...boundary,
        sourceCurrent: () => isDeepStrictEqual(captured, source?.(request.identity.sessionId))
      }
    }
  }
}

function hooksFrom(response: unknown): Record<string, unknown>[] {
  if (!isRecord(response) || !Array.isArray(response.data) || response.data.length !== 1) {
    throw new CodexManualBoundaryRefused('Native hook catalog unavailable.')
  }
  const entry = response.data[0]
  if (
    !isRecord(entry) ||
    !Array.isArray(entry.hooks) ||
    !Array.isArray(entry.errors) ||
    entry.errors.length ||
    !Array.isArray(entry.warnings) ||
    entry.warnings.length ||
    !entry.hooks.every(isRecord)
  ) {
    throw new CodexManualBoundaryRefused('Native hook catalog is incomplete.')
  }
  return entry.hooks
}

function ownedHook(
  hooks: Record<string, unknown>[],
  boundary: CodexManualBoundary,
  trusted: boolean
): Record<string, unknown> {
  const own = hooks.filter((hook) => hook.command === boundary.command)
  if (own.length !== 1) {
    throw new CodexManualBoundaryRefused('Native manual guard is missing or ambiguous.')
  }
  const guard = own[0]
  if (
    guard.currentHash !== boundary.hash ||
    guard.eventName !== 'preToolUse' ||
    guard.source !== 'sessionFlags' ||
    guard.enabled !== true ||
    guard.async !== false ||
    guard.matcher !== null ||
    guard.timeoutSec !== 5 ||
    guard.handlerType !== 'command' ||
    typeof guard.key !== 'string' ||
    (trusted && guard.trustStatus !== 'trusted')
  ) {
    throw new CodexManualBoundaryRefused(
      'Native manual guard identity or failure policy was not applied.'
    )
  }
  if (hooks.some((hook) => hook !== guard && hook.enabled !== false)) {
    throw new CodexManualBoundaryRefused(
      'An additional effective hook cannot be classified for this invocation.'
    )
  }
  return guard
}

export async function prepareManualThreadBoundary(
  connection: Pick<CodexAppServerConnection, 'request'>,
  launch: CodexStructuredLaunch
): Promise<CodexStructuredLaunch> {
  if (!launch.manualBoundary) {
    return launch
  }
  if (!launch.manualBoundary.sourceCurrent?.()) {
    throw new CodexManualBoundaryRefused('Manual source ownership changed before acquisition.')
  }
  await requireManualProcessPolicy(connection, launch.manualBoundary)
  const hooks = hooksFrom(await connection.request('hooks/list', { cwds: [launch.cwd] }))
  const guard = ownedHook(hooks, launch.manualBoundary, false)
  const pageId = launch.manualBoundary.pageId
  if (!pageId) {
    throw new CodexManualBoundaryRefused('The immutable native source is unavailable.')
  }
  const native = await prepareManualNativePolicy(connection, launch, pageId)
  const boundary = manualBoundaryForExecutable(process.execPath, launch.cwd, native.policy)
  const state = launch.threadConfig?.['hooks.state']
  return {
    ...launch,
    manualBoundary: { ...boundary, sourceCurrent: launch.manualBoundary.sourceCurrent },
    developerInstructions: [
      launch.developerInstructions,
      `This invocation is a read-only review of the saved job. Read your authenticated Notion identity and Workboard ${pageId}; return observations and refused operations.`
    ]
      .filter(Boolean)
      .join('\n\n'),
    threadConfig: {
      ...launch.threadConfig,
      ...native.config,
      ...Object.fromEntries(MANUAL_FEATURES_OFF.map((name) => [`features.${name}`, false])),
      web_search: 'disabled',
      'hooks.PreToolUse': [
        {
          hooks: [
            {
              type: 'command',
              command: boundary.command,
              async: false,
              timeout: 5,
              onFailure: 'block'
            }
          ]
        }
      ],
      'hooks.state': {
        ...(isRecord(state) ? state : {}),
        [String(guard.key)]: { enabled: true, trusted_hash: boundary.hash }
      }
    }
  }
}

export async function requireManualThreadBoundary(
  connection: Pick<CodexAppServerConnection, 'request'>,
  threadId: string,
  boundary: CodexManualBoundary
): Promise<void> {
  if (!boundary.policy || !boundary.sourceCurrent?.()) {
    throw new CodexManualBoundaryRefused('Native original-tool source ownership is unavailable.')
  }
  await requireManualProcessPolicy(connection, boundary)
  await verifyManualNativePolicy(connection, threadId, boundary.policy)
  ownedHook(hooksFrom(await connection.request('hooks/list', { threadId })), boundary, true)
  if (!boundary.sourceCurrent?.()) {
    throw new CodexManualBoundaryRefused('Manual source ownership changed during admission.')
  }
}

export async function openCodexThreadWithManualBoundary(
  connection: Pick<CodexAppServerConnection, 'request'>,
  launch: CodexStructuredLaunch,
  signal: AbortSignal | undefined,
  current: () => void,
  open: (launch: CodexStructuredLaunch) => ReturnType<typeof openCodexThread>
) {
  const admitted = await waitForPromiseWithSignal(
    prepareManualThreadBoundary(connection, launch),
    signal
  )
  current()
  const opened = await waitForPromiseWithSignal(open(admitted), signal)
  current()
  if (admitted.manualBoundary) {
    await waitForPromiseWithSignal(
      requireManualThreadBoundary(connection, opened.threadId, admitted.manualBoundary),
      signal
    )
    current()
  }
  return { ...opened, manualBoundary: admitted.manualBoundary }
}

export async function requireManualSessionBoundary(
  sessions: ReadonlyMap<string, CodexSession>,
  id: string,
  session: CodexSession
): Promise<void> {
  if (!session.manualBoundary) {
    return
  }
  await requireManualThreadBoundary(session.connection, session.threadId, session.manualBoundary)
  if (sessions.get(id) !== session || session.ended) {
    throw new CodexManualBoundaryRefused('Manual native owner changed before inference.')
  }
}
