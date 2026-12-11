import type { RuntimeClient } from '../../runtime/client'
import { RuntimeClientError, type RuntimeCallOptions } from '../../runtime/connection/types'
import { getOptionalStringFlag, getRequiredStringFlag } from '../../arguments/flags'
import { ORCHESTRATION_HOME_TASK_ADMISSION_RUNTIME_CAPABILITY } from '../../../shared/orchestration/orchestration-runtime-capabilities'
import { callOrchestrationMutation } from './mutation-request'

function requireHomeCapability(capabilities: readonly unknown[]): void {
  if (!capabilities.includes(ORCHESTRATION_HOME_TASK_ADMISSION_RUNTIME_CAPABILITY)) {
    throw new RuntimeClientError(
      'unsupported_capability',
      'This Orca has no native keyed Home admission; no commission was sent or started.'
    )
  }
}

export async function callHomeCommissionMutation<TResult>(
  client: RuntimeClient,
  flags: Map<string, string | boolean>,
  method: string,
  params: Record<string, unknown>,
  options?: RuntimeCallOptions,
  retryBudgetMs = 0
) {
  if (!['home-request', 'home-key', 'home-target'].some((flag) => flags.has(flag))) {
    return callOrchestrationMutation<TResult>(client, flags, method, params, options, retryBudgetMs)
  }
  const key = getRequiredStringFlag(flags, 'home-key')
  const target = getRequiredStringFlag(flags, 'home-target')
  const request = getOptionalStringFlag(flags, 'home-request')
  const selection = method === 'orchestration.send'
  if (selection ? request !== undefined : !request) {
    throw new RuntimeClientError(
      'invalid_argument',
      selection
        ? 'A source handoff selects --home-key and --home-target; it does not supply --home-request.'
        : 'Keyed Home task-create and worker-start require --home-request, --home-key and --home-target.'
    )
  }
  const boundParams = {
    ...params,
    ...(selection
      ? { homeSelection: { key, target } }
      : { homeCommission: { request, key, target } })
  }
  const probe = await client.ensureOrchestrationContractCompatible()
  requireHomeCapability(probe.capabilities)
  return callOrchestrationMutation<TResult>(
    client,
    flags,
    method,
    boundParams,
    {
      ...options,
      preflightRuntimeId: probe.runtimeId,
      requestSelection: {
        paramsForStatus: (status: unknown) => {
          const capabilities =
            typeof status === 'object' &&
            status !== null &&
            'capabilities' in status &&
            Array.isArray(status.capabilities)
              ? status.capabilities
              : []
          requireHomeCapability(capabilities)
          options?.requestSelection?.paramsForStatus(status)
          return boundParams
        }
      }
    },
    retryBudgetMs
  )
}
