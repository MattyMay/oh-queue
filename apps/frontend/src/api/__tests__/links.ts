import type {
  CourseLinksPublic,
  CoursesLinksPublic,
  EntriesLinksPublic,
  EntryLinksPublic,
  LinkPublic,
  MemberLinksPublic,
  MembersLinksPublic,
  QueueLinksPublic,
  QueuesLinksPublic,
} from '@/api/generated/schemas'

type EntryAction = Exclude<keyof EntryLinksPublic, 'self' | 'queue'>

type QueueAction = Exclude<
  keyof QueueLinksPublic,
  'self' | 'course' | 'entries' | 'changes' | 'schedules'
>

type CourseAction = Exclude<keyof CourseLinksPublic, 'self' | 'queues'>

type UserAction = Exclude<keyof CoursesLinksPublic, 'self'>

/**
 * Build the links of an entry that offers only the given actions.
 *
 * @param entryId The entry.
 * @param queueId The entry's queue.
 * @param offered The actions the reader may take.
 */
export function entryLinks(
  entryId: number,
  queueId: number,
  ...offered: EntryAction[]
): EntryLinksPublic {
  const at = (action: EntryAction) =>
    offer(offered, action, `/api/v1/entries/${entryId}/${action}`)

  const actions: Record<EntryAction, LinkPublic | null> = {
    read_events: at('read_events'),
    edit: at('edit'),
    leave: at('leave'),
    start_help: at('start_help'),
    stop_help: at('stop_help'),
    hand_off: at('hand_off'),
    close: at('close'),
    pin: at('pin'),
    unpin: at('unpin'),
  }

  return {
    self: read(`/api/v1/entries/${entryId}`),
    queue: read(`/api/v1/queues/${queueId}`),
    ...actions,
  }
}

/**
 * Build the links of a queue that offers only the given actions.
 *
 * @param queueId The queue.
 * @param courseId The queue's course.
 * @param offered The actions the reader may take.
 */
export function queueLinks(
  queueId: number,
  courseId: number,
  ...offered: QueueAction[]
): QueueLinksPublic {
  const at = (action: QueueAction) =>
    offer(offered, action, `/api/v1/queues/${queueId}/${action}`)

  const actions: Record<QueueAction, LinkPublic | null> = {
    join: at('join'),
    open: at('open'),
    close: at('close'),
    add_schedule: at('add_schedule'),
    read_calendar: at('read_calendar'),
    set_calendar: at('set_calendar'),
    sync_calendar: at('sync_calendar'),
    delete_calendar: at('delete_calendar'),
    edit: at('edit'),
    delete: at('delete'),
  }

  return {
    self: read(`/api/v1/queues/${queueId}`),
    course: read(`/api/v1/courses/${courseId}`),
    entries: read(`/api/v1/queues/${queueId}/entries`),
    changes: read(`/api/v1/queues/${queueId}/changes`),
    schedules: read(`/api/v1/queues/${queueId}/schedules`),
    ...actions,
  }
}

/**
 * Build the links of a course that offers only the given actions.
 *
 * @param courseId The course.
 * @param offered The actions the reader may take.
 */
export function courseLinks(
  courseId: number,
  ...offered: CourseAction[]
): CourseLinksPublic {
  const at = (action: CourseAction) =>
    offer(offered, action, `/api/v1/courses/${courseId}/${action}`)

  const actions: Record<CourseAction, LinkPublic | null> = {
    add_queue: at('add_queue'),
    members: at('members'),
    add_member: at('add_member'),
    add_staff: at('add_staff'),
    preview_roster: at('preview_roster'),
    set_roster: at('set_roster'),
    delete: at('delete'),
  }

  return {
    self: read(`/api/v1/courses/${courseId}`),
    queues: read(`/api/v1/courses/${courseId}/queues`),
    ...actions,
  }
}

/**
 * Build the links of a member that offers only the given actions.
 *
 * @param courseId The course.
 * @param memberId The member's user.
 * @param offered The actions the reader may take.
 */
export function memberLinks(
  courseId: number,
  memberId: number,
  ...offered: Exclude<keyof MemberLinksPublic, 'self' | 'course'>[]
): MemberLinksPublic {
  const href = `/api/v1/courses/${courseId}/members/${memberId}`

  return {
    self: read(href),
    course: read(`/api/v1/courses/${courseId}`),
    change_role: offer(offered, 'change_role', href),
    remove: offer(offered, 'remove', href),
  }
}

/**
 * Build the links of the members of a course.
 *
 * @param courseId The course.
 */
export function membersLinks(courseId: number): MembersLinksPublic {
  return {
    self: read(`/api/v1/courses/${courseId}/members`),
    course: read(`/api/v1/courses/${courseId}`),
  }
}

/**
 * Build the links of the reader's courses, offering only the given actions.
 *
 * @param offered The actions the reader may take.
 */
export function coursesLinks(...offered: UserAction[]): CoursesLinksPublic {
  return {
    self: read('/api/v1/courses'),
    create_course: offer(offered, 'create_course', '/api/v1/courses'),
  }
}

/**
 * Build the links of the queues of a course.
 *
 * @param courseId The course.
 */
export function queuesLinks(courseId: number): QueuesLinksPublic {
  return {
    self: read(`/api/v1/courses/${courseId}/queues`),
    course: read(`/api/v1/courses/${courseId}`),
  }
}

/**
 * Build the links of the open entries of a queue.
 *
 * @param queueId The queue.
 */
export function entriesLinks(queueId: number): EntriesLinksPublic {
  return {
    self: read(`/api/v1/queues/${queueId}/entries`),
    queue: read(`/api/v1/queues/${queueId}`),
  }
}

/** Build a link that reads a resource. */
function read(href: string): LinkPublic {
  return { href, method: 'GET' }
}

/** Build the link of an action, or null when it is not offered. */
function offer<A extends string>(
  offered: readonly A[],
  action: A,
  href: string,
): LinkPublic | null {
  return offered.includes(action) ? { href, method: 'POST' } : null
}
