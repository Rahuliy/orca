// @vitest-environment happy-dom

import { afterEach, expect, it, vi } from 'vitest'
import { useAppStore } from '@/store/index'
import { makeStructuredChatTab, makeTabGroup } from '@/store/slices/tabs/tab-group.test-fixture'
import { createSessionWriteSubscriber } from './session-write-subscriber'
import type { WorkspaceSessionPatch } from '../../../../../shared/workspace-session/workspace-session-state-types'

afterEach(() => useAppStore.setState(useAppStore.getInitialState(), true))

it('acknowledges removal after the older in-flight layout write, preserving unrelated tabs', async () => {
  useAppStore.setState(useAppStore.getInitialState(), true)
  const target = makeStructuredChatTab({
    id: 'target-view',
    entityId: 'target-session',
    worktreeId: 'folder:f'
  })
  const home = makeStructuredChatTab({
    id: 'home-view',
    entityId: 'home-session',
    worktreeId: 'folder:f'
  })
  useAppStore.setState({
    workspaceSessionReady: true,
    hydrationSucceeded: true,
    unifiedTabsByWorktree: { 'folder:f': [target, home] },
    groupsByWorktree: {
      'folder:f': [
        makeTabGroup({
          id: 'g',
          worktreeId: 'folder:f',
          tabOrder: ['target-view', 'home-view'],
          activeTabId: 'home-view'
        })
      ]
    }
  })
  const first = Promise.withResolvers<void>(),
    second = Promise.withResolvers<void>()
  const patches: WorkspaceSessionPatch[] = []
  const writer = createSessionWriteSubscriber({
    store: useAppStore,
    persist: ({ patch }) => {
      patches.push(patch)
      return patches.length === 1 ? first.promise : second.promise
    }
  })
  try {
    const older = writer.flush()
    await vi.waitFor(() => expect(patches).toHaveLength(1))
    useAppStore.setState({ unifiedTabsByWorktree: { 'folder:f': [home] } })
    let acknowledged = false
    const barrier = writer.flush().then((accepted) => {
      acknowledged = accepted
      return accepted
    })
    expect(acknowledged).toBe(false)
    first.resolve()
    await older
    await vi.waitFor(() => expect(patches).toHaveLength(2))
    expect(acknowledged).toBe(false)
    expect(patches[1].unifiedTabs?.['folder:f']?.map((tab) => tab.id)).toEqual(['home-view'])
    second.resolve()
    expect(await barrier).toBe(true)
  } finally {
    first.resolve()
    second.resolve()
    writer()
  }
})
