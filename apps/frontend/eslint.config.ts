import { globalIgnores } from 'eslint/config'
import {
  defineConfigWithVueTs,
  vueTsConfigs,
} from '@vue/eslint-config-typescript'
import pluginVue from 'eslint-plugin-vue'
import pluginVitest from '@vitest/eslint-plugin'
import pluginOxlint from 'eslint-plugin-oxlint'
import skipFormatting from 'eslint-config-prettier/flat'
import stylistic from '@stylistic/eslint-plugin'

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
    'src/api/.generated-check/**',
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

  /**
   * Blank lines around declarations, blocks, multiline bindings, and the
   * statements that change control flow. Short bindings, imports, and
   * overloads stay grouped.
   */
  {
    name: 'app/readable-spacing',
    files: ['**/*.{vue,ts,mts,tsx}'],
    plugins: { '@stylistic': stylistic },
    rules: {
      '@stylistic/padding-line-between-statements': [
        'error',
        { blankLine: 'always', prev: 'import', next: '*' },
        {
          blankLine: 'always',
          prev: '*',
          next: { selector: 'Program > :not(ImportDeclaration)' },
        },
        {
          blankLine: 'always',
          prev: { selector: 'Program > :not(ImportDeclaration)' },
          next: '*',
        },
        {
          blankLine: 'always',
          prev: '*',
          next: ['function', 'class', 'interface', 'type'],
        },
        {
          blankLine: 'always',
          prev: ['function', 'class', 'interface', 'type'],
          next: '*',
        },
        {
          blankLine: 'always',
          prev: '*',
          next: [
            'multiline-const',
            'multiline-let',
            'multiline-var',
            'multiline-using',
          ],
        },
        {
          blankLine: 'always',
          prev: [
            'multiline-const',
            'multiline-let',
            'multiline-var',
            'multiline-using',
          ],
          next: '*',
        },
        {
          blankLine: 'always',
          prev: '*',
          next: ['return', 'if', 'switch', 'try', 'for', 'while', 'do'],
        },
        { blankLine: 'always', prev: 'block-like', next: '*' },
        { blankLine: 'any', prev: 'import', next: 'import' },
        {
          blankLine: 'any',
          prev: {
            selector:
              ':matches(TSDeclareFunction, ExportNamedDeclaration[declaration.type="TSDeclareFunction"])',
          },
          next: {
            selector:
              ':matches(TSDeclareFunction, FunctionDeclaration, ExportNamedDeclaration[declaration.type="TSDeclareFunction"], ExportNamedDeclaration[declaration.type="FunctionDeclaration"])',
          },
        },
      ],
    },
  },

  ...pluginOxlint.buildFromOxlintConfigFile('.oxlintrc.json'),

  skipFormatting,
)
