# Architecture decision records

Each file records one decision that spans the code, and that a contributor could
try to reverse. Every file here is true now. This folder is not a log: git holds
the history.

## Write an ADR

Name the file with the next number and a short title, such as
`0002-queues-close-on-their-own.md`. Give the title as a statement of the
decision. Then write three parts:

- What was chosen, and why.
- **Considered Options**: each option that was refused, and why.
- **Consequences**: what follows from the decision, good and bad.

## Change a decision

When a detail changes but the decision holds, edit the ADR.

When the decision itself changes, its title is no longer true. Write a new ADR,
and delete the old one in the same commit. Put the old decision in the
Considered Options of the new ADR, and say why it no longer holds. Give the
reason for the change in the commit message.

Do not use a number again.
