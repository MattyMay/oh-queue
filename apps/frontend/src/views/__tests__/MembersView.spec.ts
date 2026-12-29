import { afterEach, describe, it, expect } from 'vitest'
import { enableAutoUnmount, flushPromises } from '@vue/test-utils'
import { screen, within } from '@testing-library/dom'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse, type RequestHandler } from 'msw'
import App from '@/App.vue'
import { memberLinks, membersLinks } from '@/api/__tests__/links'
import { mountWithApi } from '@/api/__tests__/mountWithApi'
import {
  getAddStaffMockHandler200,
  getChangeMemberMockHandler200,
  getListMembersMockHandler200,
  getPreviewRosterMockHandler200,
  getSetRosterMockHandler200,
} from '@/api/generated/endpoints.msw'
import {
  MemberUpdate,
  RosterPreviewCreate,
  RosterUpdate,
  StaffCreate,
  type MemberPublic,
  type RosterChangePublic,
} from '@/api/generated/schemas'

const ADMIN = member(1, 'admin@school.example', 'Admin')

const ADA = member(2, 'ada@school.example', 'Student', 'change_role', 'remove')

const CHANGE: RosterChangePublic = {
  added: ['new@school.example'],
  removed: [ADA.user],
  kept: 7,
  staff: [],
}

function member(
  id: number,
  email: string,
  role: MemberPublic['role'],
  ...offered: ('change_role' | 'remove')[]
): MemberPublic {
  return {
    course_id: 7,
    role,
    user: {
      id,
      email,
      first_name: '',
      last_name: '',
      picture_url: null,
      is_superuser: false,
    },
    links: memberLinks(7, id, ...offered),
  }
}

enableAutoUnmount(afterEach)

async function mountMembers(
  handlers: RequestHandler[],
  members: () => MemberPublic[] = () => [ADMIN, ADA],
): Promise<void> {
  await mountWithApi(
    App,
    [
      getListMembersMockHandler200(() => ({
        data: members(),
        links: membersLinks(7),
      })),
      ...handlers,
    ],
    { path: '/courses/7/members', attachTo: document.body },
  )
}

function page() {
  return within(screen.getByRole('main'))
}

async function fill(label: RegExp, value: string, button: RegExp) {
  const user = userEvent.setup()
  await user.click(page().getByLabelText(label))
  await user.paste(value)
  await user.click(page().getByRole('button', { name: button }))
  await flushPromises()
}

describe('the members page', () => {
  it.each([
    [401, /sign in/i],
    [403, /admin/i],
    [404, /no such/i],
    [500, /could not/i],
  ])('explains a %i answer', async (status, keyword) => {
    await mountWithApi(
      App,
      [
        http.get('*/api/v1/courses/7/members', () =>
          HttpResponse.json({ detail: 'refused' }, { status }),
        ),
      ],
      { path: '/courses/7/members', attachTo: document.body },
    )

    expect(page().getByRole('alert').textContent).toMatch(keyword)
  })

  it('offers only the changes each member links to', async () => {
    await mountMembers([])

    expect(page().getAllByRole('button', { name: /^remove/i })).toEqual([
      page().getByRole('button', { name: /ada@school.example/i }),
    ])
    expect(page().queryByLabelText(/admin@school.example/i)).toBeNull()
  })

  it('gives a member another role', async () => {
    let role: MemberPublic['role'] = 'Student'
    let changed: string | undefined

    await mountMembers(
      [
        getChangeMemberMockHandler200(async ({ request, params }) => {
          changed = String(params.memberId)
          role = MemberUpdate.parse(await request.json()).role

          return { ...ADA, role }
        }),
      ],
      () => [ADMIN, { ...ADA, role }],
    )
    const select = page().getByLabelText<HTMLSelectElement>(/ada@school/i)

    await userEvent.setup().selectOptions(select, 'Staff')
    await flushPromises()

    expect([changed, role]).toEqual(['2', 'Staff'])
    expect(select.value).toBe('Staff')
  })

  it('shows what a roster changes, and saves it only when asked', async () => {
    const previewed: string[][] = []
    const saved: string[][] = []

    await mountMembers([
      getPreviewRosterMockHandler200(async ({ request }) => {
        previewed.push(RosterPreviewCreate.parse(await request.json()).emails)

        return CHANGE
      }),
      getSetRosterMockHandler200(async ({ request }) => {
        saved.push(RosterUpdate.parse(await request.json()).emails)

        return CHANGE
      }),
    ])

    await fill(
      /every student/i,
      'a@school.example, b@school.example\nc@school.example;',
      /preview/i,
    )

    const roster = ['a@school.example', 'b@school.example', 'c@school.example']
    expect(previewed).toEqual([roster])
    expect(saved).toEqual([])
    const change = page().getByTestId('roster-change')
    expect(change.textContent).toMatch(/\b1 removed/i)
    expect(change.textContent).toContain('ada@school.example')

    await userEvent.setup().click(page().getByRole('button', { name: /save/i }))
    await flushPromises()

    expect(saved).toEqual([roster])
  })

  it('forgets a preview when the roster is edited', async () => {
    await mountMembers([getPreviewRosterMockHandler200(CHANGE)])
    await fill(/every student/i, 'a@school.example', /preview/i)

    await userEvent
      .setup()
      .type(page().getByLabelText(/every student/i), ' b@school.example')

    expect(page().queryByTestId('roster-change')).toBeNull()
    expect(page().queryByRole('button', { name: /save/i })).toBeNull()
  })

  it('names what is not an address, and sends nothing', async () => {
    let requests = 0

    await mountMembers([
      getPreviewRosterMockHandler200(() => {
        requests += 1

        return CHANGE
      }),
    ])

    await fill(/every student/i, 'a@school.example bob', /preview/i)

    expect(page().getByRole('alert').textContent).toContain('bob')
    expect(requests).toBe(0)
  })

  it('gives many addresses a staff role', async () => {
    let sent: StaffCreate | undefined

    await mountMembers([
      getAddStaffMockHandler200(async ({ request }) => {
        sent = StaffCreate.parse(await request.json())

        return { added: ['s@school.example'], raised: [], unchanged: [] }
      }),
    ])

    await fill(/of staff/i, 's@school.example\nt@school.example', /add/i)

    expect(sent).toEqual({
      emails: ['s@school.example', 't@school.example'],
      role: 'Staff',
    })
  })
})
