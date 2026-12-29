import { afterEach, describe, it, expect, vi } from 'vitest'
import {
  enableAutoUnmount,
  flushPromises,
  type VueWrapper,
} from '@vue/test-utils'
import { screen, within } from '@testing-library/dom'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse, type RequestHandler } from 'msw'
import App from '@/App.vue'
import { FakeStreams } from '@/api/__tests__/FakeStreams'
import { entriesLinks, entryLinks, queueLinks } from '@/api/__tests__/links'
import { mountWithApi } from '@/api/__tests__/mountWithApi'
import { entry, queue, user } from '@/api/__tests__/resources'
import {
  getCloseEntryMockHandler200,
  getCloseQueueMockHandler200,
  getEditEntryMockHandler200,
  getEditQueueMockHandler200,
  getJoinQueueMockHandler201,
  getJoinQueueMockHandler409,
  getLeaveEntryMockHandler200,
  getListEntriesMockHandler200,
  getOpenQueueMockHandler200,
  getOpenQueueMockHandler409,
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
  type FieldSettingsPublic,
  type QueueLinksPublic,
  type QueuePublic,
  QueueUpdate,
  type UserPublic,
} from '@/api/generated/schemas'

const QUEUE_ID = 5

const PATH = `/queues/${QUEUE_ID}`

const CHANGES_URL = `/api/v1/queues/${QUEUE_ID}/changes`

const DEFAULT_FIELDS: FieldSettingsPublic = {
  description: 'required',
  location: 'off',
  meeting_link: 'off',
}

type Opening = Pick<QueuePublic, 'open' | 'next_change'>

const OPEN: Opening = { open: true, next_change: null }

const ADA = user({
  id: 1,
  email: 'ada@school.example',
  first_name: 'Ada',
  last_name: 'Lovelace',
})

const ALAN = user({
  id: 2,
  email: 'alan@school.example',
  first_name: 'Alan',
  last_name: 'Turing',
})

const GRACE = user({
  id: 3,
  email: 'grace@school.example',
  first_name: 'Grace',
  last_name: 'Hopper',
})

type Action = Exclude<keyof EntryLinksPublic, 'self' | 'queue'>

/** Build the links of entry 10 that offers only the given actions. */
function links(...offered: Action[]): EntryLinksPublic {
  return entryLinks(10, QUEUE_ID, ...offered)
}

/**
 * Answer for the queue.
 *
 * @param links Gives the queue's links each time the queue is read.
 * @param fields Gives the queue's field settings each time it is read.
 * @param opening Gives whether the queue is open each time it is read.
 */
