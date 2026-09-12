import { defineConfig } from 'orval'

const output = process.env.ORVAL_OUTPUT_DIR ?? 'src/api/generated'

export default defineConfig({
  api: {
    input: '../backend/openapi.json',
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
        includeZodSchemaInArguments: true,
      },
    },
  },
})
