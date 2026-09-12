import js from '@eslint/js'
import { defineConfig, globalIgnores } from 'eslint/config'
import playwright from 'eslint-plugin-playwright'
import globals from 'globals'
import tseslint from 'typescript-eslint'

export default defineConfig(
  globalIgnores(['playwright-report/**', 'test-results/**']),
  {
    languageOptions: {
      globals: globals.node,
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
  },
  js.configs.recommended,
  tseslint.configs.recommendedTypeChecked,
  {
    ...playwright.configs['flat/recommended'],
    files: ['tests/**'],
  },
  {
    files: ['tests/**'],
    rules: {
      'playwright/no-raw-locators': 'error',
      'no-restricted-imports': [
        'error',
        {
          paths: [
            {
              name: '@playwright/test',
              message:
                "Import `test` and `expect` from '../fixtures'. Its `test` gives you `signedInPage`.",
            },
          ],
        },
      ],
    },
  },
)
