from app.schemas.response import ResponseSchema


class HealthPublic(ResponseSchema):
    """The app is up."""

    status: str


class DatabaseHealthPublic(ResponseSchema):
    """The app is up, and can reach the database."""

    status: str
    database: str
