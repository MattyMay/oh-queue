import enum


class Role(enum.Enum):
    """What role a user has for a particular course."""

    admin = "Admin"
    staff = "Staff"
    student = "Student"

    def includes(self, other: "Role") -> bool:
        """Tell if this role may do everything that another role may do.

        Args:
            other: The role to compare with.

        Returns:
            True when this role ranks the same as `other` or higher.
        """
        ranks = [Role.student, Role.staff, Role.admin]
        return ranks.index(self) >= ranks.index(other)
