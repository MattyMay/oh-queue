from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class PhotoSettings(BaseSettings):
    """The settings of the photo source, from `SCHOOL_PHOTOS_*` variables.

    Attributes:
        DIR: The directory that holds the photos.
    """

    model_config = SettingsConfigDict(env_prefix="SCHOOL_PHOTOS_")

    DIR: Path
