import { afterEach, describe, expect, it, vi } from 'vitest'
import { DatabaseSync } from 'node:sqlite'
import { PmgFixedActionSchema, PMG_ACTION_REGISTRATION, PMG_OWNER } from '../../shared/automations/pmg-fixed-action'
import { deliverPmgDisposition, pmgReceiptStore, type PmgDelivery, type PmgDeliveryRuntime } from './pmg-native-delivery'
import { capturePmgOwnerReply, pmgMessageReadback, readPmgOwnerReply } from './pmg-owner-reply'
import { attachMutationReceiptStore } from '../runtime/orchestration/db/mutation-receipts/mutation-receipt-store'
import { migrateMutationReceiptCapacity } from '../runtime/orchestration/db/mutation-receipts/mutation-receipt-capacity'
import { hashCanonical } from '../runtime/rpc/orchestration/mutations/orchestration-mutation-receipt'
import type { OrchestrationDb } from '../runtime/orchestration/db/orchestration-db'
import type { MessageRow } from '../runtime/orchestration/db/orchestration-records'
import type { AutomationLaunchContext } from './dispatch/automation-launch-runner'
import type { OrchestrationSessionCaller } from '../runtime/orchestration/addressing/orchestration-caller-identity'

// Isolate unrelated agent launch imports (including the base's candidateBuildHash parse defect).
vi.mock('./dispatch/automation-launch-steps', () => ({
  dispatchStep: () => { throw new Error('agent dispatch is forbidden') },
  precheckStep: () => { throw new Error('precheck is forbidden') }
}))
import { runAutomationLaunch } from './dispatch/automation-launch-runner'
import { AutomationCreate, AutomationUpdateFields } from '../../shared/rpc-contract/automations/automation-params'

const RUN = 'a0123456-1234-4123-8123-123456789abc'
const OTHER = 'b0123456-1234-4123-8123-123456789abc'
const A = 'a'.repeat(64)
const B = 'b'.repeat(64)
const input: PmgDelivery = {
  action: {
    kind: 'pmg-intake-disposition/v1', manifestSha256: A, deliveryBindingSha256: B,
    expectedUid: 501, principal: 'rahul@vallor.ai', customerId: '3644c4604eb881a48d36c0492b431883', owner: PMG_OWNER
  },
  runId: RUN, runDigest: A, artifactDigest: B, disposition: 'no_change'
}
const databases: DatabaseSync[] = []
afterEach(() => { databases.splice(0).forEach((db) => db.close()) })

function fixture() {
  const sql = new DatabaseSync(':memory:')
  databases.push(sql)
  sql.exec(`CREATE TABLE mutation_receipts (
    caller_fingerprint TEXT, request_id TEXT, method TEXT, payload_hash TEXT,
    state TEXT, receipt TEXT, created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now')), PRIMARY KEY(caller_fingerprint, request_id));
    CREATE TABLE first_delivery(run_id TEXT PRIMARY KEY);`)
  migrateMutationReceiptCapacity(sql as never)
  class Receipts { db = sql }
  attachMutationReceiptStore(Receipts)
  const receipts = new Receipts() as unknown as OrchestrationDb
  let sender: ReturnType<PmgDeliveryRuntime['resolveSender']> = {
    actionId: 'pmg-intake-disposition/v1', runId: RUN, principal: 'rahul@vallor.ai',
    callerFingerprint: 'native-authenticated-test-caller', from: 'native-test-action'
  }
  let owns = true
  let effects = 0
  let mode: 'normal' | 'lost_ack' | 'pending' | 'absent' | 'failed' = 'normal'
  const runtime: PmgDeliveryRuntime = {
    receipts: pmgReceiptStore(receipts), resolveSender: () => sender, ownsRun: () => owns,
    claimFirstDelivery: (runId) => Number(sql.prepare('INSERT OR IGNORE INTO first_delivery VALUES (?)').run(runId).changes) === 1,
    hashSend: (params) => hashCanonical({ method: 'orchestration.send', params }),
    send: async ({ requestId, method, params }) => {
      const journal = sql.prepare('SELECT receipt FROM mutation_receipts WHERE method = ?').get('pmg.deliveryIntent/v1')
      expect(JSON.parse(String(journal?.receipt)).requestId).toBe(requestId)
      if (mode === 'absent') throw new Error('before native acceptance')
      const identity = { callerFingerprint: sender!.callerFingerprint, requestId, method, payloadHash: runtime.hashSend(params) }
      const begun = receipts.beginMutationReceipt(identity)
      expect(begun.disposition).toBe('started')
      effects++
      if (mode === 'pending') throw new Error('crash after effect')
      const receipt = mode === 'failed' ? { error: 'synthetic refusal' } : {
        message: { id: 'msg_synthetic', from_handle: params.from, to_handle: params.to, subject: params.subject, body: params.body }
      }
      receipts.completeMutationReceipt({ ...identity, receipt: JSON.stringify(receipt) })
      if (mode === 'lost_ack') throw new Error('lost transport response')
      return receipt
    }
  }
  return { runtime, receipts, sql, effects: () => effects,
    sender: (value: typeof sender) => { sender = value }, getSender: () => sender,
    owns: (value: boolean) => { owns = value }, mode: (value: typeof mode) => { mode = value } }
}

