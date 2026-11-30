import type { UserPublic } from '@/api/generated/schemas'

/**
 * Name a user for people to read.
 *
 * @param user The user.
 * @returns The user's full name, or their address when they have no name.
 */
export function personName(user: UserPublic): string {
  const name = `${user.first_name} ${user.last_name}`.trim()

  return name === '' ? user.email : name
}