function queueFor(
  links: () => QueueLinksPublic = () => queueLinks(QUEUE_ID, 7),
  fields: () => FieldSettingsPublic = () => DEFAULT_FIELDS,
  opening: () => Opening = () => OPEN,
): RequestHandler {
  return getReadQueueMockHandler200(() =>
    queue({ id: QUEUE_ID, ...opening(), fields: fields(), links: links() }),
  )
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

enableAutoUnmount(afterEach)

/** Mount the queue page in the document, so that its forms submit. */
async function mountQueue(
  handlers: RequestHandler[],
  streams?: FakeStreams,
): Promise<VueWrapper> {
  return mountWithApi(App, handlers, {
    path: PATH,
    streams,
    attachTo: document.body,
  })
}

/** The main region of the page, where the queue is. */
function page() {
  return within(screen.getByRole('main'))
}

/** The list item of the entry of a student, in the staff's list. */
function itemOf(student: UserPublic): HTMLElement {
  const name = `${student.first_name} ${student.last_name}`

  const item = page()
    .getAllByRole('listitem')
    .find((li) => li.textContent.includes(name))

  if (item === undefined) {
    throw new Error(`No entry of ${name}.`)
  }

  return item
}

/** Fill a field, found by a key word of its label, and click a button. */
async function submit(label: RegExp, value: string, button: RegExp) {
  const user = userEvent.setup()
  const field = page().getByLabelText(label)
  await user.clear(field)
  await user.type(field, value)
  await user.click(page().getByRole('button', { name: button }))
  await flushPromises()
}

/** Click a button, found by a key word of its name. */
async function click(button: RegExp, within_ = page()) {
  await userEvent.setup().click(within_.getByRole('button', { name: button }))
  await flushPromises()
}

describe('the queue page for a student', () => {
  it('joins the queue with what they need help with', async () => {
    let own: EntryPublic | null = null
    let sent: string | undefined

    await mountQueue([
      queueFor(() =>
        own ? queueLinks(QUEUE_ID, 7) : queueLinks(QUEUE_ID, 7, 'join'),
      ),
      getListEntriesMockHandler200(() => forStudent(own, own ? 1 : 0)),
      getJoinQueueMockHandler201(async ({ request }) => {
        sent = EntryCreate.parse(await request.json()).description ?? undefined
        own = entry({ description: sent })

        return own
      }),
    ])

    await submit(/need help/i, 'Segfault in P2', /join/i)

    expect(sent).toBe('Segfault in P2')
    expect(page().queryByRole('button', { name: /join/i })).toBeNull()
    expect(page().queryByTestId('place')).not.toBeNull()
  })

  it('shows their place among the waiting entries', async () => {
    await mountQueue([
      queueFor(),
      getListEntriesMockHandler200({
        role: 'Student',
        waiting: 3,
        being_helped: 0,
        entry: entry(),
        position: 2,
        links: entriesLinks(QUEUE_ID),
      }),
    ])

    expect(page().getByTestId('place').textContent).toMatch(/\b2\b.*\b3\b/)
  })

  it('shows how many entries are being helped', async () => {
    await mountQueue([
      queueFor(),
      getListEntriesMockHandler200(forStudent(null, 3, 2)),
    ])

    expect(page().getByTestId('being-helped').textContent).toMatch(/\b2\b/)
  })

  it('names who helps them', async () => {
    await mountQueue([
      queueFor(),
      getListEntriesMockHandler200(
        forStudent(entry({ status: 'being_helped', helper: GRACE })),
      ),
    ])

    expect(screen.getByRole('main').textContent).toContain('Grace Hopper')
  })

  it('offers only the changes its entry links to', async () => {
    await mountQueue([
      queueFor(),
      getListEntriesMockHandler200(
        forStudent(entry({ description: 'Segfault in P2', links: links() })),
      ),
    ])

    expect(page().queryByRole('textbox')).toBeNull()
    expect(page().getByText('Segfault in P2')).not.toBeNull()
    expect(page().queryAllByRole('button')).toEqual([])
  })

  it('saves a new description of a waiting entry', async () => {
    let sent: string | undefined

    await mountQueue([
      queueFor(),
      getListEntriesMockHandler200(
        forStudent(entry({ links: links('edit', 'leave') })),
      ),
      getEditEntryMockHandler200(async ({ request, params }) => {
        sent = EntryUpdate.parse(await request.json()).description ?? undefined
        expect(params.entryId).toBe('10')

        return entry({ description: sent })
      }),
    ])

    await submit(/need help/i, 'A linker error', /save/i)

    expect(sent).toBe('A linker error')
  })

  it.each([
    ['waiting', null],
    ['being_helped', GRACE],
  ] as const)('leaves the queue while %s', async (status, helper) => {
    let left: string | undefined

    await mountQueue([
      queueFor(),
      getListEntriesMockHandler200(
        forStudent(entry({ status, helper, links: links('leave') })),
      ),
      getLeaveEntryMockHandler200(({ params }) => {
        left = String(params.entryId)

        return entry({ status: 'closed', outcome: 'left' })
      }),
    ])

    await click(/leave/i)

    expect(left).toBe('10')
  })

  it('offers to join only when the queue links to it', async () => {
    await mountQueue([
      queueFor(),
      getListEntriesMockHandler200(forStudent(null, 0)),
    ])

    expect(page().queryByRole('button', { name: /join/i })).toBeNull()
  })

  it('explains a join that the backend refuses', async () => {
    await mountQueue([
      queueFor(() => queueLinks(QUEUE_ID, 7, 'join')),
      getListEntriesMockHandler200(forStudent(null, 0)),
      getJoinQueueMockHandler409({ detail: 'refused' }),
    ])

    await submit(/need help/i, 'Help', /join/i)

    expect(page().getByRole('alert').textContent).toMatch(/changed/i)
  })
})

describe('the fields of an entry', () => {
  const canJoin = () => queueLinks(QUEUE_ID, 7, 'join')

  it('asks only for the fields the queue asks for', async () => {
    await mountQueue([
      queueFor(canJoin, () => ({
        description: 'off',
        location: 'required',
        meeting_link: 'optional',
      })),
      getListEntriesMockHandler200(forStudent(null, 0)),
    ])

    const location = page().getByLabelText<HTMLInputElement>(/where/i)
    const link = page().getByLabelText<HTMLInputElement>(/link/i)
    expect(page().getAllByRole('textbox')).toEqual([location, link])
    expect(location.required).toBe(true)
    expect(link.required).toBe(false)
  })

  it('joins with a value for each field, and null for an empty one', async () => {
    let sent: EntryCreate | undefined

    await mountQueue([
      queueFor(canJoin, () => ({
        description: 'optional',
        location: 'optional',
        meeting_link: 'optional',
      })),
      getListEntriesMockHandler200(forStudent(null, 0)),
      getJoinQueueMockHandler201(async ({ request }) => {
        sent = EntryCreate.parse(await request.json())

        return entry()
      }),
    ])

    const boxes = page().getAllByRole<HTMLInputElement>('textbox')
    expect(boxes.map((box) => box.required)).toEqual([false, false, false])

    const user = userEvent.setup()
    await user.type(page().getByLabelText(/where/i), 'Table 4')
    await submit(/link/i, 'https://meet.example/ada', /join/i)

    expect(sent).toEqual({
      description: null,
      location: 'Table 4',
      meeting_link: 'https://meet.example/ada',
    })
  })

  it('edits one field and keeps the others', async () => {
    let sent: EntryUpdate | undefined

    await mountQueue([
      queueFor(undefined, () => ({
        description: 'required',
        location: 'required',
        meeting_link: 'off',
      })),
      getListEntriesMockHandler200(
        forStudent(
          entry({
            description: 'Segfault in P2',
            location: 'Table 4',
            links: links('edit'),
          }),
        ),
      ),
      getEditEntryMockHandler200(async ({ request }) => {
        sent = EntryUpdate.parse(await request.json())

        return entry()
      }),
    ])

    await submit(/where/i, 'Table 9', /save/i)

    expect(sent).toEqual({
      description: 'Segfault in P2',
      location: 'Table 9',
      meeting_link: null,
    })
  })

  it('keeps what the student types when the queue changes', async () => {
    const streams = new FakeStreams()
    let fields = DEFAULT_FIELDS

    await mountQueue(
      [
        queueFor(canJoin, () => fields),
        getListEntriesMockHandler200(forStudent(null, 0)),
      ],
      streams,
    )
    await userEvent.setup().type(page().getByLabelText(/need help/i), 'Segf')

    fields = { ...DEFAULT_FIELDS, location: 'required' }
    streams.send(CHANGES_URL)
    await flushPromises()

    expect(page().getByLabelText(/where/i)).not.toBeNull()
    expect(page().getByLabelText<HTMLTextAreaElement>(/need help/i).value).toBe(
      'Segf',
    )
  })

  it('does not send what was typed in a field that is now off', async () => {
    const streams = new FakeStreams()

    let fields: FieldSettingsPublic = {
      ...DEFAULT_FIELDS,
      location: 'optional',
    }

    let sent: EntryCreate | undefined

    await mountQueue(
      [
        queueFor(canJoin, () => fields),
        getListEntriesMockHandler200(forStudent(null, 0)),
        getJoinQueueMockHandler201(async ({ request }) => {
          sent = EntryCreate.parse(await request.json())

          return entry()
        }),
      ],
      streams,
    )
    await userEvent.setup().type(page().getByLabelText(/where/i), 'Table 4')

    fields = DEFAULT_FIELDS
    streams.send(CHANGES_URL)
    await flushPromises()
    await submit(/need help/i, 'Segfault in P2', /join/i)

    expect(sent).toEqual({
      description: 'Segfault in P2',
      location: null,
      meeting_link: null,
    })
  })

  it('shows a waiting entry without a form when every field is off', async () => {
    await mountQueue([
      queueFor(undefined, () => ({
        description: 'off',
        location: 'off',
        meeting_link: 'off',
      })),
      getListEntriesMockHandler200(
        forStudent(
          entry({ description: 'Segfault in P2', links: links('edit') }),
        ),
      ),
    ])

    expect(page().getByText('Segfault in P2')).not.toBeNull()
    expect(page().queryAllByRole('button')).toEqual([])
  })

  it('does not send a required field that holds only spaces', async () => {
    let joins = 0

    await mountQueue([
      queueFor(canJoin),
      getListEntriesMockHandler200(forStudent(null, 0)),
      getJoinQueueMockHandler201(() => {
        joins += 1

        return entry()
      }),
    ])

    await submit(/need help/i, '   ', /join/i)

    expect(joins).toBe(0)
    expect(
      page().getByLabelText<HTMLTextAreaElement>(/need help/i).validity.valid,
    ).toBe(false)
  })

  it('keeps an unsaved edit while staff help and then stop', async () => {
    const streams = new FakeStreams()
    let own = entry({ description: 'Segfault in P2', links: links('edit') })

    await mountQueue(
      [queueFor(), getListEntriesMockHandler200(() => forStudent(own))],
      streams,
    )
    await userEvent.setup().type(page().getByLabelText(/need help/i), ' now')

    own = entry({
      description: 'Segfault in P2',
      status: 'being_helped',
      helper: GRACE,
      links: links(),
    })
    streams.send(CHANGES_URL)
    await flushPromises()
    expect(page().queryByRole('textbox')).toBeNull()

    own = entry({ description: 'Segfault in P2', links: links('edit') })
    streams.send(CHANGES_URL)
    await flushPromises()

    expect(page().getByRole<HTMLTextAreaElement>('textbox').value).toBe(
      'Segfault in P2 now',
    )
  })

  it('explains a value that the backend does not accept', async () => {
    await mountQueue([
      queueFor(canJoin),
      getListEntriesMockHandler200(forStudent(null, 0)),
      http.post(`*/api/v1/queues/${QUEUE_ID}/entries`, () =>
        HttpResponse.json({ detail: [] }, { status: 422 }),
      ),
    ])

    await submit(/need help/i, 'Help', /join/i)

    expect(page().getByRole('alert').textContent).toMatch(/link/i)
  })

  it('shows staff the location and a link to the meeting', async () => {
    await mountQueue([
      queueFor(),
      getListEntriesMockHandler200({
        role: 'Staff',
        links: entriesLinks(QUEUE_ID),
        data: [
          entry({
            student: ADA,
            location: 'Table 4',
            meeting_link: 'https://meet.example/ada',
          }),
        ],
      }),
    ])

    const item = within(itemOf(ADA))
    expect(itemOf(ADA).textContent).toContain('Table 4')
    expect(item.getByRole('link').getAttribute('href')).toBe(
      'https://meet.example/ada',
    )
  })
})

describe('the settings of a queue', () => {
  const noEntries = getListEntriesMockHandler200({
    role: 'Staff',
    links: entriesLinks(QUEUE_ID),
    data: [],
  })

  const canEdit = () => queueLinks(QUEUE_ID, 7, 'edit')

  /** Open the settings, which start closed. */
  async function openSettings(): Promise<void> {
    await userEvent.setup().click(page().getByText(/settings/i, SUMMARY))
  }

  const SUMMARY = { selector: 'summary' }

  it('shows only when the queue links to a change', async () => {
    await mountQueue([queueFor(), noEntries])

    expect(page().queryByText(/settings/i, SUMMARY)).toBeNull()
  })

  it('saves the setting of each field', async () => {
    let fields = DEFAULT_FIELDS

    await mountQueue([
      queueFor(canEdit, () => fields),
      noEntries,
      getEditQueueMockHandler200(async ({ request }) => {
        fields = QueueUpdate.parse(await request.json()).fields

        return queue({ id: QUEUE_ID, fields, links: canEdit() })
      }),
    ])
    await openSettings()

    const user = userEvent.setup()
    await user.selectOptions(page().getByLabelText(/location/i), 'optional')
    await click(/save/i)

    expect(fields).toEqual({
      description: 'required',
      location: 'optional',
      meeting_link: 'off',
    })
    expect(page().getByRole('status').textContent).toMatch(/saved/i)
  })

  it('takes no change until a save and the read after it finish', async () => {
    let fields = DEFAULT_FIELDS
    let finishRead = () => {}

    let reading = Promise.resolve()

    await mountQueue([
      http.get(`*/api/v1/queues/${QUEUE_ID}`, async () => {
        await reading

        return HttpResponse.json(
          queue({ id: QUEUE_ID, fields, links: canEdit() }),
        )
      }),
      noEntries,
      getEditQueueMockHandler200(async ({ request }) => {
        fields = QueueUpdate.parse(await request.json()).fields
        reading = new Promise((resolve) => {
          finishRead = resolve
        })

        return queue({ id: QUEUE_ID, fields, links: canEdit() })
      }),
    ])
    await openSettings()
    const location = page().getByLabelText(/location/i)
    await userEvent.setup().selectOptions(location, 'required')
    await click(/save/i)

    expect(location.matches(':disabled')).toBe(true)

    finishRead()
    await flushPromises()

    expect(location.matches(':disabled')).toBe(false)
  })

  it('fills in a preset without saving it', async () => {
    let saves = 0

    await mountQueue([
      queueFor(canEdit),
      noEntries,
      getEditQueueMockHandler200(() => {
        saves += 1

        return queue({ id: QUEUE_ID, links: canEdit() })
      }),
    ])
    await openSettings()

    await click(/remote/i)

    const setting = (label: RegExp) =>
      page().getByLabelText<HTMLSelectElement>(label).value

    expect(setting(/location/i)).toBe('off')
    expect(setting(/link/i)).toBe('required')
    expect(saves).toBe(0)
  })

  it('shows a change that another admin makes', async () => {
    const streams = new FakeStreams()
    let fields = DEFAULT_FIELDS

    await mountQueue([queueFor(canEdit, () => fields), noEntries], streams)
    await openSettings()

    fields = { ...DEFAULT_FIELDS, location: 'required' }
    streams.send(CHANGES_URL)
    await flushPromises()

    expect(page().getByLabelText<HTMLSelectElement>(/location/i).value).toBe(
      'required',
    )
  })

  it('explains a change that the backend refuses', async () => {
    await mountQueue([
      queueFor(canEdit),
      noEntries,
      http.patch(`*/api/v1/queues/${QUEUE_ID}`, () =>
        HttpResponse.json({ detail: 'refused' }, { status: 403 }),
      ),
    ])
    await openSettings()

    await click(/save/i)

    expect(page().getByRole('alert').textContent).toMatch(/admin/i)
  })
})

describe('whether the queue is open', () => {
  const CLOSED: Opening = { open: false, next_change: null }

  const noEntries = getListEntriesMockHandler200({
    role: 'Staff',
    links: entriesLinks(QUEUE_ID),
    data: [],
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('opens and closes a queue that has no hours without a question', async () => {
    let opening = CLOSED

    await mountQueue([
      queueFor(
        () => queueLinks(QUEUE_ID, 7, opening.open ? 'close' : 'open'),
        undefined,
        () => opening,
      ),
      noEntries,
      getOpenQueueMockHandler200(() => {
        opening = OPEN

        return queue({ id: QUEUE_ID, ...opening })
      }),
      getCloseQueueMockHandler200(() => {
        opening = CLOSED

        return queue({ id: QUEUE_ID, ...opening })
      }),
    ])

    await click(/open/i)

    expect(page().getByTestId('opening').textContent).toMatch(/open/i)

    await click(/close/i)

    expect(page().getByTestId('opening').textContent).toMatch(/closed/i)
  })

  it('offers no change that the queue does not link to', async () => {
    await mountQueue([queueFor(), noEntries])

    expect(page().queryAllByRole('button')).toEqual([])
  })

  it('explains a change that someone else made first', async () => {
    await mountQueue([
      queueFor(
        () => queueLinks(QUEUE_ID, 7, 'open'),
        undefined,
        () => CLOSED,
      ),
      noEntries,
      getOpenQueueMockHandler409({ detail: 'refused' }),
    ])

    await click(/open/i)

    expect(page().getByRole('alert').textContent).toMatch(/someone/i)
  })

  it('reads the queue again when its hours open it', async () => {
    vi.useFakeTimers({ now: new Date('2027-01-04T12:59:00Z') })

    let opening: Opening = {
      open: false,
      next_change: '2027-01-04T13:00:00Z',
    }

    const mounted = mountQueue([
      queueFor(undefined, undefined, () => opening),
      getListEntriesMockHandler200(forStudent(null, 0)),
    ])

    await vi.advanceTimersByTimeAsync(1000)
    await mounted
    expect(page().getByTestId('opening').textContent).toMatch(/closed/i)

    opening = OPEN
    await vi.advanceTimersByTimeAsync(61_000)

    expect(page().getByTestId('opening').textContent).not.toMatch(/closed/i)
  })
})

describe('the queue page for staff', () => {
  it('lists the open entries in the order the backend gives', async () => {
    await mountQueue([
      queueFor(),
      getListEntriesMockHandler200({
        role: 'Staff',
        links: entriesLinks(QUEUE_ID),
        data: [
          entry({ id: 11, student: ALAN }),
          entry({ id: 10, student: ADA }),
        ],
      }),
    ])

    expect(page().getAllByRole('listitem')).toEqual([itemOf(ALAN), itemOf(ADA)])
  })

  it('starts to help a waiting entry', async () => {
    let helped: string | undefined

    await mountQueue([
      queueFor(),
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

    await click(/^help\b/i)

    expect(helped).toBe('10')
  })

  it('puts an entry being helped back to waiting', async () => {
    let stopped: string | undefined

    await mountQueue([
      queueFor(),
      getListEntriesMockHandler200({
        role: 'Staff',
        links: entriesLinks(QUEUE_ID),
        data: [
          entry({
            student: ADA,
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

    expect(itemOf(ADA).textContent).toContain('Grace Hopper')

    await click(/waiting/i)

    expect(stopped).toBe('10')
  })

  it.each([
    ['helped', /^helped\b/i],
    ['not_found', /found/i],
    ['removed', /remove/i],
  ] as const)('closes an entry as %s', async (expected, button) => {
    let outcome: string | undefined

    await mountQueue([
      queueFor(),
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

    await click(button)

    expect(outcome).toBe(expected)
  })

  it('pins an unpinned entry, and unpins a pinned one', async () => {
    const calls: string[] = []

    await mountQueue([
      queueFor(),
      getListEntriesMockHandler200({
        role: 'Staff',
        links: entriesLinks(QUEUE_ID),
        data: [
          entry({ id: 10, student: ADA, links: links('pin') }),
          entry({ id: 11, student: ALAN, pinned: true, links: links('unpin') }),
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

    await click(/^pin\b/i, within(itemOf(ADA)))
    await click(/unpin/i, within(itemOf(ALAN)))

    expect(calls).toEqual(['pin 10', 'unpin 11'])
  })

  it('offers only the actions each entry links to', async () => {
    await mountQueue([
      queueFor(),
      getListEntriesMockHandler200({
        role: 'Staff',
        links: entriesLinks(QUEUE_ID),
        data: [
          entry({ id: 10, student: ADA, links: links('stop_help', 'unpin') }),
          entry({ id: 11, student: ALAN, links: links() }),
        ],
      }),
    ])

    const offered = within(itemOf(ADA))
    expect(offered.getAllByRole('button')).toEqual([
      offered.getByRole('button', { name: /waiting/i }),
      offered.getByRole('button', { name: /unpin/i }),
    ])
    expect(within(itemOf(ALAN)).queryAllByRole('button')).toEqual([])
  })

  it('explains a change that someone else made first', async () => {
    await mountQueue([
      queueFor(),
      getListEntriesMockHandler200({
        role: 'Staff',
        links: entriesLinks(QUEUE_ID),
        data: [entry({ links: links('start_help') })],
      }),
      getStartHelpMockHandler409({ detail: 'refused' }),
    ])

    await click(/^help\b/i)

    expect(page().getByRole('alert').textContent).toMatch(/someone/i)
  })
})

describe('the queue page as the queue changes', () => {
  it('watches its queue while it is open', async () => {
    const streams = new FakeStreams()

    const wrapper = await mountQueue(
      [
        queueFor(),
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

    await mountQueue(
      [
        queueFor(() => offered),
        getListEntriesMockHandler200(forStudent(null, 0)),
      ],
      streams,
    )

    offered = queueLinks(QUEUE_ID, 7, 'join')

    streams.send(CHANGES_URL)
    await flushPromises()

    expect(page().queryByRole('button', { name: /join/i })).not.toBeNull()
  })

  it('reads the entries again when the queue signals a change', async () => {
    const streams = new FakeStreams()
    let open: EntryPublic[] = []

    await mountQueue(
      [
        queueFor(),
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

    expect(itemOf(ALAN)).not.toBeNull()
  })

  // Regression: a student joined while the staff page still loaded, and staff
  // saw "Nobody is waiting" until the queue changed again. TanStack Query does
  // not start a new read while the first read of a query runs, so the signal
  // had no effect, and the page kept the old answer.
  it('shows a change that comes during the first read of the entries', async () => {
    const streams = new FakeStreams()
    let answerFirstRead = () => {}

    const firstAnswer = new Promise<void>((resolve) => {
      answerFirstRead = resolve
    })

    let open: EntryPublic[] = []

    await mountQueue(
      [
        queueFor(),
        http.get(`*/api/v1/queues/${QUEUE_ID}/entries`, async () => {
          const data = open
          await firstAnswer

          return HttpResponse.json({
            role: 'Staff',
            links: entriesLinks(QUEUE_ID),
            data,
          })
        }),
      ],
      streams,
    )

    // Alan joins while the first read is held back.
    open = [entry({ student: ALAN })]
    // The server signals the change.
    streams.send(CHANGES_URL)
    streams.send(CHANGES_URL)
    await flushPromises()
    // The old, empty answer arrives.
    answerFirstRead()

    await vi.waitFor(() => {
      expect(itemOf(ALAN)).not.toBeNull()
    })
  })

  it('shows new entries while the read of the queue still runs', async () => {
    const streams = new FakeStreams()
    let queueReads = 0
    let answerFirstRead = () => {}

    const firstAnswer = new Promise<void>((resolve) => {
      answerFirstRead = resolve
    })

    let open: EntryPublic[] = []

    await mountQueue(
      [
        http.get(`*/api/v1/queues/${QUEUE_ID}`, () => {
          queueReads += 1

          return queueReads === 1
            ? HttpResponse.json(queue({ id: QUEUE_ID }))
            : new Promise<never>(() => {})
        }),
        http.get(`*/api/v1/queues/${QUEUE_ID}/entries`, async () => {
          const data = open
          await firstAnswer

          return HttpResponse.json({
            role: 'Staff',
            links: entriesLinks(QUEUE_ID),
            data,
          })
        }),
      ],
      streams,
    )

    open = [entry({ student: ALAN })]
    streams.send(CHANGES_URL)
    await flushPromises()
    answerFirstRead()

    await vi.waitFor(() => {
      expect(itemOf(ALAN)).not.toBeNull()
    })
    expect(queueReads).toBe(2)
  })

  it('reads the entries once for each signal', async () => {
    const streams = new FakeStreams()
    let reads = 0

    await mountQueue(
      [
        queueFor(),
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

    await mountQueue([
      failing,
      getListEntriesMockHandler200({
        role: 'Staff',
        links: entriesLinks(QUEUE_ID),
        data: [],
      }),
    ])

    expect(page().getByRole('alert').textContent).toMatch(keyword)
  })

  it('shows a loading status until the queue arrives', async () => {
    const neverAnswers = http.get(
      `*/api/v1/queues/${QUEUE_ID}`,
      () => new Promise<never>(() => {}),
    )

    await mountQueue([
      neverAnswers,
      getListEntriesMockHandler200({
        role: 'Staff',
        links: entriesLinks(QUEUE_ID),
        data: [],
      }),
    ])

    expect(page().getByRole('status').textContent).not.toBe('')
    expect(screen.getByRole('main').getAttribute('aria-busy')).toBe('true')
  })
})