describe('PMG fixed action admission', () => {
  it('refuses public create/update instead of silently dropping the action into an agent record', () => {
    const legacy = { name: 'Legacy', prompt: 'Legacy prompt', agentId: 'claude', rrule: '0 * * * *', dtstart: 1 }
    expect(AutomationCreate.safeParse(legacy).success).toBe(true)
    expect(AutomationCreate.safeParse({ ...legacy, action: input.action }).success).toBe(false)
    expect(AutomationUpdateFields.safeParse({ name: 'Legacy' }).success).toBe(true)
    expect(AutomationUpdateFields.safeParse({ action: input.action }).success).toBe(false)
  })
  it('registers only an inactive exact action; schema rejects arbitrary commands and binding drift', () => {
    expect(PMG_ACTION_REGISTRATION.available).toBe(false)
    expect(PMG_ACTION_REGISTRATION.manifestSha256).toBeNull()
    expect(PmgFixedActionSchema.parse(input.action)).toEqual(input.action)
    for (const patch of [
      { kind: 'shell' }, { command: 'arbitrary' }, { argv: [] }, { expectedUid: 502 },
      { principal: 'other' }, { customerId: 'other' }, { manifestSha256: 'bad' },
      { owner: { ...PMG_OWNER, sessionId: OTHER } }, { owner: { ...PMG_OWNER, releaseItemUid: OTHER } }
    ]) expect(PmgFixedActionSchema.safeParse({ ...input.action, ...patch }).success).toBe(false)
  })

  it.each(['scheduled', 'manual', 'event'])('refuses %s without precheck, source, agent, or fallback', async (trigger) => {
    const transition = vi.fn((result) => ({ applied: true, run: Promise.resolve(result) }))
    const forbidden = vi.fn(() => { throw new Error('unexpected effect') })
    const ctx = {
      automation: { action: input.action, workspaceId: null, precheck: { command: 'forbidden', timeoutSeconds: 1 } },
      run: { trigger }, target: {}, transition, runPrecheck: forbidden, dispatcher: forbidden,
      isDispatching: () => true, watchRun: forbidden, markDispatchResult: forbidden
    } as unknown as AutomationLaunchContext
    expect(await runAutomationLaunch(ctx)).toMatchObject({ status: 'skipped_unavailable', error: expect.stringContaining('confinement') })
    expect(forbidden).not.toHaveBeenCalled()
  })

  it.each([undefined, null, {}, { kind: 'future' }])('refuses malformed/downgraded present action %j', async (action) => {
    const ctx = {
      automation: { action, workspaceId: null }, run: {}, target: {},
      transition: (result: unknown) => ({ applied: true, run: Promise.resolve(result) })
    } as unknown as AutomationLaunchContext
    expect(await runAutomationLaunch(ctx)).toMatchObject({ status: 'skipped_unavailable' })
  })
})

