import { globalIgnores } from 'eslint/config'
import {
  defineConfigWithVueTs,
  vueTsConfigs,
} from '@vue/eslint-config-typescript'
import pluginVue from 'eslint-plugin-vue'
import pluginVitest from '@vitest/eslint-plugin'
import pluginOxlint from 'eslint-plugin-oxlint'
import skipFormatting from 'eslint-config-prettier/flat'

// To allow more languages other than `ts` in `.vue` files, uncomment the following lines:
// import { configureVueProject } from '@vue/eslint-config-typescript'
// configureVueProject({ scriptLangs: ['ts', 'tsx'] })
// More info at https://github.com/vuejs/eslint-config-typescript/#advanced-setup

export default defineConfigWithVueTs(
  {
    name: 'app/files-to-lint',
    files: ['**/*.{vue,ts,mts,tsx}'],
  },

  globalIgnores([
    '**/dist/**',
    '**/dist-ssr/**',
    '**/coverage/**',
    'src/api/generated/**',
  ]),

  ...pluginVue.configs['flat/essential'],
  vueTsConfigs.recommended,

  {
    ...pluginVitest.configs.recommended,
    files: ['src/**/__tests__/*'],
  },

  {
    name: 'app/conventions',
    files: ['src/**/*.{ts,vue}'],
    rules: {
      'vue/component-api-style': ['error', ['script-setup']],
      'vue/block-lang': ['error', { script: { lang: 'ts' } }],
      'vue/block-order': ['error', { order: ['template', 'script', 'style'] }],
      'no-restricted-globals': [
        'error',
        {
          name: 'fetch',
          message:
            'Call the backend through the composables in src/api/generated/ (run `npm run generate` from the repo root after a backend change). They check each response against its schema.',
        },
      ],
      'no-restricted-properties': [
        'error',
        {
          object: 'window',
          property: 'fetch',
          message:
            'Call the backend through the composables in src/api/generated/. Only main.ts hands `fetch` to the client.',
        },
        {
          object: 'globalThis',
          property: 'fetch',
          message:
            'Call the backend through the composables in src/api/generated/. Only main.ts hands `fetch` to the client.',
        },
        {
          object: 'vi',
          property: 'stubGlobal',
          message:
            'Do not replace globals in a test. Give the code the thing through `inject`, and provide a fake with `global.provide` when you mount.',
        },
      ],
      'no-restricted-imports': [
        'error',
        {
          paths: [
            {
              name: 'msw/node',
              message:
                'Do not start an MSW server. Build a fake `fetch` with `fetchFrom` from src/api/__tests__/fetchFrom.ts and provide it with `fetchKey`.',
            },
            {
              name: 'msw/browser',
              message:
                'Do not start an MSW worker. Build a fake `fetch` with `fetchFrom` from src/api/__tests__/fetchFrom.ts and provide it with `fetchKey`.',
            },
          ],
        },
      ],
    },
  },

  {
    name: 'app/main-provides-fetch',
    files: ['src/main.ts'],
    rules: {
      'no-restricted-properties': 'off',
    },
  },

  ...pluginOxlint.buildFromOxlintConfigFile('.oxlintrc.json'),

  skipFormatting,
)
