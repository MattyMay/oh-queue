"""The link to each operation of the API.

Do not edit. `npm run generate` writes it from the OpenAPI schema.
"""

from app.schemas.link import LinkPublic


def add_member(*, course_id: int) -> LinkPublic:
    """Link to `POST /api/v1/courses/{course_id}/members`."""
    return LinkPublic(
        href=f"/api/v1/courses/{course_id}/members",
        method="POST",
    )


def add_staff(*, course_id: int) -> LinkPublic:
    """Link to `POST /api/v1/courses/{course_id}/staff`."""
    return LinkPublic(
        href=f"/api/v1/courses/{course_id}/staff",
        method="POST",
    )


def callback() -> LinkPublic:
    """Link to `GET /api/v1/auth/callback`."""
    return LinkPublic(
        href="/api/v1/auth/callback",
        method="GET",
    )


def change_member(*, course_id: int, member_id: int) -> LinkPublic:
    """Link to `PATCH /api/v1/courses/{course_id}/members/{member_id}`."""
    return LinkPublic(
        href=f"/api/v1/courses/{course_id}/members/{member_id}",
        method="PATCH",
    )


def close_entry(*, entry_id: int) -> LinkPublic:
    """Link to `POST /api/v1/entries/{entry_id}/close`."""
    return LinkPublic(
        href=f"/api/v1/entries/{entry_id}/close",
        method="POST",
    )


def close_queue(*, queue_id: int) -> LinkPublic:
    """Link to `POST /api/v1/queues/{queue_id}/close`."""
    return LinkPublic(
        href=f"/api/v1/queues/{queue_id}/close",
        method="POST",
    )


def create_course() -> LinkPublic:
    """Link to `POST /api/v1/courses`."""
    return LinkPublic(
        href="/api/v1/courses",
        method="POST",
    )


def create_queue(*, course_id: int) -> LinkPublic:
    """Link to `POST /api/v1/courses/{course_id}/queues`."""
    return LinkPublic(
        href=f"/api/v1/courses/{course_id}/queues",
        method="POST",
    )


def create_queue_schedule(*, queue_id: int) -> LinkPublic:
    """Link to `POST /api/v1/queues/{queue_id}/schedules`."""
    return LinkPublic(
        href=f"/api/v1/queues/{queue_id}/schedules",
        method="POST",
    )


def delete_course(*, course_id: int) -> LinkPublic:
    """Link to `DELETE /api/v1/courses/{course_id}`."""
    return LinkPublic(
        href=f"/api/v1/courses/{course_id}",
        method="DELETE",
    )


def delete_queue(*, queue_id: int) -> LinkPublic:
    """Link to `DELETE /api/v1/queues/{queue_id}`."""
    return LinkPublic(
        href=f"/api/v1/queues/{queue_id}",
        method="DELETE",
    )


def delete_queue_calendar(*, queue_id: int) -> LinkPublic:
    """Link to `DELETE /api/v1/queues/{queue_id}/calendar`."""
    return LinkPublic(
        href=f"/api/v1/queues/{queue_id}/calendar",
        method="DELETE",
    )


def delete_queue_schedule(*, schedule_id: int) -> LinkPublic:
    """Link to `DELETE /api/v1/schedules/{schedule_id}`."""
    return LinkPublic(
        href=f"/api/v1/schedules/{schedule_id}",
        method="DELETE",
    )


def edit_entry(*, entry_id: int) -> LinkPublic:
    """Link to `PATCH /api/v1/entries/{entry_id}`."""
    return LinkPublic(
        href=f"/api/v1/entries/{entry_id}",
        method="PATCH",
    )


def edit_queue(*, queue_id: int) -> LinkPublic:
    """Link to `PATCH /api/v1/queues/{queue_id}`."""
    return LinkPublic(
        href=f"/api/v1/queues/{queue_id}",
        method="PATCH",
    )


