import type { InjectionKey } from 'vue'

/**
 * Open a stream of server-sent events.
 *
 * `main.ts` provides one that opens an `EventSource`. A test provides its own.
 *
 * @param url The stream's URL.
 * @param onMessage Called for each event the stream sends.
 * @returns A function that closes the stream.
 */
export type OpenStream = (url: string, onMessage: () => void) => () => void

export const openStreamKey: InjectionKey<OpenStream> = Symbol('openStream')

/**
 * Open a stream with `EventSource`. It connects again by itself when the
 * connection drops.
 */
export const openEventSource: OpenStream = (url, onMessage) => {
  const source = new EventSource(url)

  source.addEventListener('message', onMessage)

  return () => source.close()
}
