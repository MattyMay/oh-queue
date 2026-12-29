"""Entries in queues. Students join and leave; staff help and close them."""

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, Entries
from app.api.responses import (
    CONFLICT,
    CREATED,
    FORBIDDEN,
    NOT_FOUND,
    UNAUTHORIZED,
)
from app.schemas import endpoints
from app.schemas.entry import (
    ClosureCreate,
    EntriesForRolePublic,
    EntryCreate,
    EntryEventsPublic,
    EntryPublic,
    EntryUpdate,
    HandOffCreate,
)

router = APIRouter(tags=["entries"])


@router.post(
    "/queues/{queue_id}/entries",
    status_code=status.HTTP_201_CREATED,
    responses={
        **CREATED,
        **UNAUTHORIZED,
        **FORBIDDEN,
        **NOT_FOUND,
        **CONFLICT,
    },
)
async def join_queue(
    queue_id: int,
    body: EntryCreate,
    user: CurrentUser,
    entries: Entries,
    response: Response,
) -> EntryPublic:
    """Add an entry for the reader to the end of a queue.

    Students of the course only. It answers 409 when the queue is closed,
    when the reader already has an open entry in it, when a field that the
    queue requires has no value, or when a field that is off has one.
    """
    entry = await entries.join(user, queue_id, body.values())
    response.headers["Location"] = endpoints.read_entry(entry_id=entry.id).href
    return EntryPublic.of(entry)


@router.get(
    "/queues/{queue_id}/entries",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def list_entries(
    queue_id: int, user: CurrentUser, entries: Entries
) -> EntriesForRolePublic:
    """Return the open entries of a queue, in queue order.

    Pinned entries come first, then higher priority, then the earlier join.
    Staff and admins see every open entry. A student sees how many entries
    wait, and only their own entry, with its place.
    """
    return EntriesForRolePublic.of(
        await entries.list_for_queue(user, queue_id), queue_id
    )


@router.get(
    "/entries/{entry_id}", responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND}
)
async def read_entry(
    entry_id: int, user: CurrentUser, entries: Entries
) -> EntryPublic:
    """Return an entry. Its student, and staff and admins of the course only."""
    return EntryPublic.of(await entries.get(user, entry_id))


@router.patch(
    "/entries/{entry_id}",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND, **CONFLICT},
)
async def edit_entry(
    entry_id: int,
    body: EntryUpdate,
    user: CurrentUser,
    entries: Entries,
) -> EntryPublic:
    """Change the fields of a waiting entry. It keeps its place.

    The entry's student only. It answers 409 when the entry is not waiting,
    when a field that the queue requires has no value, or when a field that
    is off has one.
    """
    return EntryPublic.of(await entries.edit(user, entry_id, body.values()))


@router.post(
    "/entries/{entry_id}/help",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND, **CONFLICT},
)
async def start_help(
    entry_id: int, user: CurrentUser, entries: Entries
) -> EntryPublic:
    """Start to help a waiting entry. The reader becomes its helper.

    Staff and admins of the course only. It answers 409 when the entry is
    not waiting.
    """
    return EntryPublic.of(await entries.start_help(user, entry_id))


@router.delete(
    "/entries/{entry_id}/help",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND, **CONFLICT},
)
async def stop_help(
    entry_id: int, user: CurrentUser, entries: Entries
) -> EntryPublic:
    """Put an entry that is being helped back to waiting, in its place.

    Staff and admins of the course only. It answers 409 when the entry is
    not being helped.
    """
    return EntryPublic.of(await entries.stop_help(user, entry_id))


@router.post(
    "/entries/{entry_id}/hand-off",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND, **CONFLICT},
)
async def hand_off_entry(
    entry_id: int,
    body: HandOffCreate,
    user: CurrentUser,
    entries: Entries,
) -> EntryPublic:
    """Pass an entry that is being helped to another staff member.

    Staff and admins of the course only. It answers 404 when the new helper
    is not staff or an admin of the course, and 409 when the entry is not
    being helped.
    """
    return EntryPublic.of(
        await entries.hand_off(user, entry_id, body.helper_id)
    )


@router.post(
    "/entries/{entry_id}/leave",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND, **CONFLICT},
)
async def leave_entry(
    entry_id: int, user: CurrentUser, entries: Entries
) -> EntryPublic:
    """Close an open entry as `left`.

    The entry's student only. It answers 409 when the entry is already
    closed.
    """
    return EntryPublic.of(await entries.leave(user, entry_id))


@router.post(
    "/entries/{entry_id}/close",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND, **CONFLICT},
)
async def close_entry(
    entry_id: int,
    body: ClosureCreate,
    user: CurrentUser,
    entries: Entries,
) -> EntryPublic:
    """Close an open entry, with how it closed.

    Staff and admins of the course only. It answers 409 when the entry is
    already closed.
    """
    return EntryPublic.of(await entries.close(user, entry_id, body.outcome))


@router.put(
    "/entries/{entry_id}/pin",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND, **CONFLICT},
)
async def pin_entry(
    entry_id: int, user: CurrentUser, entries: Entries
) -> EntryPublic:
    """Pin an open entry to the top of its queue.

    Staff and admins of the course only. A pinned entry stays pinned. It
    answers 409 when the entry is closed.
    """
    return EntryPublic.of(await entries.pin(user, entry_id, pinned=True))


@router.delete(
    "/entries/{entry_id}/pin",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND, **CONFLICT},
)
async def unpin_entry(
    entry_id: int, user: CurrentUser, entries: Entries
) -> EntryPublic:
    """Take the pin off an open entry.

    Staff and admins of the course only. An entry that is not pinned stays
    so. It answers 409 when the entry is closed.
    """
    return EntryPublic.of(await entries.pin(user, entry_id, pinned=False))


@router.get(
    "/entries/{entry_id}/events",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def list_entry_events(
    entry_id: int, user: CurrentUser, entries: Entries
) -> EntryEventsPublic:
    """Return each change to an entry, the earliest first.

    Staff and admins of the course only.
    """
    return EntryEventsPublic.of(await entries.history(user, entry_id), entry_id)
