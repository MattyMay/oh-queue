class ServiceError(Exception):
    """A request the app refuses. The message says why."""


class NotFoundError(ServiceError):
    """The request names something that does not exist."""


class ConflictError(ServiceError):
    """The request clashes with something that already exists."""


class PermissionDeniedError(ServiceError):
    """The actor may not do what the request asks."""


class CalendarSyncError(ServiceError):
    """A calendar feed could not be read."""


class SignInRefusedError(ServiceError):
    """The identity may not sign in."""
