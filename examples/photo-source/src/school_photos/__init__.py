"""An example photo source for oh-queue, which reads photos from files.

Set `PHOTO_SOURCE=school_photos:build` in oh-queue's settings.
"""

from school_photos.settings import PhotoSettings
from school_photos.source import FilePhotoSource


def build() -> FilePhotoSource:
    """Read the settings, and return the photo source.

    Returns:
        A source that reads photos from the directory `SCHOOL_PHOTOS_DIR`.
    """
    return FilePhotoSource(PhotoSettings().DIR)
