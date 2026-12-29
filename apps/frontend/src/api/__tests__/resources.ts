import {
  courseLinks,
  entryLinks,
  memberLinks,
  queueLinks,
} from '@/api/__tests__/links'
import type {
  CoursePublic,
  EntryPublic,
  MemberPublic,
  MePublic,
  QueuePublic,
  UserPublic,
} from '@/api/generated/schemas'

/**
 * Build a user, such as an entry's student.
 *
 * @param changes The fields that differ from the default. By default, the
 * user has a name, no picture, and is not a super user.
 */
export function user(changes: Partial<UserPublic> = {}): UserPublic {
  return {
    id: 1,
    email: 'tester@example.test',
    first_name: 'Test',
    last_name: 'Er',
    picture_url: null,
    is_superuser: false,
    ...changes,
  }
}

/**
 * Build the signed-in user.
 *
 * @param changes The fields that differ from the default. By default, the
 * user is that of `user()`, and has no photo.
 */
export function me(changes: Partial<MePublic> = {}): MePublic {
  return {
    ...user(),
    links: { self: { href: '/api/v1/auth/me', method: 'GET' }, photo: null },
    ...changes,
  }
}

/**
 * Build a course.
 *
 * @param changes The fields that differ from the default. By default, the
 * reader is a student, and the links offer no action.
 */
export function course(changes: Partial<CoursePublic> = {}): CoursePublic {
  const id = changes.id ?? 7

  return {
    id,
    name: 'EECS 280',
    timezone: 'America/Detroit',
    role: 'Student',
    links: courseLinks(id),
    ...changes,
  }
}

/**
 * Build a queue.
 *
 * @param changes The fields that differ from the default. By default, the
 * queue is open and has no hours, and the links offer no action.
 */
export function queue(changes: Partial<QueuePublic> = {}): QueuePublic {
  const id = changes.id ?? 5
  const courseId = changes.course_id ?? 7

  return {
    id,
    course_id: courseId,
    name: 'Lab',
    fields: { description: 'required', location: 'off', meeting_link: 'off' },
    hours_source: null,
    open: true,
    open_by_hours: false,
    next_change: null,
    links: queueLinks(id, courseId),
    ...changes,
  }
}

/**
 * Build a member of a course.
 *
 * @param changes The fields that differ from the default. By default, the
 * member is a student, and the links offer no action.
 */
export function member(changes: Partial<MemberPublic> = {}): MemberPublic {
  const courseId = changes.course_id ?? 7
  const person = changes.user ?? user()

  return {
    course_id: courseId,
    user: person,
    role: 'Student',
    links: memberLinks(courseId, person.id),
    ...changes,
  }
}

/**
 * Build an entry.
 *
 * @param changes The fields that differ from the default. By default, the
 * entry waits, and the links offer no action.
 */
export function entry(changes: Partial<EntryPublic> = {}): EntryPublic {
  const id = changes.id ?? 10
  const queueId = changes.queue_id ?? 5

  return {
    id,
    queue_id: queueId,
    student: user(),
    description: 'Segfault in P2',
    location: null,
    meeting_link: null,
    status: 'waiting',
    helper: null,
    outcome: null,
    pinned: false,
    priority: 0,
    joined_at: '2026-11-30T15:00:00Z',
    links: entryLinks(id, queueId),
    ...changes,
  }
}
