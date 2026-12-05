# An entry has one student; teams sit beside entries

Students often get help as a team. But an entry belongs to one student, and it
has no link to a team. A team is a separate record of a course, which admins
make and change. The queue rules count a student's current teammates as the
student: two teammates cannot have open entries in the same queue, and cooldown,
priority, and the limit on open entries in more than one queue all count
teammates' entries. We chose this because teams change at any time and the app
must not know about projects. A single student per entry keeps the entry, its
history, and its chat simple.

## Considered Options

- **Entries with members.** An entry lists every student it helps. The history
  then shows each student who got help. But each rule must handle a set of
  students, and a team change during a wait has no clear meaning.
- **Teams on the entry.** An entry records the team that made it. Old entries
  then point to teams that no longer exist, and rules must choose between the
  old team and the current team.

## Consequences

- The history shows only the student who made the entry, not the teammates who
  were helped with them.
- A rule uses the team as it is now. When a student moves to a new team, the
  help that the old team got no longer counts for them.
- A change to a team does not close or refuse an open entry. The rules apply
  only when a student joins.
