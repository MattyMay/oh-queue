import { describe, it, expect } from 'vitest'
import { flushPromises, type VueWrapper } from '@vue/test-utils'
import { http, HttpResponse, type RequestHandler } from 'msw'
import App from '@/App.vue'
import { FakeStreams } from '@/api/__tests__/FakeStreams'
import { entriesLinks, entryLinks, queueLinks } from '@/api/__tests__/links'
import { mountWithApi } from '@/api/__tests__/mountWithApi'
import {
  getCloseEntryMockHandler200,
  getEditEntryMockHandler200,
  getJoinQueueMockHandler201,
  getJoinQueueMockHandler409,
  getLeaveEntryMockHandler200,
  getListEntriesMockHandler200,
  getPinEntryMockHandler200,
  getReadQueueMockHandler200,
  getStartHelpMockHandler200,
  getStartHelpMockHandler409,
  getStopHelpMockHandler200,
  getUnpinEntryMockHandler200,
} from '@/api/generated/endpoints.msw'
import {
  ClosureCreate,
  EntryCreate,
  EntryUpdate,
  type EntriesForRolePublic,
  type EntryLinksPublic,
  type EntryPublic,
  type QueueLinksPublic,
  type UserPublic,
} from '@/api/generated/schemas'

const QUEUE_ID = 5

const PATH = `/queues/${QUEUE_ID}`

const CHANGES_URL = `/api/v1/queues/${QUEUE_ID}/changes`

const ADA = user(1, 'Ada', 'Lovelace')

const ALAN = user(2, 'Alan', 'Turing')

const GRACE = user(3, 'Grace', 'Hopper')

function user(id: number, first: string, last: string): UserPublic {
  return {
    id,
    email: `${first.toLowerCase()}@school.example`,
    first_name: first,
    last_name: last,
    picture_url: null,
    is_superuser: false,
  }
}

function entry(changes: Partial<EntryPublic> = {}): EntryPublic {
  return {
    id: 10,
    queue_id: QUEUE_ID,
    student: ADA,
    description: 'Segfault in P2',
    status: 'waiting',
    helper: null,
    outcome: null,
    pinned: false,
    priority: 0,
    joined_at: '2026-11-30T15:00:00Z',
    links: links(),
    ...changes,
  }
}

type Action = Exclude<keyof EntryLinksPublic, 'self' | 'queue'>

/** Build the links of entry 10 that offers only the given actions. */
function links(...offered: Action[]): EntryLinksPublic {
  return entryLinks(10, QUEUE_ID, ...offered)
}

/**
 * Answer for the queue, as a reader in a role sees it.
 *
 * @param role The reader's role.
 * @param links Gives the queue's links each time the queue is read.
 */
function queueFor(
  role: 'Student' | 'Staff',
  links: () => QueueLinksPublic = () => queueLinks(QUEUE_ID, 7),
): RequestHandler {
  return role === 'Student'
    ? getReadQueueMockHandler200(() => ({
        id: QUEUE_ID,
        course_id: 7,
        name: 'Lab',
        role: 'Student',
        links: links(),
      }))
    : getReadQueueMockHandler200(() => ({
        id: QUEUE_ID,
        course_id: 7,
        name: 'Lab',
        role: 'Staff',
        hours_source: null,
        links: links(),
      }))
}

function forStudent(
  own: EntryPublic | null,
  waiting = 1,
  beingHelped = 0,
): EntriesForRolePublic {
  return {
    role: 'Student',
    waiting,
    being_helped: beingHelped,
    entry: own,
    position: own?.status === 'waiting' ? waiting : null,
    links: entriesLinks(QUEUE_ID),
  }
}

async function mountQueue(
  handlers: RequestHandler[],
  streams?: FakeStreams,
): Promise<VueWrapper> {
  return mountWithApi(App, handlers, { path: PATH, streams })
}

