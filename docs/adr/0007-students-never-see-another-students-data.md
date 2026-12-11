# Students never see another student's data

A student sees their own open entry and its place in the queue. Of the other
entries, a student sees only counts: how many wait, and how many are being
helped. No queue or course setting shows more. A student sees nothing about who
helps an entry, which staff members help now, or how long help takes. When an
entry goes ahead of the student's own, the student sees that their place
changed, but not why.

The server computes each count from the same rows that staff read. The client
reads the counts again after each change, and does not change a count itself.
Then a student sees the state that the server and staff see.

## Considered Options

- **A queue setting that shows names.** A course could choose to show the names
  of the students who wait. It is the only option that shows one student's data
  to another. It also gives the student view a second shape, which the API, the
  tests, and the UI must each handle. No course has asked for it.
- **Anonymous rows with an id for each entry.** The client could track each row,
  and animate it. Entry ids are sequential, so they show how many entries the
  app holds. A student who knows the id of a friend's entry can follow it. The
  counts are enough to draw the rows and to animate them.
- **The helper and the length of help on each entry.** This shows the queue's
  speed. But it shows a number about one staff member to the students, live. It
  puts pressure on staff to end help early.
- **The reason when an entry goes ahead.** A pin or a priority can show a fact
  about the student, such as an accommodation.

## Consequences

- The student view of the entries holds no data about another student. A new
  field on an entry does not reach students.
- The UI draws the other entries from the counts. It cannot tell which entry
  changed. When two changes arrive together, an animation can show the wrong
  change. The next read shows the correct state.
- A student can see that an entry went ahead of theirs, and can ask staff why.
