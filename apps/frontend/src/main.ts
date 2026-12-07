import './assets/main.css'

import { VueQueryPlugin } from '@tanstack/vue-query'
import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import { fetchKey } from './api/client'
import { STALE_TIME } from './api/freshness'
import { retryQuery } from './api/retry'
import { openEventSource, openStreamKey } from './api/streams'
import { createTheme, themeKey } from './composables/useTheme'

const app = createApp(App)

app.use(router)

app.use(VueQueryPlugin, {
  queryClientConfig: {
    defaultOptions: { queries: { retry: retryQuery, staleTime: STALE_TIME } },
  },
})

app.provide(fetchKey, window.fetch.bind(window))

app.provide(openStreamKey, openEventSource)

app.provide(
  themeKey,
  createTheme(
    localStorage,
    document.documentElement,
    window.matchMedia('(prefers-color-scheme: dark)'),
  ),
)

app.mount('#app')
