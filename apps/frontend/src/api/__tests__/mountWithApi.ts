import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import type { RequestHandler } from 'msw'
import type { Component } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

import { routes } from '@/router'

import { createTheme, themeKey, type Theme } from '@/composables/useTheme'
import { FakeSystemScheme } from '@/composables/__tests__/FakeSystemScheme'
import { MemoryStorage } from '@/composables/__tests__/MemoryStorage'

import { fetchKey } from '../client'
import { openStreamKey } from '../streams'
import { FakeStreams } from './FakeStreams'
import { fetchFrom } from './fetchFrom'

/** What `mountWithApi` can give the component, beside the handlers. */
export interface MountOptions {
  /** Where the router starts. Mount `App` to show that route. */
  path?: string
  /**
   * Where to put the component in the document. Without it, the component
   * is not in the document, so nothing in it can take focus.
   */
  attachTo?: Element
  /** The theme. Without it, the component gets a fresh light one. */
  theme?: Theme
  /** The event streams. Without them, the component gets fresh fakes. */
  streams?: FakeStreams
}

/**
 * Mount a component against a backend made of MSW handlers.
 *
 * The component gets a fresh `QueryClient` that does not retry a failed
 * query, a `fetch` built with `fetchFrom`, fake event streams, a router
 * with the app's routes that keeps its history in memory, and a theme. The requests it sends on
 * mount have settled when this returns.
 *
 * @param component The component to mount.
 * @param handlers The handlers that answer its requests.
 * @param options Where to start and what else to give the component.
 * @returns The mounted component.
 */
export async function mountWithApi(
  component: Component,
  handlers: RequestHandler[],
  options: MountOptions = {},
): Promise<VueWrapper> {
  const {
    path = '/',
    attachTo,
    theme = createTheme(
      new MemoryStorage(),
      document.createElement('html'),
      new FakeSystemScheme(),
    ),
    streams = new FakeStreams(),
  } = options

  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })

  const router = createRouter({ history: createMemoryHistory(), routes })
  await router.push(path)

  const wrapper = mount(component, {
    attachTo,
    global: {
      plugins: [[VueQueryPlugin, { queryClient }], router],
      provide: {
        // SAFETY: an InjectionKey is a symbol; the cast only drops the type it carries.
        [fetchKey as symbol]: fetchFrom(handlers),
        // SAFETY: an InjectionKey is a symbol; the cast only drops the type it carries.
        [themeKey as symbol]: theme,
        // SAFETY: an InjectionKey is a symbol; the cast only drops the type it carries.
        [openStreamKey as symbol]: streams.open,
      },
    },
  })

  await flushPromises()

  return wrapper
}
