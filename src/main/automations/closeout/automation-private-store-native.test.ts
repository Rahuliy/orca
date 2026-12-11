import { afterEach, expect, it, vi } from 'vitest'
import { nativeCloseoutFixture, C } from './automation-native-closeout.test-fixture'
// Load browser-owned modules through Vite without including browser aliases in Node's type program.
const { hydrateNativeChatComposerDraftCustody } = await vi.importActual<{
  hydrateNativeChatComposerDraftCustody(): Promise<void>
}>('../../../renderer/src/components/native-chat/drafts/native-chat-composer-draft-load')
type SavedDraft = { text: string; images: []; savedAt: number }
type PrivateStore = {
  drafts: Map<string, SavedDraft>
  loadAll(): Promise<ReadonlyMap<string, unknown>>
}
const { createMemoryNativeChatComposerDraftStorage, setNativeChatComposerDraftStorageForTests } =
  await vi.importActual<{
    createMemoryNativeChatComposerDraftStorage(): PrivateStore
    setNativeChatComposerDraftStorageForTests(storage: PrivateStore | null): void
  }>('../../../renderer/src/components/native-chat/drafts/native-chat-composer-draft-storage')
const { records } = await vi.importActual<{ records: Map<string, { text: string }> }>(
  '../../../renderer/src/components/native-chat/drafts/native-chat-composer-draft-memory'
)
const { structuredAgentSessionDraftScopeKey } = await vi.importActual<{
  structuredAgentSessionDraftScopeKey(id: string): string
}>('../../../renderer/src/components/native-chat/drafts/native-chat-draft-scope')
const { clearNativeChatComposerDraftsForTests } = await vi.importActual<{
  clearNativeChatComposerDraftsForTests(): void
}>('../../../renderer/src/components/native-chat/drafts/native-chat-draft-reset')

afterEach(() => {
  clearNativeChatComposerDraftsForTests()
  setNativeChatComposerDraftStorageForTests(null)
})

function privateStore() {
  const scope = structuredAgentSessionDraftScopeKey(C)
  const storage = createMemoryNativeChatComposerDraftStorage()
  storage.drafts.set(scope, { text: 'Private persisted continuation', images: [], savedAt: 1 })
  const read = vi
    .spyOn(storage, 'loadAll')
    .mockRejectedValueOnce(new Error('IndexedDB read unavailable'))
  setNativeChatComposerDraftStorageForTests(storage)
  return { scope, storage, read }
}

it('refuses prepare after the actual private loader fails and preserves the draft on a same-document retry', async () => {
  const rig = await nativeCloseoutFixture()
  const { scope, storage, read } = privateStore()
  rig.usePrivateDraftStore(hydrateNativeChatComposerDraftCustody, () => !!records.get(scope)?.text)
  await rig.receipt()
  await rig.finish()
  await rig.finalize()
  expect(rig.current().closeout?.state).not.toBe('closed')
  expect(rig.stop).toHaveBeenCalledTimes(0)
  expect(records.has(scope)).toBe(false)
  expect(storage.drafts.get(scope)?.text).toBe('Private persisted continuation')
  await hydrateNativeChatComposerDraftCustody()
  expect(read).toHaveBeenCalledTimes(2)
  expect(records.get(scope)?.text).toBe('Private persisted continuation')
  await rig.finalize()
  expect(rig.stop).toHaveBeenCalledTimes(0)
})

it('does not mark a failed private-store reconciliation complete and reopens without discarding persisted text', async () => {
  const rig = await nativeCloseoutFixture()
  await rig.receipt()
  await rig.finish()
  await rig.finalize()
  expect(rig.current().closeout?.state).toBe('closed')
  const { scope, storage, read } = privateStore()
  rig.usePrivateDraftStore(hydrateNativeChatComposerDraftCustody, () => !!records.get(scope)?.text)
  rig.owner.reconcileDesktop(1, 'document-1')
  await vi.waitFor(() => expect(rig.host.getSessionTabId(C)).not.toBeNull())
  expect(rig.current().closeout?.state).not.toBe('closed')
  expect(storage.drafts.get(scope)?.text).toBe('Private persisted continuation')
  await hydrateNativeChatComposerDraftCustody()
  rig.owner.reconcileDesktop(1, 'document-1')
  expect(read).toHaveBeenCalledTimes(2)
  expect(records.get(scope)?.text).toBe('Private persisted continuation')
  expect(rig.stop).toHaveBeenCalledTimes(1)
})

it('joins an in-flight strict retry instead of reading and applying a second stale private snapshot', async () => {
  const { scope, storage, read } = privateStore()
  await expect(hydrateNativeChatComposerDraftCustody()).rejects.toThrow('not been read')
  const pending = Promise.withResolvers<ReadonlyMap<string, unknown>>()
  read.mockImplementationOnce(() => pending.promise)
  const first = hydrateNativeChatComposerDraftCustody()
  const second = hydrateNativeChatComposerDraftCustody()
  expect(read).toHaveBeenCalledTimes(2)
  pending.resolve(new Map(storage.drafts))
  await Promise.all([first, second])
  expect(records.get(scope)?.text).toBe('Private persisted continuation')
})