describe('durable original intent and replay fences', () => {
  it.each(['principal', 'action', 'run', 'missing'])(
    'refuses initial runtime sender with wrong %s before allocating intent', async (change) => {
      const f = fixture()
      if (change === 'principal') f.sender({ ...f.getSender()!, principal: 'other' } as never)
      if (change === 'action') f.sender({ ...f.getSender()!, actionId: 'other' } as never)
      if (change === 'run') f.sender({ ...f.getSender()!, runId: OTHER })
      if (change === 'missing') f.sender(null)
      expect(await deliverPmgDisposition(f.runtime, input, false)).toEqual({ state: 'hold', reason: 'authority' })
      expect(f.sql.prepare('SELECT count(*) AS n FROM mutation_receipts').get()?.n).toBe(0)
      expect(f.effects()).toBe(0)
    }
  )

  it.each(['before_uuid', 'lease_lost', 'caller_lost'])(
    'holds at the %s crash boundary and never executes on restart', async (boundary) => {
      const f = fixture()
      const checkpoint = f.runtime.receipts.checkpointPendingMutationReceipt
      f.runtime.receipts.checkpointPendingMutationReceipt = (identity) => {
        if (boundary === 'before_uuid') throw new Error('synthetic crash')
        const result = checkpoint(identity)
        if (boundary === 'lease_lost') f.owns(false)
        if (boundary === 'caller_lost') f.sender(null)
        return result
      }
      expect(await deliverPmgDisposition(f.runtime, input, false)).toMatchObject({ state: 'hold' })
      f.runtime.receipts.checkpointPendingMutationReceipt = checkpoint
      f.owns(true)
      for (let i = 0; i < 2; i++) expect(await deliverPmgDisposition({ ...f.runtime }, input, false)).toMatchObject({ state: 'hold' })
      expect(f.effects()).toBe(0)
    }
  )
  it('persists UUID before one fake effect and replays completed receipts after repeated wakes/restarts', async () => {
    const f = fixture()
    expect(await deliverPmgDisposition(f.runtime, input, false)).toEqual({ state: 'accepted', messageId: 'msg_synthetic', ownerAcknowledged: false })
    for (let i = 0; i < 4; i++) expect(await deliverPmgDisposition({ ...f.runtime }, input, i % 2 === 0)).toMatchObject({ state: 'accepted', ownerAcknowledged: false })
    expect(f.effects()).toBe(1)
    const body = JSON.stringify(input)
    expect(body.length).toBeLessThan(2048)
    expect(body).not.toMatch(/token|credential|query|sourceText|emailBody/)
  })

  it.each(['lost_ack', 'pending', 'absent', 'failed'] as const)('holds unknown %s without a replacement send', async (mode) => {
    const f = fixture(); f.mode(mode)
    expect(await deliverPmgDisposition(f.runtime, input, false)).toMatchObject({ state: 'hold' })
    for (let i = 0; i < 3; i++) expect(await deliverPmgDisposition({ ...f.runtime }, input, true)).toMatchObject({ state: mode === 'lost_ack' ? 'accepted' : 'hold' })
    expect(f.effects()).toBe(mode === 'absent' ? 0 : 1)
  })

  it.each(['authority', 'caller', 'sender', 'run', 'manifest', 'binding', 'uid', 'context', 'action'])(
    'refuses changed %s on recovery', async (change) => {
      const f = fixture(); await deliverPmgDisposition(f.runtime, input, false)
      const next = structuredClone(input)
      if (change === 'authority') f.sender(null)
      if (change === 'caller') f.sender({ ...f.getSender()!, callerFingerprint: 'other' })
      if (change === 'sender') f.sender({ ...f.getSender()!, from: 'other' })
      if (change === 'run') f.owns(false)
      if (change === 'manifest') next.action.manifestSha256 = B
      if (change === 'binding') next.action.deliveryBindingSha256 = A
      if (change === 'uid') (next.action as { expectedUid: number }).expectedUid = 502
      if (change === 'context') next.action.owner = { ...PMG_OWNER, releaseItemUid: OTHER } as never
      if (change === 'action') (next.action as { kind: string }).kind = 'arbitrary'
      expect(await deliverPmgDisposition(f.runtime, next, true)).toMatchObject({ state: 'hold' })
      expect(f.effects()).toBe(1)
    }
  )

  it.each(['lost_uuid', 'lost_intent', 'pruned_receipt', 'mismatched_receipt', 'pending_intent'])(
    'holds %s without minting a new original request', async (boundary) => {
      const f = fixture(); await deliverPmgDisposition(f.runtime, input, false)
      if (boundary === 'lost_uuid') f.sql.exec("UPDATE mutation_receipts SET receipt = '{}' WHERE method = 'pmg.deliveryIntent/v1'")
      if (boundary === 'lost_intent') f.sql.exec("DELETE FROM mutation_receipts WHERE method = 'pmg.deliveryIntent/v1'")
      if (boundary === 'pruned_receipt') f.sql.exec("DELETE FROM mutation_receipts WHERE method = 'orchestration.send'")
      if (boundary === 'mismatched_receipt') f.sql.exec("UPDATE mutation_receipts SET payload_hash = 'wrong' WHERE method = 'orchestration.send'")
      if (boundary === 'pending_intent') f.sql.exec("UPDATE mutation_receipts SET receipt = NULL WHERE method = 'pmg.deliveryIntent/v1'")
      for (const recovery of [true, false]) expect(await deliverPmgDisposition(f.runtime, input, recovery)).toMatchObject({ state: 'hold' })
      expect(f.effects()).toBe(1)
    }
  )

  it('holds stale/in-progress runs before the fake effect and prevents concurrent wakes', async () => {
    const f = fixture(); f.owns(false)
    expect(await deliverPmgDisposition(f.runtime, input, false)).toMatchObject({ state: 'hold' })
    expect(f.effects()).toBe(0)
    f.owns(true)
    await Promise.all([deliverPmgDisposition(f.runtime, input, false), deliverPmgDisposition(f.runtime, input, false)])
    expect(f.effects()).toBe(1)
  })
})

