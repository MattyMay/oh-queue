import enum


class EntryStatus(enum.Enum):
    """Where an entry is in its life."""

    waiting = "waiting"
    being_helped = "being_helped"
    closed = "closed"


class Outcome(enum.Enum):
    """How an entry closed."""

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


class EntryAction(enum.Enum):
    """What a reader may do to an entry."""

    edit = "edit"
    leave = "leave"
    start_help = "start_help"
    stop_help = "stop_help"
    hand_off = "hand_off"
    close = "close"
    pin = "pin"
    unpin = "unpin"
    read_events = "read_events"


class StaffOutcome(enum.Enum):
    """How staff may close an entry. Only its student closes it as `left`."""

    helped = "helped"
    not_found = "not_found"
    removed = "removed"