describe('the queue page for a student', () => {
  it('joins the queue with what they need help with', async () => {
    let own: EntryPublic | null = null
    let sent: string | undefined

    const wrapper = await mountQueue([
      queueFor('Student', () =>
        own ? queueLinks(QUEUE_ID, 7) : queueLinks(QUEUE_ID, 7, 'join'),
      ),
      getListEntriesMockHandler200(() => forStudent(own, own ? 1 : 0)),
      getJoinQueueMockHandler201(async ({ request }) => {
        sent = EntryCreate.parse(await request.json()).description
        own = entry({ description: sent })

        return own
      }),
    ])

    await wrapper.get('#join-description').setValue('Segfault in P2')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(sent).toBe('Segfault in P2')
    expect(wrapper.find('#join-description').exists()).toBe(false)
    expect(wrapper.find('[data-testid="place"]').exists()).toBe(true)
  })

  it('shows their place among the waiting entries', async () => {
    const wrapper = await mountQueue([
      queueFor('Student'),
      getListEntriesMockHandler200({
        role: 'Student',
        waiting: 3,
        being_helped: 0,
        entry: entry(),
        position: 2,
        links: entriesLinks(QUEUE_ID),
      }),
    ])

    expect(wrapper.get('[data-testid="place"]').text()).toMatch(/\b2\b.*\b3\b/)
  })

  it('shows how many entries are being helped', async () => {
    const wrapper = await mountQueue([
      queueFor('Student'),
      getListEntriesMockHandler200(forStudent(null, 3, 2)),
    ])

    expect(wrapper.get('[data-testid="being-helped"]').text()).toMatch(/\b2\b/)
  })

  it('names who helps them', async () => {
    const wrapper = await mountQueue([
      queueFor('Student'),
      getListEntriesMockHandler200(
        forStudent(entry({ status: 'being_helped', helper: GRACE })),
      ),
    ])

    expect(wrapper.get('[data-testid="helper"]').text()).toBe('Grace Hopper')
  })

  it('offers only the changes its entry links to', async () => {
    const wrapper = await mountQueue([
      queueFor('Student'),
      getListEntriesMockHandler200(forStudent(entry({ links: links() }))),
    ])

    expect(wrapper.find('#edit-description').exists()).toBe(false)
    expect(wrapper.get('[data-testid="description"]').text()).toBe(
      'Segfault in P2',
    )
    expect(
      wrapper.findAll('[aria-labelledby="student-queue-heading"] button'),
    ).toEqual([])
  })

  it('saves a new description of a waiting entry', async () => {
    let sent: string | undefined

    const wrapper = await mountQueue([
      queueFor('Student'),
      getListEntriesMockHandler200(
        forStudent(entry({ links: links('edit', 'leave') })),
      ),
      getEditEntryMockHandler200(async ({ request, params }) => {
        sent = EntryUpdate.parse(await request.json()).description
        expect(params.entryId).toBe('10')

        return entry({ description: sent })
      }),
    ])

    await wrapper.get('#edit-description').setValue('A linker error')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(sent).toBe('A linker error')
  })

  it.each([
    ['waiting', null],
    ['being_helped', GRACE],
  ] as const)('leaves the queue while %s', async (status, helper) => {
    let left: string | undefined

    const wrapper = await mountQueue([
      queueFor('Student'),
      getListEntriesMockHandler200(
        forStudent(entry({ status, helper, links: links('leave') })),
      ),
      getLeaveEntryMockHandler200(({ params }) => {
        left = String(params.entryId)

        return entry({ status: 'closed', outcome: 'left' })
      }),
    ])

    await findButton(wrapper, /leave/i).trigger('click')
    await flushPromises()

    expect(left).toBe('10')
  })

  it('offers to join only when the queue links to it', async () => {
    const wrapper = await mountQueue([
      queueFor('Student'),
      getListEntriesMockHandler200(forStudent(null, 0)),
    ])

    expect(wrapper.find('#join-description').exists()).toBe(false)
  })

  it('explains a join that the backend refuses', async () => {
    const wrapper = await mountQueue([
      queueFor('Student', () => queueLinks(QUEUE_ID, 7, 'join')),
      getListEntriesMockHandler200(forStudent(null, 0)),
      getJoinQueueMockHandler409({ detail: 'refused' }),
    ])

    await wrapper.get('#join-description').setValue('Help')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(wrapper.get('main [role="alert"]').text()).toMatch(/changed/i)
  })
})

