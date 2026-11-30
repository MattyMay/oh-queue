import type { OpenStream } from '../streams'

/** Stands in for the server-sent event streams the app opens. */
export class FakeStreams {
  private readonly listeners = new Map<string, () => void>()

  /** Open a stream. Provide it as the app's `openStream`. */
  readonly open: OpenStream = (url, onMessage) => {
    this.listeners.set(url, onMessage)

    return () => this.listeners.delete(url)
  }

  /** The URL of each stream that is open now. */
  get urls(): string[] {
    return [...this.listeners.keys()]
  }

  /**
   * Send an event on an open stream.
   *
   * @throws {Error} When no stream with the URL is open.
   */
  send(url: string): void {
    const onMessage = this.listeners.get(url)

    if (onMessage === undefined) {
      throw new Error(`No stream is open at ${url}.`)
    }

    onMessage()
  }
}
