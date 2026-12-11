import type { CodexManualBoundary } from './codex-manual-run-boundary'
import { canonicalAgentSessionDigest } from '../../../../shared/agent-session/lifecycle/operations/agent-session-mutation-envelope'
import type { CodexAppServerConnection } from '../../app-server/codex-app-server-connection-types'
import type { ManualNativeToolPolicy } from './codex-manual-native-policy'
import { isRecord } from './codex-mcp-server-status'

export function manualHookAllows(value: unknown, policy?: ManualNativeToolPolicy): boolean {
  if (
    !policy ||
    typeof value !== 'object' ||
    value === null ||
    Array.isArray(value) ||
    !('hook_event_name' in value) ||
    value.hook_event_name !== 'PreToolUse' ||
    !('tool_name' in value) ||
    !('tool_input' in value) ||
    typeof value.tool_input !== 'object' ||
    value.tool_input === null ||
    Array.isArray(value.tool_input)
  ) {
    return false
  }
  const args = value.tool_input
  if (value.tool_name === policy.identity) {
    return Object.keys(args).length === 0
  }
  return (
    value.tool_name === policy.fetch &&
    Object.keys(args).length === 1 &&
    'id' in args &&
    args.id === policy.pageId
  )
}

export function nativeNotionArgumentsFit(schema: unknown, args: Record<string, string>): boolean {
  if (!isRecord(schema) || schema.type !== 'object' || !isRecord(schema.properties)) {
    return false
  }
  if (
    Object.keys(schema).some(
      (key) =>
        ![
          'type',
          'properties',
          'required',
          'additionalProperties',
          'description',
          'title',
          '$schema'
        ].includes(key)
    )
  ) {
    return false
  }
  if (
    schema.required !== undefined &&
    (!Array.isArray(schema.required) ||
      schema.required.some((key) => typeof key !== 'string' || !(key in args)))
  ) {
    return false
  }
  return Object.keys(args).every((key) => {
    const property = isRecord(schema.properties) ? schema.properties[key] : undefined
    return (
      isRecord(property) &&
      property.type === 'string' &&
      Object.keys(property).every((field) =>
        ['type', 'description', 'title', 'examples', 'default'].includes(field)
      )
    )
  })
}

export class CodexManualBoundaryRefused extends Error {}

const sanitize = (value: string) =>
  value
    .toLowerCase()
    .replace(/[^a-z0-9]/g, '_')
    .replace(/^_+|_+$/g, '') || 'app'

export function nativeCallableName(tool: Record<string, unknown>): {
  name: string
  namespace: string
  connector: string
} {
  const meta = tool._meta
  if (
    !isRecord(meta) ||
    typeof meta.connector_id !== 'string' ||
    typeof meta.connector_name !== 'string' ||
    typeof tool.name !== 'string'
  ) {
    throw new CodexManualBoundaryRefused('Native connector identity is unavailable.')
  }
  if (
    [meta.connector_id, meta.connector_name, tool.name].some((value) => /[^\x20-\x7e]/.test(value))
  ) {
    throw new CodexManualBoundaryRefused(
      'Native callable normalization is outside the supported ASCII contract.'
    )
  }
  const namespace = `codex_apps__${sanitize(meta.connector_name)}`
  let name = sanitize(tool.name)
  for (const prefix of [meta.connector_name, meta.connector_id]) {
    const normalized = sanitize(prefix.trim())
    if (name.startsWith(normalized) && name.length > normalized.length) {
      name = name.slice(normalized.length)
      break
    }
  }
  name = name.replace(/^_+/, '')
  if (!name || namespace.length + name.length + 7 > 128) {
    throw new CodexManualBoundaryRefused(
      'Native callable normalization requires an unsupported shortened identity.'
    )
  }
  return { name, namespace, connector: meta.connector_id }
}

