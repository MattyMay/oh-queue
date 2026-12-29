import {
  useQueryClient,
  type Query,
  type QueryClient,
} from '@tanstack/vue-query'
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
 * A query's key starts with the key of the resource it is under, so the key of
 * the queue finds its entries too. Each query is read on its own, so that a
 * slow one does not delay the others.
 *
 * @param queryClient The client that holds the queries.
 * @param queueId The queue.
 * @returns A promise that settles when the active queries have been read.
 */
export async function readQueueAgain(
  queryClient: QueryClient,
  queueId: number,
): Promise<void> {
  const queries = queryClient
    .getQueryCache()
    .findAll({ queryKey: getReadQueueQueryKey(queueId) })

  await Promise.all(queries.map((query) => readAgain(queryClient, query)))
}

/**
 * Read one query again, so that its data is not older than this call.
 *
 * TanStack Query does not start a new read of a query while its first read
 * runs. The answer to that read can be older than this call, so the query is
 * read again after it.
 *
 * @param queryClient The client that holds the query.
 * @param query The query.
 * @returns A promise that settles when the query, if active, has been read.
 */
async function readAgain(
  queryClient: QueryClient,
  query: Query,
): Promise<void> {
  const filters = { queryKey: query.queryKey, exact: true }

  const isFirstRead =
    query.state.status === 'pending' && query.state.fetchStatus === 'fetching'

  await queryClient.invalidateQueries(filters)

  if (isFirstRead) {
    await queryClient.invalidateQueries(filters, { cancelRefetch: false })
  }
}
