import { canonicalAgentSessionDigest } from '../../../../shared/agent-session/lifecycle/operations/agent-session-mutation-envelope'
import { isRecord } from './codex-mcp-server-status'
import type { CodexAppServerConnection } from '../../app-server/codex-app-server-connection-types'
import type { CodexStructuredLaunch } from './codex-structured-session-state'
import {
  nativeNotionArgumentsFit,
  nativeCallableName,
  nativeAccountDigest,
  CodexManualBoundaryRefused
} from './codex-manual-native-tools'

export type ManualNativeToolPolicy = {
  pageId: string
  connectorId: string
  identity: string
  fetch: string
  accountDigest: string
  catalogDigest: string
}
const NATIVE_NOTION_APP_ID = 'asdk_app_69c18c28f1188191bf5b8445c4ab0a2e'
const READS = ['notion.notion-get-self', 'notion.fetch'] as const
function effectiveReadEnabled(config: Record<string, unknown>, id: string, name: string): boolean {
  const apps = isRecord(config.apps) ? config.apps : {}
  const defaults = isRecord(apps._default) ? apps._default : {}
  const app = isRecord(apps[id]) ? apps[id] : {}
  const tools = isRecord(app.tools) ? app.tools : {}
  const tool = isRecord(tools[name]) ? tools[name] : {}
  return (
    (app.enabled ?? defaults.enabled ?? true) === true &&
    (tool.enabled ?? app.default_tools_enabled ?? true) === true &&
    (tool.approval_mode ??
      app.default_tools_approval_mode ??
      defaults.default_tools_approval_mode ??
      'auto') === 'auto' &&
    !app.links
  )
}

function nativeCatalogDigest(server: Record<string, unknown>): string {
  if (!isRecord(server.tools)) {
    throw new CodexManualBoundaryRefused('Native tool catalog is unavailable.')
  }
  return canonicalAgentSessionDigest({
    name: server.name,
    environmentId: server.environmentId ?? null,
    pluginId: server.pluginId ?? null,
    httpOrigin: server.httpOrigin ?? null,
    authStatus: server.authStatus,
    serverInfo: server.serverInfo ?? null,
    tools: READS.map((name) => (isRecord(server.tools) ? server.tools[name] : null))
  })
}

export async function prepareManualNativePolicy(
  connection: Pick<CodexAppServerConnection, 'request'>,
  launch: CodexStructuredLaunch,
  pageId: string
): Promise<{ policy: ManualNativeToolPolicy; config: Record<string, unknown>; catalog: unknown }> {
  const accountDigest = await nativeAccountDigest(connection)
  const settings = await connection.request('config/read', { cwd: launch.cwd, includeLayers: true })
  const apps = await connection.request('app/list', {})
  const catalog = await connection.request('mcpServerStatus/list', {
    serverName: 'codex_apps',
    detail: 'toolsAndAuthOnly'
  })
  if (
    !isRecord(settings) ||
    !isRecord(settings.config) ||
    !isRecord(apps) ||
    !Array.isArray(apps.data) ||
    apps.nextCursor ||
    !isRecord(catalog) ||
    !Array.isArray(catalog.data) ||
    catalog.nextCursor ||
    catalog.data.length !== 1
  ) {
    throw new CodexManualBoundaryRefused('Native read-only acquisition metadata is incomplete.')
  }
  const selected = apps.data.filter(
    (app) =>
      isRecord(app) &&
      app.id === NATIVE_NOTION_APP_ID &&
      app.name === 'Notion' &&
      app.isEnabled === true &&
      app.isAccessible === true
  )
  const server = catalog.data[0]
  if (
    selected.length !== 1 ||
    !isRecord(selected[0]) ||
    typeof selected[0].id !== 'string' ||
    !isRecord(server) ||
    server.name !== 'codex_apps' ||
    server.environmentId != null ||
    server.pluginId ||
    server.toolsError ||
    !isRecord(server.tools)
  ) {
    throw new CodexManualBoundaryRefused(
      'The native Notion catalog is not an unambiguous connected owner.'
    )
  }
  const id = selected[0].id
  const original = await connection.request('app/read', { appIds: [id], includeTools: true })
  if (
    !isRecord(original) ||
    !Array.isArray(original.apps) ||
    original.apps.length !== 1 ||
    !Array.isArray(original.missingAppIds) ||
    original.missingAppIds.length ||
    !isRecord(original.apps[0]) ||
    original.apps[0].id !== id ||
    !Array.isArray(original.apps[0].toolSummaries)
  ) {
    throw new CodexManualBoundaryRefused('Existing effective native read policy is unavailable.')
  }
  const summaries = original.apps[0].toolSummaries
  if (
    READS.some(
      (name) =>
        !summaries.some((tool) => isRecord(tool) && tool.name === name && tool.isEnabled === true)
    )
  ) {
    throw new CodexManualBoundaryRefused('Existing effective native read policy is not enabled.')
  }
  const effectiveConfig = settings.config
  const tools = server.tools
  const entries = Object.values(tools)
  if (!entries.every(isRecord)) {
    throw new CodexManualBoundaryRefused('Native tool catalog is malformed.')
  }
  const identities = entries.map((tool) => ({ tool, ...nativeCallableName(tool) }))
  const reads = READS.map((name, index) => {
    const tool = tools[name]
    if (
      !isRecord(tool) ||
      tool.name !== name ||
      !effectiveReadEnabled(effectiveConfig, id, name) ||
      !nativeNotionArgumentsFit(tool.inputSchema, index ? { id: pageId } : {})
    ) {
      throw new CodexManualBoundaryRefused(
        'The selected native read is unavailable under existing policy.'
      )
    }
    const actual = nativeCallableName(tool)
    if (
      actual.connector !== id ||
      identities.some((entry) => entry.namespace === actual.namespace && entry.connector !== id) ||
      identities.filter(
        (entry) => entry.namespace === actual.namespace && entry.name === actual.name
      ).length !== 1
    ) {
      throw new CodexManualBoundaryRefused(
        'Native callable identity is ambiguous; no namespace fallback is allowed.'
      )
    }
    return `mcp__${actual.namespace}__${actual.name}`
  })
  const configuredApps = isRecord(settings.config.apps) ? settings.config.apps : {}
  const appPolicy: Record<string, unknown> = {
    ...Object.fromEntries(
      [...Object.keys(configuredApps), ...apps.data.filter(isRecord).map((app) => String(app.id))]
        .filter((key) => key !== '_default')
        .map((key) => [key, { enabled: false }])
    ),
    _default: { enabled: false }
  }
  const selectedConfig = isRecord(configuredApps[id]) ? configuredApps[id] : {}
  const configuredTools = isRecord(selectedConfig.tools) ? selectedConfig.tools : {}
  appPolicy[id] = {
    enabled: true,
    default_tools_enabled: false,
    tools: {
      ...Object.fromEntries(
        [
          ...Object.keys(configuredTools),
          ...entries
            .filter((tool) => nativeCallableName(tool).connector === id)
            .map((tool) => String(tool.name))
        ].map((name) => [name, { enabled: false }])
      ),
      ...Object.fromEntries(READS.map((name) => [name, { enabled: true }]))
    }
  }
  const servers = isRecord(settings.config.mcp_servers) ? settings.config.mcp_servers : {}
  if (Object.hasOwn(servers, 'codex_apps')) {
    throw new CodexManualBoundaryRefused(
      'A configured server shadows the host-owned native Apps registration.'
    )
  }
  return {
    policy: {
      pageId,
      connectorId: id,
      identity: reads[0],
      fetch: reads[1],
      accountDigest,
      catalogDigest: nativeCatalogDigest(server)
    },
    catalog,
    config: {
      apps: appPolicy,
      ...Object.fromEntries(
        Object.keys(servers).map((name) => [`mcp_servers.${name}.enabled`, false])
      )
    }
  }
}