def hand_off_entry(*, entry_id: int) -> LinkPublic:
    """Link to `POST /api/v1/entries/{entry_id}/hand-off`."""
    return LinkPublic(
        href=f"/api/v1/entries/{entry_id}/hand-off",
        method="POST",
    )


def health() -> LinkPublic:
    """Link to `GET /api/v1/health`."""
    return LinkPublic(
        href="/api/v1/health",
        method="GET",
    )


def health_db() -> LinkPublic:
    """Link to `GET /api/v1/health/db`."""
    return LinkPublic(
        href="/api/v1/health/db",
        method="GET",
    )


def join_queue(*, queue_id: int) -> LinkPublic:
    """Link to `POST /api/v1/queues/{queue_id}/entries`."""
    return LinkPublic(
        href=f"/api/v1/queues/{queue_id}/entries",
        method="POST",
    )


def leave_entry(*, entry_id: int) -> LinkPublic:
    """Link to `POST /api/v1/entries/{entry_id}/leave`."""
    return LinkPublic(
        href=f"/api/v1/entries/{entry_id}/leave",
        method="POST",
    )


def list_courses() -> LinkPublic:
    """Link to `GET /api/v1/courses`."""
    return LinkPublic(
        href="/api/v1/courses",
        method="GET",
    )


def list_entries(*, queue_id: int) -> LinkPublic:
    """Link to `GET /api/v1/queues/{queue_id}/entries`."""
    return LinkPublic(
        href=f"/api/v1/queues/{queue_id}/entries",
        method="GET",
    )


def list_entry_events(*, entry_id: int) -> LinkPublic:
    """Link to `GET /api/v1/entries/{entry_id}/events`."""
    return LinkPublic(
        href=f"/api/v1/entries/{entry_id}/events",
        method="GET",
    )


def list_members(*, course_id: int) -> LinkPublic:
    """Link to `GET /api/v1/courses/{course_id}/members`."""
    return LinkPublic(
        href=f"/api/v1/courses/{course_id}/members",
        method="GET",
    )


def list_queue_schedules(*, queue_id: int) -> LinkPublic:
    """Link to `GET /api/v1/queues/{queue_id}/schedules`."""
    return LinkPublic(
        href=f"/api/v1/queues/{queue_id}/schedules",
        method="GET",
    )


def list_queues(*, course_id: int) -> LinkPublic:
    """Link to `GET /api/v1/courses/{course_id}/queues`."""
    return LinkPublic(
        href=f"/api/v1/courses/{course_id}/queues",
        method="GET",
    )


def login() -> LinkPublic:
    """Link to `GET /api/v1/auth/login`."""
    return LinkPublic(
        href="/api/v1/auth/login",
        method="GET",
    )


def logout() -> LinkPublic:
    """Link to `POST /api/v1/auth/logout`."""
    return LinkPublic(
        href="/api/v1/auth/logout",
        method="POST",
    )


def open_queue(*, queue_id: int) -> LinkPublic:
    """Link to `POST /api/v1/queues/{queue_id}/open`."""
    return LinkPublic(
        href=f"/api/v1/queues/{queue_id}/open",
        method="POST",
    )


def pin_entry(*, entry_id: int) -> LinkPublic:
    """Link to `PUT /api/v1/entries/{entry_id}/pin`."""
    return LinkPublic(
        href=f"/api/v1/entries/{entry_id}/pin",
        method="PUT",
    )


def preview_roster(*, course_id: int) -> LinkPublic:
    """Link to `POST /api/v1/courses/{course_id}/roster/preview`."""
    return LinkPublic(
        href=f"/api/v1/courses/{course_id}/roster/preview",
        method="POST",
    )


def read_course(*, course_id: int) -> LinkPublic:
    """Link to `GET /api/v1/courses/{course_id}`."""
    return LinkPublic(
        href=f"/api/v1/courses/{course_id}",
        method="GET",
    )


def read_entry(*, entry_id: int) -> LinkPublic:
    """Link to `GET /api/v1/entries/{entry_id}`."""
    return LinkPublic(
        href=f"/api/v1/entries/{entry_id}",
        method="GET",
    )


