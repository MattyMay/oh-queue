from pydantic import BaseModel, ConfigDict


class ResponseSchema(BaseModel):
    """The base of each schema that a route answers with.

    It is strict: the type checker and validation both hold each field to its
    type, and convert no value.
    """

    model_config = ConfigDict(strict=True)
