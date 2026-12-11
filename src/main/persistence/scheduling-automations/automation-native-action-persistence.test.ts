import { describe, expect, it, vi } from 'vitest'
import type {
  Automation,
  AutomationCreateInput,
  AutomationUpdateInput
} from '../../../shared/automations/automation-definition'
import type { PersistedState } from '../../../shared/orca-profiles/persisted-state-types'
import { PMG_OWNER } from '../../../shared/automations/pmg-fixed-action'

// Local persistence admission does not exercise managed SSH migration journals or their host IO.
vi.mock('../../automations/ownership/orcad-fenced-automation', () => ({
  refuseManagedOrcadHost: () => {}
}))

import {
  createAutomation,
  type AutomationDefinitionOperations
} from './automation-definition-operations'
import { mergeAutomationUpdate, updateAutomation } from './automation-definition-update'

const action = {
  kind: 'pmg-intake-disposition/v1',
  manifestSha256: 'a'.repeat(64),
  deliveryBindingSha256: 'b'.repeat(64),
  expectedUid: 501,
  principal: 'rahul@vallor.ai',
  customerId: '3644c4604eb881a48d36c0492b431883',
  owner: PMG_OWNER
}
const variants = [null, undefined, {}, { kind: 'unregistered' }, action]
const ordinary: AutomationCreateInput = {
  name: 'Ordinary automation',
  prompt: 'Ordinary prompt',
  agentId: 'claude',
  projectId: 'repo-local',
  workspaceMode: 'existing',
  timezone: 'UTC',
  rrule: '0 * * * *',
  dtstart: 1,
  enabled: false
}

function fixture() {
  const state = {
    schemaVersion: 1,
    repos: [{ id: 'repo-local', path: '/synthetic/repo', displayName: 'Local', addedAt: 1 }],
    automations: [],
    automationRuns: [],
    projectHostSetups: [],
    projectGroups: [],
    folderWorkspaces: [],
    sshTargets: [],
    worktreeMeta: {}
  } as unknown as PersistedState
  const operations: AutomationDefinitionOperations = {
    state,
    storageAuthority: 'desktop',
    flush: vi.fn(),
    recordCreated: vi.fn()
  }
  return { state, operations }
}

function forbidProjection(operations: AutomationDefinitionOperations) {
  return {
    ...operations,
    get state(): PersistedState {
      throw new Error('State/projection must not be read for a refused action')
    }
  }
}

describe('native persistence action admission', () => {
  it.each(variants)('refuses create with present action %j before state access or mutation', (value) => {
    const { state, operations } = fixture()
    const before = structuredClone(state)
    const input = { ...ordinary, action: value }
    expect(() => createAutomation(forbidProjection(operations), input)).toThrow('PMG HOLD: fixed action authoring')
    expect(state).toEqual(before)
    expect(operations.flush).not.toHaveBeenCalled()
    expect(operations.recordCreated).not.toHaveBeenCalled()
  })

  it.each(variants)('refuses ordinary-row conversion through updates.action %j before projection', (value) => {
    const { state, operations } = fixture()
    const current = createAutomation(operations, ordinary, { id: 'ordinary-row' })
    const stored = state.automations[0]
    vi.mocked(operations.flush).mockClear()
    vi.mocked(operations.recordCreated).mockClear()
    const before = structuredClone(state)
    const updates = { name: 'Must not be written', action: value }
    expect(() => mergeAutomationUpdate(forbidProjection(operations), current, updates)).toThrow('PMG HOLD: fixed action authoring')
    expect(() => updateAutomation(operations, current.id, updates)).toThrow('PMG HOLD: fixed action authoring')
    expect(state).toEqual(before)
    expect(state.automations[0]).toBe(stored)
    expect(operations.flush).not.toHaveBeenCalled()
    expect(operations.recordCreated).not.toHaveBeenCalled()
  })

  it.each(variants)('refuses edits to a row with present action %j before projection', (value) => {
    const { state, operations } = fixture()
    const ordinaryRow = createAutomation(operations, ordinary, { id: 'action-row' })
    const current = { ...ordinaryRow, action: value } as unknown as Automation
    state.automations = [current]
    vi.mocked(operations.flush).mockClear()
    vi.mocked(operations.recordCreated).mockClear()
    const before = structuredClone(state)
    expect(() => mergeAutomationUpdate(forbidProjection(operations), current, { name: 'Must not be written' })).toThrow('PMG HOLD: fixed actions cannot be edited')
    expect(() => updateAutomation(operations, current.id, { name: 'Must not be written' })).toThrow('PMG HOLD: fixed actions cannot be edited')
    expect(state).toEqual(before)
    expect(state.automations[0]).toBe(current)
    expect(operations.flush).not.toHaveBeenCalled()
    expect(operations.recordCreated).not.toHaveBeenCalled()
  })

  it('keeps omitted-action ordinary create, pure merge and persisted update behavior', () => {
    const { state, operations } = fixture()
    const created = createAutomation(operations, ordinary, { id: 'ordinary-row' })
    const stored = state.automations[0]
    expect(created).toMatchObject({ id: 'ordinary-row', prompt: 'Ordinary prompt', agentId: 'claude', enabled: false })
    expect(Object.hasOwn(created, 'action')).toBe(false)
    expect(state.automations).toEqual([expect.objectContaining({ id: 'ordinary-row', name: 'Ordinary automation', prompt: 'Ordinary prompt' })])
    expect(operations.flush).toHaveBeenCalledTimes(1)
    expect(operations.recordCreated).toHaveBeenCalledTimes(1)
    const updates: AutomationUpdateInput = { name: 'Renamed', prompt: 'Edited prompt' }
    const merged = mergeAutomationUpdate(operations, created, updates)
    expect(merged).toMatchObject({ name: 'Renamed', prompt: 'Edited prompt', agentId: 'claude' })
    expect(state.automations[0]).toBe(stored)
    expect(operations.flush).toHaveBeenCalledTimes(1)
    const updated = updateAutomation(operations, created.id, updates)
    expect(updated).toMatchObject({ name: 'Renamed', prompt: 'Edited prompt', agentId: 'claude' })
    expect(Object.hasOwn(updated, 'action')).toBe(false)
    expect(state.automations).toEqual([expect.objectContaining({ id: 'ordinary-row', name: 'Renamed', prompt: 'Edited prompt' })])
    expect(operations.flush).toHaveBeenCalledTimes(2)
    expect(operations.recordCreated).toHaveBeenCalledTimes(1)
  })
})
