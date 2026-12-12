# Provide a photo source

oh-queue can show a photo of each user from your institution, such as an ID card
photo. To get the photos, you write a _photo source_: a small piece of Python
code. Each time a person signs in, oh-queue gives your source what the sign-in
provider said about the person. Your source returns their photo.

oh-queue does not include any institution's source. You keep yours outside this
repo, and tell oh-queue its name in the setting `PHOTO_SOURCE`.
[ADR 0005](adr/0005-photo-sources-are-outside-code-loaded-by-import-path.md)
says why.

## Which picture oh-queue shows

For each user, oh-queue shows the first of these that it has, and that loads:

1. the user's photo from the photo source
2. the picture in the provider's `picture` claim
3. the user's initials

A user has no photo when oh-queue has no photo source, or when the source found
no photo for them.

## What oh-queue does with a source

1. At startup, oh-queue reads `PHOTO_SOURCE`, such as `school_photos:build`. It
   imports the module before the colon, and calls the function after it. When
   the import or the call fails, oh-queue does not start.
2. After each sign-in, oh-queue calls the source's `fetch` with what the sign-in
   provider gave: the claims, and the access token. It calls `fetch` after it
   answers the sign-in, so a slow source does not delay the user.
3. oh-queue stores the photo that `fetch` returns. When `fetch` returns `None`,
   oh-queue removes the stored photo. When `fetch` raises, oh-queue keeps the
   stored photo, and logs the error with its traceback in the backend's log.
4. oh-queue lets the user, staff of each course the user is a member of, and
   super users see the photo.

## Write the source

[`apps/backend/app/core/photos.py`](../apps/backend/app/core/photos.py) states
the full contract. The example's
[`source.py`](../examples/photo-source/src/school_photos/source.py) is a
complete source. Your code must:

- Have a function that takes no arguments and returns the source.
- Give the source an `async` method `fetch(sign_in)`. `sign_in.claims` holds the
  claims, and `sign_in.access_token` holds the access token.
- Make `fetch` return an object with `data` (the image as `bytes`) and
  `content_type` (`image/jpeg`, `image/png`, or `image/webp`).
- Find the person from the claims. Which claims arrive depends on your provider,
  and on the scopes that oh-queue asks for: `openid`, `email`, and `profile`.
  The example uses `preferred_username`. If the claims do not hold what you
  need, use the access token to ask your provider.
- Make `fetch` return `None` when the person has no photo to show, and raise
  when it cannot answer, such as when your database is down.
- Not block the event loop. Run a blocking driver with `asyncio.to_thread`.
- Read its own settings, such as host names and passwords, from environment
  variables. Your source shares the backend's environment with oh-queue, so
  start each name with a prefix of your own, such as `SCHOOL_PHOTOS_`.

Your code does not import oh-queue. oh-queue accepts any object of the right
shape.

## Install it in the backend

oh-queue runs your source in its backend container. For the source to work
there:

- The backend's Python must be able to import your module, with each library
  that it uses, such as a database driver.
- The backend's environment must have `PHOTO_SOURCE` and your source's settings.
- The backend container must be able to reach what your source reads, such as a
  database, a directory server, or files.

oh-queue's backend image has only oh-queue's own libraries. The usual way to add
your code is to build an image on top of it, and add your code and its libraries
there. Install each library at the version and the hash in your lockfile, so
that a review of your lockfile decides what runs beside your secrets.

The production stack gives the backend only the settings that
`docker-compose.prod.yml` names. So your deployment must change the backend
service: its image, its environment, and any files it mounts. A compose file of
your own, merged onto oh-queue's, does this without a change to oh-queue's
files.

Any setup that meets these needs works. The example below is a setup that is
known to work. Each change to oh-queue must pass a check that builds the example
with that change, and fetches a photo through it.

## Start from the example

[`examples/photo-source/`](../examples/photo-source/) is a complete photo
source, with a deployment that meets the needs above. Its source reads each
person's photo from a file named by their username. If you do not want to design
your own setup, follow these steps, and fill in your own source.

1. Copy the folder to a new repo, `school-photos`. Clone it next to your
   oh-queue checkout, so that the two folders share a parent. The example's
   compose files find your repo at `../school-photos`.
2. If you name your repo or package something else, replace `school-photos` and
   `school_photos` in each file of the copy.
3. Replace the code in
   [`source.py`](../examples/photo-source/src/school_photos/source.py) and
   [`settings.py`](../examples/photo-source/src/school_photos/settings.py) with
   your own, and replace the tests. Add your libraries with `uv add`, which
   updates `pyproject.toml` and `uv.lock`. If they need system libraries,
   install them in the `Dockerfile`.
4. If your source does not read files, remove the `photos` mount from both of
   your compose files.
5. Copy `.env.example` to `.env`, and set your settings there.
6. Remove `check.config.json`. Only oh-queue's checks read it.
7. Start the stack from the oh-queue checkout, with oh-queue's compose file
   first and yours second:

   ```bash
   docker compose -f docker-compose.prod.yml -f ../school-photos/docker-compose.prod.yml up -d --build
   ```

   Give both files to every later command, such as `logs` and `exec`. To skip
   the flags, set
   `COMPOSE_FILE=docker-compose.prod.yml:../school-photos/docker-compose.prod.yml`
   in oh-queue's `.env`. For oh-queue's development stack, do the same with the
   two `docker-compose.yml` files. oh-queue fetches a photo only after a sign-in
   through the provider, with the sign-in button. The `dev_user` cookie skips
   the provider, so it fetches no photo.

The example's [`Dockerfile`](../examples/photo-source/Dockerfile) installs your
package on top of oh-queue's backend image. Its
[`docker-compose.prod.yml`](../examples/photo-source/docker-compose.prod.yml)
and [`docker-compose.yml`](../examples/photo-source/docker-compose.yml) change
oh-queue's compose files of the same names. Their comments say why each entry is
there.

## Test your source

- Test your source as you test any Python code. The example's tests run with
  `uv run pytest`.
- To check your source in oh-queue's backend image, run the example's
  `check_image.py` in your CI, with an oh-queue checkout. It builds oh-queue
  with your source, and fetches a photo through oh-queue's app:

  ```bash
  uv run python check_image.py ../oh-queue
  ```

  It puts one photo in a photo directory for the fetch. If your source gets
  photos another way, change the check to give your source what it reads, such
  as a fake server.