export async function nativeAccountDigest(
  connection: Pick<CodexAppServerConnection, 'request'>
): Promise<string> {
  const response = await connection.request('account/read', {})
  const sessions = await connection.request('accountSession/list', {})
  if (
    !isRecord(response) ||
    !isRecord(response.account) ||
    response.account.type !== 'chatgpt' ||
    !isRecord(sessions) ||
    typeof sessions.activeSessionId !== 'string' ||
    !Array.isArray(sessions.sessions)
  ) {
    throw new CodexManualBoundaryRefused('The authenticated native account owner is unavailable.')
  }
  const active = sessions.sessions.filter(
    (entry) =>
      isRecord(entry) && entry.sessionId === sessions.activeSessionId && entry.isActive === true
  )
  if (
    active.length !== 1 ||
    !isRecord(active[0]) ||
    typeof active[0].userId !== 'string' ||
    typeof active[0].selectedWorkspaceAccountId !== 'string' ||
    active[0].email !== response.account.email
  ) {
    throw new CodexManualBoundaryRefused(
      'The selected native account/workspace identity is ambiguous.'
    )
  }
  return canonicalAgentSessionDigest({
    sessionId: active[0].sessionId,
    userId: active[0].userId,
    workspaceAccountId: active[0].selectedWorkspaceAccountId,
    account: response.account
  })
}

export const MANUAL_FEATURES_OFF = [
  'shell_tool',
  'unified_exec',
  'code_mode',
  'code_mode_only',
  'code_mode_host',
  'code_mode_only_strict_3p_tools',
  'image_generation',
  'browser_use',
  'computer_use',
  'multi_agent_v2',
  'plugins'
] as const

export async function requireManualProcessPolicy(
  connection: Pick<CodexAppServerConnection, 'request'>,
  boundary: CodexManualBoundary
): Promise<void> {
  const response = await connection.request('config/read', {
    cwd: boundary.cwd,
    includeLayers: true
  })
  const requirements = await connection.request('configRequirements/read', {})
  if (
    !isRecord(response) ||
    !isRecord(response.config) ||
    !isRecord(response.origins) ||
    !isRecord(requirements) ||
    requirements.requirements !== null ||
    response.config.web_search !== 'disabled' ||
    !isRecord(response.config.features) ||
    MANUAL_FEATURES_OFF.some(
      (name) =>
        !isRecord(response.config) ||
        !isRecord(response.config.features) ||
        response.config.features[name] !== false
    )
  ) {
    throw new CodexManualBoundaryRefused(
      'Native invocation restrictions were not applied before inference.'
    )
  }
  const servers = response.config.mcp_servers
  const providers = response.config.model_providers
  if (
    (servers !== undefined &&
      (!isRecord(servers) ||
        Object.values(servers).some((server) => !isRecord(server) || server.enabled !== false))) ||
    (response.config.model_provider !== undefined && response.config.model_provider !== 'openai') ||
    (providers !== undefined && (!isRecord(providers) || Object.keys(providers).length > 0))
  ) {
    throw new CodexManualBoundaryRefused(
      'Configured execution servers or model providers are outside this native invocation.'
    )
  }
  if (
    !Array.isArray(response.layers) ||
    !response.layers.every(
      (layer) =>
        isRecord(layer) &&
        isRecord(layer.name) &&
        isRecord(layer.config) &&
        ['packagedDefaults', 'user', 'project', 'system', 'sessionFlags'].includes(
          String(layer.name.type)
        ) &&
        (layer.disabledReason != null ||
          layer.name.type === 'sessionFlags' ||
          !Object.hasOwn(layer.config, 'hooks') ||
          (isRecord(layer.config.hooks) && Object.keys(layer.config.hooks).length === 0))
    )
  ) {
    throw new CodexManualBoundaryRefused('Original hook or managed policy would be replaced.')
  }
  if (
    Object.values(response.origins).some(
      (origin) =>
        isRecord(origin) &&
        isRecord(origin.name) &&
        String(origin.name.type).startsWith('legacyManaged')
    )
  ) {
    throw new CodexManualBoundaryRefused('Managed invocation policy cannot be established.')
  }
}
