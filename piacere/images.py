"""Read and resize existing images."""

import io
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageOps

from piacere.config import ConfigError

# Widths and heights of the square versions of the photo
PHOTO_SIZES = (512, 1024)

_PHOTO_FORMATS = ("JPEG", "PNG", "WEBP")
_WEBP_QUALITY = 85
_ROTATED = range(5, 9)


def get_image_size(data: bytes) -> tuple[int, int] | None:
    """Return width and height, or None if the format is not supported."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            return image.size
    except (OSError, SyntaxError, Image.DecompressionBombError):
        return None


def resize_photo(path: Path) -> tuple[int | None, dict[int, bytes]]:
    """Return width of the photo, and its smaller square WebP versions by size.

    There are versions only for the sizes that are smaller than the photo. The
    width is None if the image can not be resized, e.g., because it is an SVG.
    """
    stat = path.stat()
    return _resize_photo(path, stat.st_mtime_ns, stat.st_size)


# The same photo is needed again for the screenshot and when reloading preview
@lru_cache(maxsize=1)
def _resize_photo(
    path: Path, _modified: int, _file_size: int
) -> tuple[int | None, dict[int, bytes]]:
    try:
        with Image.open(path, formats=_PHOTO_FORMATS) as image:
            return _create_versions(image)
    except Image.UnidentifiedImageError:
        return None, {}
    except (OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise ConfigError(f"photo: cannot resize {path}: {error}") from error


def _create_versions(
    image: Image.Image,
) -> tuple[int | None, dict[int, bytes]]:
    # Photos from phones can be MPO files, i.e., JPEGs with additional images
    animated = image.format != "MPO" and getattr(image, "is_animated", False)
    # 16-bit grayscale images can not be converted without losing the shades
    if animated or image.mode.startswith("I"):
        return None, {}

    # Browsers rotate the photo according to its metadata
    width, height = image.size
    if image.getexif().get(0x0112) in _ROTATED:
        width, height = height, width
    sizes = [size for size in PHOTO_SIZES if size < min(width, height)]
    if not sizes:
        return width, {}

    # WebP supports only RGB, so profiles of other color spaces do not apply
    icc_profile = None
    if image.mode in ("P", "RGB", "RGBA"):
        icc_profile = image.info.get("icc_profile")
    image = ImageOps.exif_transpose(image)
    image = image.convert("RGBA" if image.has_transparency_data else "RGB")

    versions = {}
    for size in sizes:
        version = ImageOps.fit(image, (size, size), Image.Resampling.LANCZOS)
        # Do not publish the metadata, as it can include the location
        version.info = {}
        output = io.BytesIO()
        version.save(
            output,
            "WEBP",
            quality=_WEBP_QUALITY,
            icc_profile=icc_profile,
        )
        versions[size] = output.getvalue()
    return width, versions
