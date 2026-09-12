from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class System:
    """The app itself, acting for an operator at the command line.

    It passes every permission check.
    """


SYSTEM = System()
