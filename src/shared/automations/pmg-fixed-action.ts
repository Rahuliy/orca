import * as z from 'zod'
import { lazyZodSchema } from '../schema/lazy-zod-schema'

export const PMG_ACTION_ID = 'pmg-intake-disposition/v1'
export const PMG_ACTION_CAPABILITY = 'automations.pmg-intake-disposition.v1'
export const PMG_OWNER = Object.freeze({
  botId: '5a138cac-6e2f-43f3-97e0-fa4db9326670',
  sessionId: '1afc47d0-d873-440e-917b-8aa85f788f41',
  releaseItemUid: '1cb796b2-4440-40e6-ab04-3148a49bc2fb'
})

export const PmgFixedActionSchema = lazyZodSchema(() =>
  z.strictObject({
    kind: z.literal(PMG_ACTION_ID),
    manifestSha256: z.string().regex(/^[a-f0-9]{64}$/),
    deliveryBindingSha256: z.string().regex(/^[a-f0-9]{64}$/),
    expectedUid: z.literal(501),
    principal: z.literal('rahul@vallor.ai'),
    customerId: z.literal('3644c4604eb881a48d36c0492b431883'),
    owner: z.strictObject({
      botId: z.literal(PMG_OWNER.botId),
      sessionId: z.literal(PMG_OWNER.sessionId),
      releaseItemUid: z.literal(PMG_OWNER.releaseItemUid)
    })
  })
)

export type PmgFixedAction = z.infer<typeof PmgFixedActionSchema>

// No reviewed executable manifest, delegated sender or enforced host policy is installed.
export const PMG_ACTION_REGISTRATION = Object.freeze({
  id: PMG_ACTION_ID,
  capability: PMG_ACTION_CAPABILITY,
  manifestSha256: null,
  enforcement: 'unsupported',
  available: false
} as const)

export function pmgActionRefusal(action: unknown): string {
  if (!PmgFixedActionSchema.safeParse(action).success) {
    return 'PMG HOLD: invalid fixed action binding.'
  }
  return 'PMG HOLD: no qualified filesystem, IPC, egress and credential confinement policy or unattended sender authority; source transport is disabled.'
}
