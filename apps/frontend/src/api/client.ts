import { inject, type InjectionKey } from 'vue'
import { z, type ZodError, type ZodType } from 'zod'

import { HTTPError, HTTPValidationError } from './generated/schemas'

/** How the client reaches the network. `main.ts` provides `fetch`. A test provides its own. */
export type Fetch = typeof fetch

/** What a generated call hands the client, beside the URL. */
export interface ApiRequestInit extends RequestInit {
  schema?: ZodType
}

/** A request the generated code can make. It resolves to the parsed response body. */
export type ApiRequest = <T>(url: string, init: ApiRequestInit) => Promise<T>

/** An error body the backend documents, or `null` when the body is not JSON or not one of them. */
export type ErrorBody = HTTPError | HTTPValidationError | null

/**
 * What a generated composable can fail with.
 *
 * Orval finds this type by its name, and passes it the error bodies that the
 * operation documents.
 *
 * - `ApiError`: the backend answered with a non-2xx status.
 * - `ZodError`: a 2xx body did not match its schema.
 * - `SyntaxError`: a body was not valid JSON.
 * - `TypeError`: the request did not reach the backend.
 */
export type ErrorType<Body> =
  ApiError<Body | null> | ZodError | SyntaxError | TypeError

export const fetchKey: InjectionKey<Fetch> = Symbol('fetch')

const REQUEST_ID_HEADER = 'X-Request-ID'

const ERROR_BODY = z.union([HTTPError, HTTPValidationError.required()])

/** The backend answered with a status outside the 2xx range. */
export class ApiError<Body = ErrorBody> extends Error {
  readonly status: number
  readonly body: Body
  /** The id of the request, from the `X-Request-ID` header, or `null` without one. */
  readonly requestId: string | null

  constructor(
    status: number,
    url: string,
    body: Body,
    requestId: string | null = null,
  ) {
    super(`${url} answered ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.body = body
    this.requestId = requestId
  }
}

/**
 * Give the generated composables a request function.
 *
 * Orval calls this during setup, so it can read the injected `fetch`. The
 * request checks each response body against the schema Orval passes.
 *
 * @returns A function that sends one request and resolves to its parsed body.
 * @throws {ApiError} From the returned function, on a non-2xx status. It
 *   carries the request's id when the response names one.
 * @throws {ZodError} From the returned function, when a 2xx body does not match its schema.
 * @throws {SyntaxError} From the returned function, when a body is not valid JSON.
 */
export function useApiClient(): ApiRequest {
  const send = inject(fetchKey)

  if (send === undefined) {
    throw new Error(
      'No fetch provided. Call app.provide(fetchKey, fetch) first.',
    )
  }

  return async function request<T>(
    url: string,
    init: ApiRequestInit,
  ): Promise<T> {
    const { schema, ...rest } = init
    const response = await send(url, rest)

    if (!response.ok) {
      throw new ApiError(
        response.status,
        url,
        await readErrorBody(response),
        response.headers.get(REQUEST_ID_HEADER),
      )
    }

    if (schema === undefined) {
      // SAFETY: Orval passes a schema for every response with a body. The rest are typed `void`.
      return undefined as T
    }

    // SAFETY: Orval pairs each operation's schema with that operation's response type.
    return schema.parse(await response.json()) as T
  }
}

/**
 * Read an error body the backend documents.
 *
 * A response that does not say it is JSON has `null`, and so does JSON in
 * another shape.
 *
 * @throws {SyntaxError} When a response that says it is JSON is not.
 */
async function readErrorBody(response: Response): Promise<ErrorBody> {
  if (!isJson(response)) {
    return null
  }

  const parsed = ERROR_BODY.safeParse(await response.json())

  return parsed.success ? parsed.data : null
}

/** Tell if a response says its body is JSON. */
function isJson(response: Response): boolean {
  const mediaType = response.headers.get('content-type')?.split(';')[0]?.trim()

  return mediaType === 'application/json'
}
