# Contributing

This file says how a change gets from an idea to `main`. The [README](README.md)
says how to set up and run the project.

## Using LLMs

You're welcome to use LLMs however you like to work on the code. You do not have
to disclose it. Instructions and guidelines for agents are in `AGENTS.md` files
at the project root, in each app directory, and in the `e2e/` directory. These
can also be used for your reference, but they're verbose and designed for
agents. These files should rarely change.

You must understand any change you propose. Write commit messages and PR
descriptions yourself.

### Early commit history and LLM use

If you look at the early commit history, you'll notice that AI was used
extensively to write commit messages and PR descriptions. Now that this project
is accepting outside contributions, the policy has changed and both maintainers
and individual contributors are expected to follow it.

## Before you start

Changes from non-maintainers should reference an issue. If there doesn't already
exist an issue that your change addresses, create one first and mention that
you'd like to open a PR that resolves it. This allows us to discuss solutions
before you spend time on your implementation. Trivial fixes, such as typos, do
not require an issue.

For design decisions, make sure you read through the
[decision records](docs/adr/README.md) to see if what you're proposing has
already been discussed.

## Open a pull request

Fork the repo, and branch off of `main`. In your PR description, include:

- A link to the issue that your PR addresses.
- A description of what your change is.
- When warranted (use your judgement), an explanation for your approach and/or
  any design decisions.

Your change should include:

- Regression test(s) for bug fixes.
- Backend/frontend unit test(s) and/or e2e test(s) when relevant.

Rebase to update your branch, when necessary. Do not merge `main` into it.

Make sure the CI checks pass locally. Run `npm run check` at the project root
while the development stack is running. Running `npm run fix` can fix some
formatting issues.

## Review

Each PR requires an approval from a reviewer. If your PR is marked
ready-for-review, a maintainer will treat it as such. If your PR still needs
work before you'd like it to be reviewed, convert it to a draft.

If you are unable to answer questions about your PR, it may be closed. You can
always re-open it if and when you'll be available to explain your changes.