async function replyFixture() {
  const f = fixture()
  await deliverPmgDisposition(f.runtime, input, false)
  const original = { id: 'msg_synthetic', from_handle: f.getSender()!.from,
    to_handle: `orca_session_id:${PMG_OWNER.sessionId}`, subject: 'PMG intake disposition', body: JSON.stringify(input) } as MessageRow
  const caller = { sessionId: PMG_OWNER.sessionId, orcaSessionId: PMG_OWNER.sessionId } as OrchestrationSessionCaller
  const ack = { version: 1, action: input.action.kind, releaseItemUid: PMG_OWNER.releaseItemUid,
    runId: RUN, runDigest: A, artifactDigest: B, deliveryBindingSha256: B, acceptedMessageId: original.id, outcome: 'acknowledged' }
  const reply = { id: 'msg_reply', from_handle: `orca_session_id:${PMG_OWNER.sessionId}`, to_handle: original.from_handle, reply_to: original.id,
    body: JSON.stringify(ack), answer_sender_snapshot: capturePmgOwnerReply(original, caller, PMG_OWNER.botId) } as MessageRow
  const rows = new Map([[original.id, original], [reply.id, reply]])
  f.receipts.getMessageById = (id) => rows.get(id)
  const read = () => readPmgOwnerReply({ db: pmgMessageReadback(f.receipts), runtime: f.runtime,
    delivery: input, acceptedMessageId: original.id, replyMessageId: reply.id })
  return { ...f, original, caller, ack, reply, rows, read }
}

describe('authenticated exact-owner linked reply projection', () => {
  it('checks the wrong same-bot session first and never substitutes it for the selected owner', async () => {
    const f = await replyFixture()
    expect(capturePmgOwnerReply(f.original, { ...f.caller, sessionId: OTHER, orcaSessionId: OTHER } as OrchestrationSessionCaller, PMG_OWNER.botId)).toBeUndefined()
    expect(capturePmgOwnerReply(f.original, f.caller, 'other-bot')).toBeUndefined()
    expect(capturePmgOwnerReply(f.original, undefined, PMG_OWNER.botId)).toBeUndefined()
    expect(f.read()).toEqual({ state: 'acknowledged', replyMessageId: 'msg_reply' })
    expect(f.effects()).toBe(1)
  })

  it.each(['replyTo', 'session', 'unverified', 'negative_unverified', 'run', 'artifact', 'binding', 'release', 'message', 'absent', 'failed_read', 'source', 'sender', 'caller', 'pruned_send'])(
    'holds %s evidence', async (change) => {
      const f = await replyFixture()
      if (change === 'replyTo') f.reply.reply_to = 'other'
      if (change === 'session') f.reply.answer_sender_snapshot = f.reply.answer_sender_snapshot!.replaceAll(PMG_OWNER.sessionId, OTHER)
      if (change === 'unverified' || change === 'negative_unverified') f.reply.answer_sender_snapshot = null
      if (change === 'negative_unverified') f.ack.outcome = 'rejected'
      if (change === 'run') f.ack.runId = OTHER
      if (change === 'artifact') f.ack.artifactDigest = A
      if (change === 'binding') f.ack.deliveryBindingSha256 = A
      if (change === 'release') (f.ack as { releaseItemUid: string }).releaseItemUid = OTHER
      if (change === 'message') f.ack.acceptedMessageId = 'other'
      if (change === 'absent') f.rows.delete(f.reply.id)
      if (change === 'failed_read') f.rows.get = () => { throw new Error('private source') }
      if (change === 'source') (f.ack as Record<string, unknown>).source = 'private source'
      if (change === 'sender') f.sender({ ...f.getSender()!, from: 'other' })
      if (change === 'caller') f.sender({ ...f.getSender()!, callerFingerprint: 'other' })
      if (change === 'pruned_send') f.sql.exec("DELETE FROM mutation_receipts WHERE method = 'orchestration.send'")
      f.reply.body = JSON.stringify(f.ack)
      expect(f.read()).toEqual({ state: 'hold' })
      expect(f.effects()).toBe(1)
    }
  )

  it('projects verified rejection and a late exact reply without any mutation or raw snapshot', async () => {
    const f = await replyFixture()
    f.ack.outcome = 'rejected'; f.reply.body = JSON.stringify(f.ack)
    expect(f.read()).toEqual({ state: 'rejected', replyMessageId: 'msg_reply' })
    f.ack.outcome = 'acknowledged'; f.reply.body = JSON.stringify(f.ack)
    expect(f.read()).toEqual({ state: 'acknowledged', replyMessageId: 'msg_reply' })
    expect(f.read()).toEqual({ state: 'acknowledged', replyMessageId: 'msg_reply' })
    expect(f.rows.size).toBe(2)
    expect(f.effects()).toBe(1)
  })
})
