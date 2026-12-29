import * as z from 'zod'
import { lazyZodSchema } from '../../schema/lazy-zod-schema'

export const AutomationCompletionReceiptParam = lazyZodSchema(() => {
  const text = z.string().trim().min(1).max(8_000)
  return z
    .strictObject({
      schemaVersion: z.literal(1),
      receiptId: text,
      jobKey: text,
      kind: z.enum(['completion', 'delivered']),
      outcome: z.enum(['success', 'no-work', 'failed']),
      completedAt: z.number().int().nonnegative(),
      summary: text,
      openWork: z.array(z.strictObject({ summary: text, owner: text })).max(100),
      sources: z.array(text).max(100),
      evidence: z
        .array(z.strictObject({ uri: text, messageId: text.optional() }))
        .min(1)
        .max(100),
      artifacts: z
        .array(
          z.strictObject({
            uri: text,
            sha256: z.string().regex(/^[a-f0-9]{64}$/),
            size: z.number().int().nonnegative()
          })
        )
        .max(100),
      recovery: text
    })
    .refine(
      (receipt) =>
        receipt.kind !== 'delivered' || receipt.evidence.some((entry) => entry.messageId),
      { message: 'A delivery receipt requires a delivered message ID.' }
    )
})

export const AutomationStoredResultParam = lazyZodSchema(() =>
  z.strictObject({
    schemaVersion: z.literal(1),
    binding: z.record(z.string(), z.unknown()),
    receipt: AutomationCompletionReceiptParam
  })
)

export const AutomationReceiptRegistrationParam = lazyZodSchema(() => {
  const spawnToken = z.string().min(1).max(512)
  return z.union([
    z.strictObject({ context: z.literal(true), spawnToken }),
    z.strictObject({
      receipt: AutomationCompletionReceiptParam,
      resultFile: z.string().min(1).max(8_000).optional(),
      spawnToken
    })
  ])
})
