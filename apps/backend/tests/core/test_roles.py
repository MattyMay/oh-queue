import pytest

from app.core.roles import Role


@pytest.mark.parametrize(
    ("role", "other", "expected"),
    [
        (Role.admin, Role.admin, True),
        (Role.admin, Role.staff, True),
        (Role.admin, Role.student, True),
        (Role.staff, Role.admin, False),
        (Role.staff, Role.staff, True),
        (Role.staff, Role.student, True),
        (Role.student, Role.admin, False),
        (Role.student, Role.staff, False),
        (Role.student, Role.student, True),
    ],
)
def test_role_includes(role: Role, other: Role, expected: bool) -> None:
    assert role.includes(other) is expected
