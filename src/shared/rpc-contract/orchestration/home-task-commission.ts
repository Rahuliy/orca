import { z } from 'zod'
import { lazyZodSchema } from '../../schema/lazy-zod-schema'

export const HomeTaskCommission = lazyZodSchema(() =>
  z.object({
    request: z.string().min(1),
    key: z.string().min(1).max(512),
    target: z.string().min(1).max(2048)
  })
)

export type HomeTaskCommissionInput = z.infer<typeof HomeTaskCommission>

export const HomeTaskSelection = lazyZodSchema(() => HomeTaskCommission.omit({ request: true }))

export const AdmittedHomeTaskSelection = lazyZodSchema(() =>
  HomeTaskSelection.extend({
    recipientSessionId: z.string().min(1),
    recipientMailbox: z.string().min(1),
    recipientRunId: z.string().min(1).nullable(),
    sourceSessionId: z.string().min(1),
    sourceItemId: z.string().min(1)
  })
)

export type AdmittedHomeTaskSelectionInput = z.infer<typeof AdmittedHomeTaskSelection>
