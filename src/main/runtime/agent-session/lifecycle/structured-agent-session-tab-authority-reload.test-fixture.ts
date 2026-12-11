import { createStore, closeTestStores } from '../../../persistence/persistence-test-harness'
import { closeTestJournalHostDatabases } from '../../../native-chat/agent-session-journal/store-lifecycle/journal-host-database-test-support'
import { chatTabCommandsSettled } from '../../terminal/layout/session-layout-apply.test-fixture'
import { stopStructuredAgentSessionRuntime } from '../installation/structured-agent-session-runtime'
import {
  AuthorityRuntime,
  openAuthorityRuntime,
  launchContinuationsSettled,
  type AuthorityRig
} from './structured-agent-session-tab-authority.test-support'

export async function physicalReload(rig: AuthorityRig, options: { restore?: false } = {}) {
  await chatTabCommandsSettled()
  await launchContinuationsSettled()
  await stopStructuredAgentSessionRuntime()
  rig.profile.flushOrThrow()
  await closeTestStores()
  await closeTestJournalHostDatabases()
  const profile = createStore()
  const fresh = await openAuthorityRuntime({ ...rig, profile }, new AuthorityRuntime(profile))
  if (options.restore !== false) {
    await fresh.runtime.restoreStructuredAgentSessionTabs()
  }
  await chatTabCommandsSettled()
  return fresh
}
