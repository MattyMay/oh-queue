# Provide a photo source

oh-queue can show a photo of each user from your institution, such as an ID card
photo. To get these photos, oh-queue calls a _photo source_: Python code that
you provide. Each time a user signs in, oh-queue passes the photo source what
the sign-in provider said about the user. The photo source returns the user's
photo, and oh-queue stores it.

Your photo source lives outside this repo.
[ADR 0005](adr/0005-photo-sources-are-outside-code-loaded-by-import-path.md)
says why.

To start from code that works, go to
[Start from the example](#start-from-the-example). The sections before it
describe what any photo source needs.

## Which picture oh-queue shows

For each user, oh-queue shows the first of these that exists and loads:

1. the photo that the photo source returned
2. the picture in the sign-in provider's `picture` claim
3. the user's initials

The first is visible only to the user, to staff of each course that the user is
a member of, and to super users.

## What a photo source must provide

oh-queue finds your photo source through the setting `PHOTO_SOURCE`. Its value
has the form `module:callable`, such as `school_photos:build`. When oh-queue
starts, it imports the module and calls the callable with no arguments. The
callable must return the photo source: an object with a `fetch` method. If any
of this fails, oh-queue does not start.

The types of the objects below are in
[`apps/backend/app/core/photos.py`](../apps/backend/app/core/photos.py). Your
code does not need to import them. Any object with the right attributes works.

### The `fetch` method

```python
async def fetch(self, sign_in): ...
```

oh-queue calls `fetch` after each sign-in. The `sign_in` argument has two
attributes:

- `claims`: a `dict` of the claims from the sign-in provider's userinfo
  endpoint. oh-queue asks the provider for the scopes `openid`, `email`, and
  `profile`. The provider decides which claims to send for them.
- `access_token`: the token that the sign-in provider issued for this user, as a
  `str`. It is useful only if your photos come from the provider's own API. The
  token allows only what the three scopes above allow. Credentials for any other
  system, such as a database password, belong in your photo source, which
  oh-queue builds once at startup.

The result of `fetch` decides what happens to the photo that oh-queue has stored
for the user:

| Result of `fetch`      | What oh-queue does                                   |
| ---------------------- | ---------------------------------------------------- |
| It returns a photo     | Stores the new photo in place of the old one         |
| It returns `None`      | Removes the stored photo                             |
| It raises an exception | Keeps the stored photo, and logs the error traceback |

oh-queue answers the sign-in before it calls `fetch`, so a slow `fetch` does not
delay the user. However, `fetch` runs on the backend's event loop. If `fetch`
makes a blocking call, such as with a synchronous database driver, the backend
handles no other request until that call returns. `asyncio.to_thread` runs a
blocking call without this effect.

### The photo

The photo that `fetch` returns is an object with two attributes:

- `data`: the content of the image file, as `bytes`.
- `content_type`: `image/jpeg`, `image/png`, or `image/webp`. oh-queue treats
  any other value as if `fetch` raised an exception.

## What the deployment must provide

Your photo source runs inside oh-queue's backend container. The container needs:

- **Your code and its libraries.** The backend's Python must be able to import
  the module that `PHOTO_SOURCE` names, and each library that the module uses.
  The backend image includes only the libraries that oh-queue uses.
- **The settings.** The container's environment must have `PHOTO_SOURCE`, and
  any variables that your code reads. oh-queue reads its own settings from the
  same environment, so a variable with the same name as an oh-queue setting
  changes that setting too.
- **Access to the photos.** The container must be able to reach the place that
  your code gets photos from, such as a database or a directory.

To set `PHOTO_SOURCE` in oh-queue's `.env` is not enough: oh-queue's compose
files do not pass it to the backend container. You can add it, and the rest of
this list, in a compose file of your own that Docker Compose merges onto
oh-queue's. The example works this way.

## Start from the example

[`examples/photo-source/`](../examples/photo-source/) is a complete photo source
that you can run, and then change into your own. It reads each user's photo from
a file. oh-queue's checks build the example and fetch a photo through it, so the
example works with the version of oh-queue that you copy it from.

The example has these parts:

- [`src/school_photos/`](../examples/photo-source/src/school_photos/) is the
  photo source.
- [`Dockerfile`](../examples/photo-source/Dockerfile) adds the photo source and
  its libraries to oh-queue's backend image.
- [`docker-compose.yml`](../examples/photo-source/docker-compose.yml) and
  [`docker-compose.prod.yml`](../examples/photo-source/docker-compose.prod.yml)
  change the backend service in oh-queue's compose files of the same names.
- [`check_image.py`](../examples/photo-source/check_image.py) builds oh-queue's
  backend with the photo source, and fetches a photo through the app.

### Run the example

These steps use oh-queue's development stack. The stack needs a sign-in
provider: set the `OIDC_` settings in oh-queue's `.env`, as its comments
describe. The provider must send the `preferred_username` claim, which the
example uses to find a user's photo.

1. From the root of your oh-queue checkout, copy the example to a folder next to
   the checkout, and create the example's `.env`:

   ```bash
   mkdir ../school-photos
   git archive HEAD:examples/photo-source | tar -x -C ../school-photos
   cp ../school-photos/.env.example ../school-photos/.env
   ```

   The folder must have the name `school-photos`, because the example's compose
   files use that path.

2. Create the folder `../school-photos/photos`, and put a photo of yourself in
   it. Name the file with your `preferred_username` in lowercase, and the
   extension `.jpg`, `.png`, or `.webp`. For example, the photo of the user
   `jdoe` is `jdoe.jpg`.
3. Start the stack from the oh-queue checkout, with both compose files:

   ```bash
   docker compose -f docker-compose.yml -f ../school-photos/docker-compose.yml up --build
   ```

4. Open http://localhost:5173, and sign in with the sign-in button. The
   `dev_user` cookie does not work here: it skips the sign-in provider, so
   oh-queue does not call `fetch`.
5. Reload the page. Your photo shows in the user menu. If it does not, look for
   an error from `fetch` in the backend's log.

### Change the example into your own

- **The code.** Replace the code in `src/school_photos/`. The `Dockerfile`
  installs the libraries that `pyproject.toml` and `uv.lock` name. After each
  change, run the `up --build` command again, because the code is part of the
  image.
- **The settings.** Put the variables that your code reads in your copy's
  `.env`. The example's compose files pass every variable in that file to the
  backend.
- **The names.** To use another name for the folder or the module, replace
  `school-photos` and `school_photos` in every file of your copy.
- **The parts you may not need.** The `photos` volume in both compose files is
  only for code that reads photos from files. `check.config.json` is only for
  oh-queue's checks. `check_image.py` is optional, and as written it works only
  with code that reads photos from files.

### Run it in production

Use the production compose files in place of the development ones, again from
the oh-queue checkout:

```bash
docker compose -f docker-compose.prod.yml -f ../school-photos/docker-compose.prod.yml up -d --build
```

Every other `docker compose` command for this stack, such as `logs` or `exec`,
needs the same two `-f` flags. To leave the flags out, name both files in
oh-queue's `.env` instead:

```bash
COMPOSE_FILE=docker-compose.prod.yml:../school-photos/docker-compose.prod.yml
```
