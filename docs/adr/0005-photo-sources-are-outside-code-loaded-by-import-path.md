# An institution's photo source is outside code that an import path names

An institution can show its own photos of people, such as ID card photos. The
code that gets a photo is not in this repo. Each institution writes its own
source, in its own package or file. The setting `PHOTO_SOURCE` names the source
as an import path, `module:callable`, in the same form as the app that uvicorn
runs. When the setting is empty, the app has no photo source. It then shows the
picture from the OpenID Connect provider.

Institutions get photos in very different ways. One institution needs two
lookups: from the username to an ID number in a directory, and then from the ID
to the photo in a database. Another gets the photo from its provider's API with
the sign-in access token. A third gets the ID as a claim. No set of settings
holds all of these shapes, so each institution writes code. That code holds
details that are true only for one institution, such as host names, schemas, and
drivers. These do not belong in a repo that each institution shares.

The app calls the callable once, at startup, with no arguments. The callable
reads its own settings and returns the source. When the import or the callable
fails, the app does not start. The source takes the identity from the sign-in:
the verified claims and the access token. It returns the person's photo, or
nothing when the person has no photo to show. The interface is structural, so a
source does not need to import this repo.

## Considered Options

- **A registry in this repo.** A table maps a short name to each institution's
  module. Each institution's code, host names, and drivers are then in the
  shared repo. Each new institution needs a change to this repo.
- **Entry points.** A package declares its source in its metadata, under a group
  name, and the setting gives a short name. Entry points find all the plugins
  that are installed. A deployment uses one source, and its operator knows
  which. The setting would also no longer name the code that runs: to find it,
  read the installed package's metadata. Each source must be a package, so a
  single file does not work.
- **A pipeline in the settings.** Settings choose the steps, such as an LDAP
  search for an ID and then an SQL query for the photo. The settings must then
  describe filters, queries, drivers, and how the steps chain. A source that
  does not fit the steps, such as a provider's photo API, still needs code.
- **A claim from the provider.** Some providers do not give the ID that the
  photo database needs. A claim also does not hold the photo.

## Consequences

- The image of this repo holds no driver for an institution's database or
  directory. A deployment that needs one builds its own image on top, and
  installs its source and the source's drivers there.
- The interface of a source is a public API. Code outside this repo depends on
  it. A change to it breaks each deployment that has a source.
- This repo cannot test an institution's source. Its tests use a fake source.
- The `.env` of a deployment names the code that runs.
- If a module is renamed, the setting must change too.
- If the app gets more hooks for each institution, one entry point for each
  institution could register all of them. That changes how the app loads a
  source, but not the interface of a source.
