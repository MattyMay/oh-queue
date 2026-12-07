# Users are never deleted; erase a user by clearing their personal data

The app never deletes a user. Entries and their history refer to users: as the
student, the helper, and the actor of each change. If a user is deleted, that
history loses facts or must go too. Access to a course comes from a membership,
so a user who leaves a course loses its membership, not their user record. When
a person asks to be erased, clear their personal data, such as their email
address and name, and keep the record. The database holds the rule: each foreign
key to a user refuses a delete while a row refers to that user.

## Considered Options

- **Delete with cascades.** A delete removes the user's memberships and entries.
  But the events that the user made as staff refer to other students' entries,
  so these must go too, or the delete fails. Either way, history is lost.
- **A deleted flag.** A user row gets a `deleted_at` column. No feature needs
  it: the memberships already control access. Each query that finds users must
  also test the flag, and a query that does not shows deleted users. A deleted
  user who signs in again also needs a rule.
- **A trigger that refuses each delete.** It refuses even the delete of a user
  that nothing refers to, which loses nothing. The tests clear each table with
  `DELETE`, and a trigger stops that.

## Consequences

- The history of an entry stays complete.
- A user that nothing refers to can still be deleted.
- Erasure is a change to a user row, not a delete. The app has no way to do it
  yet.
