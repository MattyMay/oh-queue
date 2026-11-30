import { useQueryClient } from '@tanstack/vue-query'
import { inject, toValue, watchEffect, type MaybeRefOrGetter } from 'vue'

import {
  getListEntriesQueryKey,
  getReadQueueQueryKey,
} from '@/api/generated/endpoints'
import { openStreamKey } from '@/api/streams'

/**
 * Read a queue and its entries again each time the queue signals a
 * change. The queue's links can change with its entries.
 *
 * It watches the queue while the calling component is mounted, and watches
 * the new queue when `queueId` changes.
 *
 * @param queueId The queue to watch.
 */
export function useQueueChanges(queueId: MaybeRefOrGetter<number>): void {
  const openStream = inject(openStreamKey)

  if (openStream === undefined) {
    throw new Error(
      'No openStream provided. Call app.provide(openStreamKey, ...) first.',
    )
  }

  const queryClient = useQueryClient()

  watchEffect((onCleanup) => {
    const id = toValue(queueId)

    const close = openStream(`/api/v1/queues/${id}/changes`, () => {
      void queryClient.invalidateQueries({
        queryKey: getListEntriesQueryKey(id),
      })
      void queryClient.invalidateQueries({ queryKey: getReadQueueQueryKey(id) })
    })

    onCleanup(close)
  })
}
