import enum


class EntryStatus(enum.Enum):
    """Where an entry is in its life.

    An entry waits until a staff member starts to help. It is being helped
    while one named staff member helps. It is closed when it is no longer
    open.
    """

    waiting = "waiting"
    being_helped = "being_helped"
    closed = "closed"


class Outcome(enum.Enum):
    """How an entry closed.

    `removed` means that staff removed the entry. `left` means that its
    student left the queue.
    """

    helped = "helped"
    not_found = "not_found"
    removed = "removed"
    left = "left"


class EntryEventKind(enum.Enum):
    """What changed in an entry."""

    joined = "joined"
    edited = "edited"
    help_started = "help_started"
    help_stopped = "help_stopped"
    handed_off = "handed_off"
    pinned = "pinned"
    unpinned = "unpinned"
    closed = "closed"


class StaffOutcome(enum.Enum):
    """How staff may close an entry. Only its student closes it as `left`."""

    helped = "helped"
    not_found = "not_found"
    removed = "removed"