describe('the queue page for staff', () => {
  it('lists the open entries in the order the backend gives', async () => {
    const wrapper = await mountQueue([
      queueFor('Staff'),
      getListEntriesMockHandler200({
        role: 'Staff',
        links: entriesLinks(QUEUE_ID),
        data: [
          entry({ id: 11, student: ALAN }),
          entry({ id: 10, student: ADA }),
        ],
      }),
    ])

    const names = wrapper.findAll('li.entry strong').map((n) => n.text())
    expect(names).toEqual(['Alan Turing', 'Ada Lovelace'])
  })

  it('starts to help a waiting entry', async () => {
    let helped: string | undefined

    const wrapper = await mountQueue([
      queueFor('Staff'),
      getListEntriesMockHandler200({
        role: 'Staff',
        links: entriesLinks(QUEUE_ID),
        data: [entry({ links: links('start_help') })],
      }),
      getStartHelpMockHandler200(({ params }) => {
        helped = String(params.entryId)

        return entry({ status: 'being_helped', helper: GRACE })
      }),
    ])

    await wrapper.get('[data-action="help"]').trigger('click')
    await flushPromises()

    expect(helped).toBe('10')
  })

  it('puts an entry being helped back to waiting', async () => {
    let stopped: string | undefined

    const wrapper = await mountQueue([
      queueFor('Staff'),
      getListEntriesMockHandler200({
        role: 'Staff',
        links: entriesLinks(QUEUE_ID),
        data: [
          entry({
            status: 'being_helped',
            helper: GRACE,
            links: links('stop_help'),
          }),
        ],
      }),
      getStopHelpMockHandler200(({ params }) => {
        stopped = String(params.entryId)

        return entry()
      }),
    ])

    expect(wrapper.get('[data-testid="helper"]').text()).toBe('Grace Hopper')

    await wrapper.get('[data-action="stop-help"]').trigger('click')
    await flushPromises()

    expect(stopped).toBe('10')
  })

  it.each(['helped', 'not_found', 'removed'] as const)(
    'closes an entry as %s',
    async (expected) => {
      let outcome: string | undefined

      const wrapper = await mountQueue([
        queueFor('Staff'),
        getListEntriesMockHandler200({
          role: 'Staff',
          links: entriesLinks(QUEUE_ID),
          data: [entry({ links: links('close') })],
        }),
        getCloseEntryMockHandler200(async ({ request }) => {
          outcome = ClosureCreate.parse(await request.json()).outcome

          return entry({ status: 'closed', outcome: expected })
        }),
      ])

      await wrapper.get(`[data-action="close-${expected}"]`).trigger('click')
      await flushPromises()

      expect(outcome).toBe(expected)
    },
  )

  it('pins an unpinned entry, and unpins a pinned one', async () => {
    const calls: string[] = []

    const wrapper = await mountQueue([
      queueFor('Staff'),
      getListEntriesMockHandler200({
        role: 'Staff',
        links: entriesLinks(QUEUE_ID),
        data: [
          entry({ id: 10, links: links('pin') }),
          entry({ id: 11, pinned: true, links: links('unpin') }),
        ],
      }),
      getPinEntryMockHandler200(({ params }) => {
        calls.push(`pin ${String(params.entryId)}`)

        return entry({ pinned: true })
      }),
      getUnpinEntryMockHandler200(({ params }) => {
        calls.push(`unpin ${String(params.entryId)}`)

        return entry()
      }),
    ])

    await wrapper.get('[data-entry="10"] [data-action="pin"]').trigger('click')
    await flushPromises()
    await wrapper
      .get('[data-entry="11"] [data-action="unpin"]')
      .trigger('click')
    await flushPromises()

    expect(calls).toEqual(['pin 10', 'unpin 11'])
  })

  it('offers only the actions each entry links to', async () => {
    const wrapper = await mountQueue([
      queueFor('Staff'),
      getListEntriesMockHandler200({
        role: 'Staff',
        links: entriesLinks(QUEUE_ID),
        data: [
          entry({ id: 10, links: links('stop_help', 'unpin') }),
          entry({ id: 11, links: links() }),
        ],
      }),
    ])

    const actions = (id: number) =>
      wrapper
        .findAll(`[data-entry="${id}"] button`)
        .map((button) => button.attributes('data-action'))

    expect(actions(10)).toEqual(['stop-help', 'unpin'])
    expect(actions(11)).toEqual([])
  })

  it('explains a change that someone else made first', async () => {
    const wrapper = await mountQueue([
      queueFor('Staff'),
      getListEntriesMockHandler200({
        role: 'Staff',
        links: entriesLinks(QUEUE_ID),
        data: [entry({ links: links('start_help') })],
      }),
      getStartHelpMockHandler409({ detail: 'refused' }),
    ])

    await wrapper.get('[data-action="help"]').trigger('click')
    await flushPromises()

    expect(wrapper.get('main [role="alert"]').text()).toMatch(/someone/i)
  })
})

