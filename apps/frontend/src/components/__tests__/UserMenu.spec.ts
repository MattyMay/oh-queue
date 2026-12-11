import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { flushPromises, type VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'
import { http, HttpResponse } from 'msw'
import UserMenu from '../UserMenu.vue'
import { mountWithApi } from '@/api/__tests__/mountWithApi'
import {
  getLogoutMockHandler,
  getReadMeMockHandler200,
  getReadMeMockHandler401,
} from '@/api/generated/endpoints.msw'
import type { MePublic } from '@/api/generated/schemas'
import { createTheme, type Theme } from '@/composables/useTheme'
import { FakeSystemScheme } from '@/composables/__tests__/FakeSystemScheme'
import { MemoryStorage } from '@/composables/__tests__/MemoryStorage'

const TESTER: MePublic = {
  id: 1,
  email: 'tester@example.test',
  first_name: 'Test',
  last_name: 'Er',
  picture_url: null,
  is_superuser: false,
  links: { self: { href: '/api/v1/auth/me', method: 'GET' }, photo: null },
}

const PICTURE = 'https://pictures.example.test/tester.png'

const PHOTO = '/api/v1/users/1/photo'

/** The tester, with a photo from the institution and a provider picture. */
const WITH_PHOTO: MePublic = {
  ...TESTER,
  picture_url: PICTURE,
  links: { ...TESTER.links, photo: { href: PHOTO, method: 'GET' } },
}

const SIGNED_OUT = getReadMeMockHandler401({ detail: 'Not authenticated' })

let mounted: VueWrapper | undefined

/** Mount the menu for a signed-in user, in the document. */
async function mountInDocument(theme?: Theme): Promise<VueWrapper> {
  mounted = await mountWithApi(UserMenu, [getReadMeMockHandler200(TESTER)], {
    attachTo: document.body,
    theme,
  })

  return mounted
}

/** Mount the menu for a signed-in user, in the document, and open it. */
async function openMenu(theme?: Theme): Promise<VueWrapper> {
  const wrapper = await mountInDocument(theme)

  await wrapper.get('[aria-expanded]').trigger('click')

  return wrapper
}

/**
 * A handler for `/auth/me` that counts its reads.
 *
 * @param answer The user or the response to answer with, given the count
 *   of reads so far, this one included.
 * @returns The handler, and the count of reads so far.
 */
function countedMe(answer: (reads: number) => MePublic | Response) {
  let reads = 0

  return {
    handler: http.get('*/api/v1/auth/me', () => {
      reads += 1
      const answered = answer(reads)

      return answered instanceof Response
        ? answered
        : HttpResponse.json(answered)
    }),
    reads: () => reads,
  }
}

/** Find the button whose text matches. */
function findButton(wrapper: VueWrapper, text: RegExp) {
  const button = wrapper.findAll('button').find((b) => text.test(b.text()))

  if (button === undefined) {
    throw new Error(`No button matches ${text}.`)
  }

  return button
}

describe('UserMenu', () => {
  beforeEach(() => {
    window.history.replaceState({}, '', '/')
  })

  afterEach(() => {
    mounted?.unmount()
    mounted = undefined
    vi.useRealTimers()
  })

  it('offers to sign in when nobody is signed in', async () => {
    const wrapper = await mountWithApi(UserMenu, [SIGNED_OUT])

    expect(wrapper.find('button').text()).toMatch(/sign in/i)
  })

  it('shows the picture of the signed-in user', async () => {
    const wrapper = await mountWithApi(UserMenu, [
      getReadMeMockHandler200({ ...TESTER, picture_url: PICTURE }),
    ])

    expect(wrapper.get('img').attributes('src')).toBe(PICTURE)
    expect(wrapper.text()).not.toMatch(/sign in/i)
  })

  it('shows the photo from the institution before the provider picture', async () => {
    const wrapper = await mountWithApi(UserMenu, [
      getReadMeMockHandler200(WITH_PHOTO),
    ])

    expect(wrapper.get('img').attributes('src')).toBe(PHOTO)
  })

  it('shows a photo that the backend stores after the first read', async () => {
    vi.useFakeTimers()
    const me = countedMe((reads) => (reads === 1 ? TESTER : WITH_PHOTO))
    const wrapper = await mountWithApi(UserMenu, [me.handler])

    expect(wrapper.find('img').exists()).toBe(false)

    await vi.advanceTimersByTimeAsync(300)

    expect(wrapper.get('img').attributes('src')).toBe(PHOTO)
  })

  it('waits twice as long before each read of a user with no photo, up to 2 seconds', async () => {
    vi.useFakeTimers()
    const me = countedMe(() => TESTER)
    await mountWithApi(UserMenu, [me.handler])
    const readsAt: number[] = []

    for (const wait of [250, 500, 1_000, 2_000, 2_000]) {
      await vi.advanceTimersByTimeAsync(wait - 1)
      readsAt.push(me.reads())
      await vi.advanceTimersByTimeAsync(1)
      readsAt.push(me.reads())
    }

    expect(readsAt).toEqual([1, 2, 2, 3, 3, 4, 4, 5, 5, 6])
  })

  it('stops reading a user with no photo again after a few times', async () => {
    vi.useFakeTimers()
    const me = countedMe(() => TESTER)
    await mountWithApi(UserMenu, [me.handler])

    await vi.advanceTimersByTimeAsync(60_000)
    const reads = me.reads()
    await vi.advanceTimersByTimeAsync(60_000)

    expect(reads).toBeGreaterThan(1)
    expect(me.reads()).toBe(reads)
  })

  it('stops reading a user with no photo again when the reads fail', async () => {
    vi.useFakeTimers()

    const me = countedMe((reads) =>
      reads === 1
        ? TESTER
        : HttpResponse.json({ detail: 'Unavailable' }, { status: 503 }),
    )

    await mountWithApi(UserMenu, [me.handler])

    await vi.advanceTimersByTimeAsync(60_000)
    const reads = me.reads()
    await vi.advanceTimersByTimeAsync(60_000)

    expect(me.reads()).toBe(reads)
  })

  it('does not read a signed-out visitor again', async () => {
    vi.useFakeTimers()

    const me = countedMe(() =>
      HttpResponse.json({ detail: 'Not authenticated' }, { status: 401 }),
    )

    await mountWithApi(UserMenu, [me.handler])

    await vi.advanceTimersByTimeAsync(60_000)

    expect(me.reads()).toBe(1)
  })

  it('does not read a user with a photo again', async () => {
    vi.useFakeTimers()
    const me = countedMe(() => WITH_PHOTO)
    await mountWithApi(UserMenu, [me.handler])

    await vi.advanceTimersByTimeAsync(60_000)

    expect(me.reads()).toBe(1)
  })

  it('shows the provider picture when the photo does not load', async () => {
    const wrapper = await mountWithApi(UserMenu, [
      getReadMeMockHandler200(WITH_PHOTO),
    ])

    await wrapper.get('img').trigger('error')

    expect(wrapper.get('img').attributes('src')).toBe(PICTURE)
  })

  it('shows initials for a user with no picture', async () => {
    const wrapper = await mountWithApi(UserMenu, [
      getReadMeMockHandler200(TESTER),
    ])

    expect(wrapper.find('img').exists()).toBe(false)
    expect(wrapper.get('[aria-expanded]').text()).toContain('TE')
  })

  it('shows initials when the picture does not load', async () => {
    const wrapper = await mountWithApi(UserMenu, [
      getReadMeMockHandler200({ ...TESTER, picture_url: PICTURE }),
    ])

    await wrapper.get('img').trigger('error')

    expect(wrapper.find('img').exists()).toBe(false)
    expect(wrapper.get('[aria-expanded]').text()).toContain('TE')
  })

  it('names the signed-in user on the menu button', async () => {
    const wrapper = await mountWithApi(UserMenu, [
      getReadMeMockHandler200(TESTER),
    ])

    expect(wrapper.get('[aria-expanded]').text()).toContain('Test Er')
  })

  it('keeps the menu closed until the user opens it', async () => {
    const wrapper = await mountInDocument()

    const toggle = wrapper.get('[aria-expanded]')
    const panel = wrapper.get(`#${toggle.attributes('aria-controls')}`)

    expect(toggle.attributes('aria-expanded')).toBe('false')
    expect(panel.isVisible()).toBe(false)

    await toggle.trigger('click')

    expect(toggle.attributes('aria-expanded')).toBe('true')
    expect(panel.isVisible()).toBe(true)
    expect(panel.text()).toContain(TESTER.email)
  })

  it('closes the menu when the menu button is clicked again', async () => {
    const wrapper = await openMenu()

    await wrapper.get('[aria-expanded]').trigger('click')

    expect(wrapper.get('[aria-expanded]').attributes('aria-expanded')).toBe(
      'false',
    )
  })

  it('closes the menu on Escape, and focuses the menu button', async () => {
    const wrapper = await openMenu()

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await nextTick()

    const toggle = wrapper.get('[aria-expanded]')
    expect(toggle.attributes('aria-expanded')).toBe('false')
    expect(document.activeElement).toBe(toggle.element)
  })

  it('closes the menu on a click outside it', async () => {
    const wrapper = await openMenu()

    document.body.click()
    await nextTick()

    expect(wrapper.get('[aria-expanded]').attributes('aria-expanded')).toBe(
      'false',
    )
  })

  it('keeps the menu open on a click inside it', async () => {
    const wrapper = await openMenu()

    const toggle = wrapper.get('[aria-expanded]')
    await wrapper.get(`#${toggle.attributes('aria-controls')}`).trigger('click')

    expect(wrapper.get('[aria-expanded]').attributes('aria-expanded')).toBe(
      'true',
    )
  })

  it('closes the menu when focus leaves it', async () => {
    const wrapper = await openMenu()

    await wrapper
      .get('[aria-expanded]')
      .trigger('focusout', { relatedTarget: document.body })

    expect(wrapper.get('[aria-expanded]').attributes('aria-expanded')).toBe(
      'false',
    )
  })

  it('reports a user the schema refuses, instead of signing them out', async () => {
    const malformed = http.get('*/api/v1/auth/me', () =>
      HttpResponse.json({ email: TESTER.email }),
    )

    const wrapper = await mountWithApi(UserMenu, [malformed])

    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
    expect(wrapper.find('button').exists()).toBe(false)
  })

  it('reports a backend failure, instead of signing the user out', async () => {
    const failing = http.get('*/api/v1/auth/me', () =>
      HttpResponse.json({ detail: 'Internal Server Error' }, { status: 500 }),
    )

    const wrapper = await mountWithApi(UserMenu, [failing])

    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
    expect(wrapper.find('button').exists()).toBe(false)
  })

  it('shows whether the app is dark', async () => {
    const theme = createTheme(
      new MemoryStorage(),
      document.createElement('html'),
      new FakeSystemScheme(true),
    )

    const wrapper = await openMenu(theme)

    expect(
      wrapper.get<HTMLInputElement>('[role="switch"]').element.checked,
    ).toBe(true)
  })

  it('switches the app to dark', async () => {
    const theme = createTheme(
      new MemoryStorage(),
      document.createElement('html'),
      new FakeSystemScheme(false),
    )

    const wrapper = await openMenu(theme)
    await wrapper.get('[role="switch"]').setValue(true)

    expect(theme.dark.value).toBe(true)
  })

  it('signs the user out', async () => {
    let logoutCalls = 0

    const wrapper = await mountWithApi(UserMenu, [
      getReadMeMockHandler200(TESTER, { once: true }),
      SIGNED_OUT,
      getLogoutMockHandler(() => {
        logoutCalls += 1
      }),
    ])

    await wrapper.get('[aria-expanded]').trigger('click')
    await findButton(wrapper, /sign out/i).trigger('click')
    await flushPromises()

    expect(logoutCalls).toBe(1)
    expect(wrapper.find('button').text()).toMatch(/sign in/i)
  })

  it('reports an account the backend turned away', async () => {
    window.history.replaceState({}, '', '/?error=domain')

    const wrapper = await mountWithApi(UserMenu, [SIGNED_OUT])

    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
  })

  it('shows a loading status until the backend answers', async () => {
    const neverAnswers = http.get(
      '*/api/v1/auth/me',
      () => new Promise<never>(() => {}),
    )

    const wrapper = await mountWithApi(UserMenu, [neverAnswers])

    expect(wrapper.get('[role="status"]').text()).not.toBe('')
    expect(wrapper.get('div').attributes('aria-busy')).toBe('true')
  })
})