export async function verifyManualNativePolicy(
  connection: Pick<CodexAppServerConnection, 'request'>,
  threadId: string,
  policy: ManualNativeToolPolicy
): Promise<void> {
  if ((await nativeAccountDigest(connection)) !== policy.accountDigest) {
    throw new CodexManualBoundaryRefused('Native account ownership changed.')
  }
  const apps = await connection.request('app/list', { threadId })
  if (!isRecord(apps) || !Array.isArray(apps.data) || apps.nextCursor) {
    throw new CodexManualBoundaryRefused('Thread-owned native Apps policy is unavailable.')
  }
  const enabled = apps.data.filter((app) => isRecord(app) && app.isEnabled === true)
  if (
    enabled.length !== 1 ||
    !isRecord(enabled[0]) ||
    enabled[0].id !== policy.connectorId ||
    policy.connectorId !== NATIVE_NOTION_APP_ID ||
    enabled[0].name !== 'Notion' ||
    typeof enabled[0].id !== 'string'
  ) {
    throw new CodexManualBoundaryRefused(
      'The effective native Apps surface exceeds the selected source.'
    )
  }
  const tools = await connection.request('app/read', {
    threadId,
    appIds: [enabled[0].id],
    includeTools: true
  })
  if (
    !isRecord(tools) ||
    !Array.isArray(tools.apps) ||
    tools.apps.length !== 1 ||
    !Array.isArray(tools.missingAppIds) ||
    tools.missingAppIds.length ||
    !isRecord(tools.apps[0]) ||
    tools.apps[0].id !== policy.connectorId ||
    !Array.isArray(tools.apps[0].toolSummaries)
  ) {
    throw new CodexManualBoundaryRefused('The effective native tool policy cannot be inspected.')
  }
  const permitted = tools.apps[0].toolSummaries.filter(
    (tool) => isRecord(tool) && tool.isEnabled === true
  )
  if (
    permitted.length !== READS.length ||
    READS.some((name) => !permitted.some((tool) => isRecord(tool) && tool.name === name))
  ) {
    throw new CodexManualBoundaryRefused(
      'Native tool policy did not enforce the fixed read allowlist.'
    )
  }
  const catalog = await connection.request('mcpServerStatus/list', {
    threadId,
    serverName: 'codex_apps',
    detail: 'toolsAndAuthOnly'
  })
  if (
    !isRecord(catalog) ||
    !Array.isArray(catalog.data) ||
    catalog.data.length !== 1 ||
    catalog.nextCursor ||
    !isRecord(catalog.data[0]) ||
    catalog.data[0].runtimeStatus !== 'connected' ||
    !isRecord(catalog.data[0].tools)
  ) {
    throw new CodexManualBoundaryRefused('The selected thread native catalog is unavailable.')
  }
  if (nativeCatalogDigest(catalog.data[0]) !== policy.catalogDigest) {
    throw new CodexManualBoundaryRefused('Native source catalog changed during acquisition.')
  }
  for (const [index, name] of READS.entries()) {
    const tool = catalog.data[0].tools[name]
    if (!isRecord(tool)) {
      throw new CodexManualBoundaryRefused('The selected native read disappeared.')
    }
    const actual = nativeCallableName(tool)
    if (`mcp__${actual.namespace}__${actual.name}` !== (index ? policy.fetch : policy.identity)) {
      throw new CodexManualBoundaryRefused('Native callable ownership changed during acquisition.')
    }
  }
}