describe('the queue page as the queue changes', () => {
  it('watches its queue while it is open', async () => {
    const streams = new FakeStreams()

    const wrapper = await mountQueue(
      [
        queueFor('Staff'),
        getListEntriesMockHandler200({
          role: 'Staff',
          links: entriesLinks(QUEUE_ID),
          data: [],
        }),
      ],
      streams,
    )

    expect(streams.urls).toEqual([CHANGES_URL])

    wrapper.unmount()

    expect(streams.urls).toEqual([])
  })

  it('reads the queue again when the queue signals a change', async () => {
    const streams = new FakeStreams()
    let offered: QueueLinksPublic = queueLinks(QUEUE_ID, 7)

    const wrapper = await mountQueue(
      [
        queueFor('Student', () => offered),
        getListEntriesMockHandler200(forStudent(null, 0)),
      ],
      streams,
    )

    offered = queueLinks(QUEUE_ID, 7, 'join')

    streams.send(CHANGES_URL)
    await flushPromises()

    expect(wrapper.find('#join-description').exists()).toBe(true)
  })

  it('reads the entries again when the queue signals a change', async () => {
    const streams = new FakeStreams()
    let open: EntryPublic[] = []

    const wrapper = await mountQueue(
      [
        queueFor('Staff'),
        getListEntriesMockHandler200(() => ({
          role: 'Staff',
          links: entriesLinks(QUEUE_ID),
          data: open,
        })),
      ],
      streams,
    )

    open = [entry({ student: ALAN })]

    streams.send(CHANGES_URL)
    await flushPromises()

    expect(wrapper.get('li.entry strong').text()).toBe('Alan Turing')
  })

  it('reads the entries once for each signal', async () => {
    const streams = new FakeStreams()
    let reads = 0

    await mountQueue(
      [
        queueFor('Student'),
        getListEntriesMockHandler200(() => {
          reads += 1

          return forStudent(null, 0)
        }),
      ],
      streams,
    )
    reads = 0

    streams.send(CHANGES_URL)
    await flushPromises()

    expect(reads).toBe(1)
  })
})

describe('the queue page when it cannot load', () => {
  it.each([
    [401, /sign in/i],
    [403, /member/i],
    [404, /no such/i],
    [500, /could not/i],
  ])('explains a %i answer', async (status, keyword) => {
    const failing = http.get(`*/api/v1/queues/${QUEUE_ID}`, () =>
      HttpResponse.json({ detail: 'refused' }, { status }),
    )

    const wrapper = await mountQueue([
      failing,
      getListEntriesMockHandler200({
        role: 'Staff',
        links: entriesLinks(QUEUE_ID),
        data: [],
      }),
    ])

    expect(wrapper.get('main [role="alert"]').text()).toMatch(keyword)
  })

  it('shows a loading status until the queue arrives', async () => {
    const neverAnswers = http.get(
      `*/api/v1/queues/${QUEUE_ID}`,
      () => new Promise<never>(() => {}),
    )

    const wrapper = await mountQueue([
      neverAnswers,
      getListEntriesMockHandler200({
        role: 'Staff',
        links: entriesLinks(QUEUE_ID),
        data: [],
      }),
    ])

    expect(wrapper.get('main [role="status"]').text()).not.toBe('')
    expect(wrapper.get('main').attributes('aria-busy')).toBe('true')
  })
})

/** Find the button whose text matches. */
function findButton(wrapper: VueWrapper, text: RegExp) {
  const button = wrapper.findAll('button').find((b) => text.test(b.text()))

  if (button === undefined) {
    throw new Error(`No button matches ${text}.`)
  }

  return button
}
