from pydantic import BaseModel


class HealthPublic(BaseModel):
    """The app is up."""

    status: str


class DatabaseHealthPublic(BaseModel):
    """The app is up, and can reach the database."""

    status: str
    database: str
