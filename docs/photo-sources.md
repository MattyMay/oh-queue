# Provide a photo source

oh-queue can show a photo of each user from your institution, such as an ID card
photo, in place of the picture from the sign-in provider. You write the code
that gets the photo, the _photo source_, in a package of your own. oh-queue
loads it by name, from the setting `PHOTO_SOURCE`.
[ADR 0005](adr/0005-photo-sources-are-outside-code-loaded-by-import-path.md)
says why.

## Which picture oh-queue shows

For each user, oh-queue shows the first of these that it has, and that loads:

1. the user's photo from the photo source
2. the picture in the provider's `picture` claim
3. the user's initials

This order holds with or without a photo source. A user has no photo when
oh-queue has no photo source, or when the source found no photo for them.

## What oh-queue does with a source

1. At startup, oh-queue reads `PHOTO_SOURCE`, such as `school_photos:build`. It
   imports the module before the colon, and calls the function after it. When
   the import or the call fails, oh-queue does not start.
2. After each sign-in, oh-queue calls the source's `fetch` with what the sign-in
   provider gave: the claims, and the access token. It calls `fetch` after it
   answers the sign-in, so a slow source does not delay the user.
3. oh-queue stores the photo that `fetch` returns. When `fetch` returns `None`,
   oh-queue removes the stored photo. When `fetch` raises, oh-queue keeps the
   stored photo, and logs the error.
4. oh-queue lets the user, staff of each course the user is a member of, and
   super users see the photo.

## What your source must do

`apps/backend/app/core/photos.py` states the full contract. Your package must:

- Have a function that takes no arguments and returns the source.
- Read its own settings, such as host names and passwords, from environment
  variables. The source shares the backend's environment with oh-queue, so start
  each name with a prefix of your own, such as `SCHOOL_PHOTOS_`. The example's
  [`settings.py`](../examples/photo-source/src/school_photos/settings.py) does
  this with pydantic-settings.
- Give the source an `async` method `fetch(sign_in)`. `sign_in.claims` holds the
  claims, and `sign_in.access_token` holds the access token.
- Make `fetch` return an object with `data` (the image as `bytes`) and
  `content_type` (`image/jpeg`, `image/png`, or `image/webp`).
- Make `fetch` return `None` when the person has no photo to show, and raise
  when it cannot answer, such as when your database is down.
- Not block the event loop. Run a blocking driver with `asyncio.to_thread`.

Your package does not import oh-queue. oh-queue accepts any object of the right
shape.

## Start from the example

[`examples/photo-source/`](../examples/photo-source/) is a complete photo
source, with its deployment. Its source reads each person's photo from a file,
`<username>.jpg`, `.png`, or `.webp`. A check of this repo builds it and fetches
a photo with it, so it works with the current oh-queue.

1. Copy the folder to a new repo, `school-photos`. Clone it next to your
   oh-queue checkout, so that the two folders share a parent.
2. If you name your repo or package something else, replace `school-photos` and
   `school_photos` in each file of the copy.
3. Replace the code in
   [`source.py`](../examples/photo-source/src/school_photos/source.py) and
   [`settings.py`](../examples/photo-source/src/school_photos/settings.py) with
   your own, and replace the tests. Add your drivers to `pyproject.toml`. If
   your source needs system libraries, install them in the `Dockerfile`.
4. If your source does not read files, remove the `photos` mount from both of
   your compose files.
5. Copy `.env.example` to `.env`, and set your settings there.

The [`Dockerfile`](../examples/photo-source/Dockerfile) installs your package on
top of oh-queue's backend image. Each compose file has the name of the oh-queue
compose file that it changes:
[`docker-compose.prod.yml`](../examples/photo-source/docker-compose.prod.yml)
for the production stack, and
[`docker-compose.yml`](../examples/photo-source/docker-compose.yml) for the
development stack. Each builds the backend from your `Dockerfile`, and gives it
`PHOTO_SOURCE` and your settings. Their comments say why each entry is there.

## Deploy your source

Start the stack from the oh-queue checkout, with oh-queue's compose file first
and your file of the same name second:

```bash
docker compose -f docker-compose.prod.yml -f ../school-photos/docker-compose.prod.yml up -d --build
```

Compose merges your file onto oh-queue's. Give both files to every later
command, such as `logs` and `exec`. To skip the flags, set
`COMPOSE_FILE=docker-compose.prod.yml:../school-photos/docker-compose.prod.yml`
in oh-queue's `.env`.

For oh-queue's development stack, do the same with the two `docker-compose.yml`
files.

## Test your source

- Run your tests with `uv run pytest`.
- Run `check_image.py` in your CI, with an oh-queue checkout. It builds oh-queue
  with your source, and fetches a photo through oh-queue's app:

  ```bash
  uv run python check_image.py ../oh-queue
  ```

  It puts one photo in a photo directory for the fetch. If your source gets
  photos another way, change the check to give your source what it reads, such
  as a fake server.
