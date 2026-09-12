from pydantic import BaseModel


class HTTPError(BaseModel):
    """An error the API answers with, as FastAPI writes it."""

    detail: str