def read_me() -> LinkPublic:
    """Link to `GET /api/v1/auth/me`."""
    return LinkPublic(
        href="/api/v1/auth/me",
        method="GET",
    )


def read_member(*, course_id: int, member_id: int) -> LinkPublic:
    """Link to `GET /api/v1/courses/{course_id}/members/{member_id}`."""
    return LinkPublic(
        href=f"/api/v1/courses/{course_id}/members/{member_id}",
        method="GET",
    )


def read_queue(*, queue_id: int) -> LinkPublic:
    """Link to `GET /api/v1/queues/{queue_id}`."""
    return LinkPublic(
        href=f"/api/v1/queues/{queue_id}",
        method="GET",
    )


def read_queue_calendar(*, queue_id: int) -> LinkPublic:
    """Link to `GET /api/v1/queues/{queue_id}/calendar`."""
    return LinkPublic(
        href=f"/api/v1/queues/{queue_id}/calendar",
        method="GET",
    )


def read_queue_schedule(*, schedule_id: int) -> LinkPublic:
    """Link to `GET /api/v1/schedules/{schedule_id}`."""
    return LinkPublic(
        href=f"/api/v1/schedules/{schedule_id}",
        method="GET",
    )


def read_user_photo(*, user_id: int) -> LinkPublic:
    """Link to `GET /api/v1/users/{user_id}/photo`."""
    return LinkPublic(
        href=f"/api/v1/users/{user_id}/photo",
        method="GET",
    )


def remove_member(*, course_id: int, member_id: int) -> LinkPublic:
    """Link to `DELETE /api/v1/courses/{course_id}/members/{member_id}`."""
    return LinkPublic(
        href=f"/api/v1/courses/{course_id}/members/{member_id}",
        method="DELETE",
    )


def set_roster(*, course_id: int) -> LinkPublic:
    """Link to `PUT /api/v1/courses/{course_id}/roster`."""
    return LinkPublic(
        href=f"/api/v1/courses/{course_id}/roster",
        method="PUT",
    )


def start_help(*, entry_id: int) -> LinkPublic:
    """Link to `POST /api/v1/entries/{entry_id}/help`."""
    return LinkPublic(
        href=f"/api/v1/entries/{entry_id}/help",
        method="POST",
    )


def stop_help(*, entry_id: int) -> LinkPublic:
    """Link to `DELETE /api/v1/entries/{entry_id}/help`."""
    return LinkPublic(
        href=f"/api/v1/entries/{entry_id}/help",
        method="DELETE",
    )


def sync_queue_calendar(*, queue_id: int) -> LinkPublic:
    """Link to `POST /api/v1/queues/{queue_id}/calendar/sync`."""
    return LinkPublic(
        href=f"/api/v1/queues/{queue_id}/calendar/sync",
        method="POST",
    )


def unpin_entry(*, entry_id: int) -> LinkPublic:
    """Link to `DELETE /api/v1/entries/{entry_id}/pin`."""
    return LinkPublic(
        href=f"/api/v1/entries/{entry_id}/pin",
        method="DELETE",
    )


def update_queue_calendar(*, queue_id: int) -> LinkPublic:
    """Link to `PUT /api/v1/queues/{queue_id}/calendar`."""
    return LinkPublic(
        href=f"/api/v1/queues/{queue_id}/calendar",
        method="PUT",
    )


def update_queue_schedule(*, schedule_id: int) -> LinkPublic:
    """Link to `PUT /api/v1/schedules/{schedule_id}`."""
    return LinkPublic(
        href=f"/api/v1/schedules/{schedule_id}",
        method="PUT",
    )


def watch_queue(*, queue_id: int) -> LinkPublic:
    """Link to `GET /api/v1/queues/{queue_id}/changes`."""
    return LinkPublic(
        href=f"/api/v1/queues/{queue_id}/changes",
        method="GET",
    )
