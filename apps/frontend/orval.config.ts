import { defineConfig, defineTransformer } from 'orval'

const output = process.env.ORVAL_OUTPUT_DIR ?? 'src/api/generated'

const STREAM = 'text/event-stream'

const METHODS = [
  'get',
  'put',
  'post',
  'delete',
  'options',
  'head',
  'patch',
  'trace',
] as const

/**
 * Remove each operation that answers with a stream of server-sent events.
 *
 * FastAPI describes a stream with `itemSchema`, from OpenAPI 3.2. Orval
 * validates against OpenAPI 3.1, and refuses it. A generated query cannot
 * read a stream anyway, so the app opens each one with `EventSource`.
 */
const withoutStreams = defineTransformer((spec) => {
  for (const path of Object.values(spec.paths ?? {})) {
    if (path === undefined) {
      continue
    }

    for (const method of METHODS) {
      const responses = path[method]?.responses ?? {}

      const streams = Object.keys(responses).some((code) => {
        const response = responses[code]

        return !('$ref' in response) && STREAM in (response.content ?? {})
      })

      if (streams) {
        Reflect.deleteProperty(path, method)
      }
    }
  }

  return spec
})

export default defineConfig({
  api: {
    input: {
      target: '../backend/openapi.json',
      override: { transformer: withoutStreams },
    },
    output: {
      target: `${output}/endpoints.ts`,
      clean: true,
      schemas: { path: `${output}/schemas`, type: 'zod' },
      client: 'vue-query',
      httpClient: 'fetch',
      mode: 'single',
      mock: {
        generators: [
          { type: 'msw', delay: false, generateEachHttpStatus: true },
        ],
      },
      override: {
        mutator: { path: 'src/api/client.ts', name: 'useApiClient' },
        fetch: {
          runtimeValidation: true,
          includeHttpResponseReturnType: false,
        },
        includeSchemaInArguments: true,
      },
    },
  },
})
