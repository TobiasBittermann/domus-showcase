"""Up to five images attached to a record (recipe, moment); the first is the cover.

The owner has an `images` relationship ordered by `position`; the files live in
the media directory (see services.media).
"""

import uuid
from typing import Any, BinaryIO, Protocol

from sqlalchemy.orm import Session

from app.services import media

MAX_IMAGES = 5


class TooManyImagesError(ValueError):
    pass


class ImageOrderError(ValueError):
    """The new order does not list every image exactly once."""


class ImageRow(Protocol):
    id: uuid.UUID
    position: int


class HasImages(Protocol):
    images: list[Any]


def add_image(db: Session, owner: HasImages, image_cls: type, folder: str, source: BinaryIO) -> Any:
    """Appends an image; raises InvalidImageError or TooManyImagesError."""
    if len(owner.images) >= MAX_IMAGES:
        raise TooManyImagesError(f"At most {MAX_IMAGES} images are possible")
    image_id = uuid.uuid4()
    width, height = media.save_image(image_id, source, folder)
    image = image_cls(
        id=image_id,
        position=max((i.position for i in owner.images), default=-1) + 1,
        width=width,
        height=height,
    )
    owner.images.append(image)
    try:
        db.commit()
    except BaseException:
        media.delete_image(image_id, folder)
        raise
    return image


def delete_image(db: Session, owner: HasImages, image: ImageRow, folder: str) -> None:
    owner.images.remove(image)
    db.commit()
    media.delete_image(image.id, folder)


def reorder_images(db: Session, owner: HasImages, image_ids: list[uuid.UUID]) -> list[Any]:
    """`image_ids` must list all images; the first becomes the cover."""
    by_id = {i.id: i for i in owner.images}
    if len(image_ids) != len(set(image_ids)) or set(image_ids) != set(by_id):
        raise ImageOrderError("The order must contain every image exactly once")
    for pos, image_id in enumerate(image_ids):
        by_id[image_id].position = pos
    db.commit()
    db.refresh(owner)
    return owner.images


def delete_files(image_ids: list[uuid.UUID], folder: str) -> None:
    for image_id in image_ids:
        media.delete_image(image_id, folder)
