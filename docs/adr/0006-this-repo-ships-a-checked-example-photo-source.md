# This repo ships an example photo source, and checks it

A photo source is code outside this repo (ADR 0005). To write one, an
institution copies the example photo source in `examples/photo-source/`. The
example is a complete package with a deployment: a source that reads photos from
files, its tests, a `Dockerfile`, and compose files for the production and the
development stack. A check of this repo builds the example on the backend image
of this repo, loads the app with the example as its source, and fetches a photo
through the source that the app loaded. The guide to photo sources links to the
example's files, and does not copy them.

An institution's source depends on the interface of a source, on the backend
image, and on the compose files of this repo. A change to any of these can break
each deployment that has a source. When the example is checked here, the change
that breaks it fails its own check.

## Considered Options

- **Snippets in the guide only.** No check runs them, so they drift from the
  code that they show.
- **A template repo of its own.** GitHub can make a new repo from it with one
  click. Its check must get this repo, and it runs only when the template
  changes or on a schedule. A change here that breaks the template does not fail
  in this repo, and someone learns of it later.

## Consequences

- The check builds Docker images, so it is slow, and it runs only with the
  checks that run code.
- The example is a package of this repo, with its own checks and CI job. It must
  follow the rules of this repo, as all code here does.
- The example cannot show the drivers or the details of a real institution. Its
  source reads files, so the check needs no outside service.
- To start, an institution copies the folder. Changes here later do not reach
  the copy. The institution's own CI must check its source against this repo.
