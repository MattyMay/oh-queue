# Built-in entry fields are columns, and each queue sets which it asks for

An entry has built-in fields, such as a description, a location, and a meeting
link. The app defines the set, and it can grow. Each queue sets each field to
required, optional, or off. The value of a field is a nullable column on the
entry, and null means that the student gave no value. The setting of a field is
a column on the queue.

The app knows what each built-in field means. For example, staff follow a
meeting link, so it must be an `http` or `https` URL. A column gives each field
its own type and limits, and each queue always has one setting for each field.

A new field is built in when the app must know what it means, or when it is
useful to most courses. A field that only one course needs is not built in.

A queue has no mode, such as remote or in person. The UI offers presets, which
only fill in the settings. The server does not know which preset was used.

The settings apply when a student joins, and when they edit their entry. The
server refuses an entry that has no value for a required field, or that gives a
value for a field that is off. A change to a setting does not change or close an
open entry.

## Considered Options

- **A mode on each queue.** The mode could disagree with the settings. A queue
  that is both remote and in person would need a mode of its own.
- **A row for each setting.** A new built-in field needs a column on the entry,
  and so a migration, in any case. Rows add a join, and a case where the row is
  missing.
- **JSON for the settings and the values.** It needs no migration for a new
  field. But the database no longer checks the type or the length of a value.
- **Every field as a question that staff write.** One shape holds every field.
  But the app then cannot tell which answer is the meeting link, and cannot
  check it or show it as a link.

## Consequences

- A new built-in field needs a migration and a release. It starts as off in the
  queues that exist, so that they do not change.
- Questions that staff write can come later, in tables of their own beside these
  columns. To put questions and built-in fields in one order that staff choose
  would need more work.
- The database cannot refuse an entry that has no value for a required field,
  because the setting is on another table. The service checks it.
- An open entry can have no value for a field that is now required, or a value
  for a field that is now off. Staff still see that value, and an edit does not
  change it.
- A form can be out of date when staff change a setting. The server then refuses
  the request with a conflict, and the student must fill in the new form.
- A queue cannot ask for at least one of two fields, such as a location or a
  meeting link. It can only make both optional.
