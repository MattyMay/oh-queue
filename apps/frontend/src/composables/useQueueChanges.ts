import { useQueryClient, type QueryClient } from '@tanstack/vue-query'
import { inject, toValue, watchEffect, type MaybeRefOrGetter } from 'vue'

import { getReadQueueQueryKey } from '@/api/generated/endpoints'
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
      void readQueueAgain(queryClient, id)
    })

    onCleanup(close)
  })
}

/**
 * Read a queue again, with every query under it, such as its entries.
 *
 * A query's key starts with the key of the resource it is under, and an
 * invalidation matches every key that starts with the one it gets. So one
 * invalidation of the queue reaches its entries too. A second one for the
 * entries would cancel the read that the first one started, and read again.
 *
 * @param queryClient The client that holds the queries.
 * @param queueId The queue.
 * @returns A promise that settles when the active queries have been read.
 */
export function readQueueAgain(
  queryClient: QueryClient,
  queueId: number,
): Promise<void> {
  return queryClient.invalidateQueries({
    queryKey: getReadQueueQueryKey(queueId),
  })
}
