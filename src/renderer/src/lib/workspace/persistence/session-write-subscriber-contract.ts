import type { AppState } from '../../../store/types'
import type { WorkspaceSessionPatch } from '../../../../../shared/workspace-session/workspace-session-state-types'
import type { SessionRelevantField } from './workspace-session'
import type { WorkspaceSessionFieldEntries } from './workspace-session-acknowledged-entries'

export type WorkspaceSessionWrite = {
  patch: WorkspaceSessionPatch
  fields: readonly SessionRelevantField[]
}

export type PersistOutcome = Promise<void | { pendingFields?: readonly SessionRelevantField[] }>
export type PersistResult = void | PersistOutcome

export type SessionWriteSubscriberDeps = {
  store: {
    subscribe: (listener: (state: AppState) => void) => () => void
    getState: () => AppState
  }
  /** Accepted but not applied fields remain pending for the next store wake. */
  persist: (payload: WorkspaceSessionWrite) => PersistResult
  persistKeyed?: (
    fields: SessionRelevantField[],
    build: () => WorkspaceSessionFieldEntries | null
  ) => PersistOutcome | null
  onPersistError?: (error: unknown) => void
  debounceMs?: number
}
