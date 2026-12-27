"""Read the dimensions of PNG and JPEG images."""

_PNG = b"\x89PNG\r\n\x1a\n"
_JPEG = b"\xff\xd8"

# Start of frame markers, which are followed by the dimensions
_JPEG_FRAMES = set(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}


def get_image_size(data: bytes) -> tuple[int, int] | None:
    """Return width and height, or None if the format is not supported."""
    size = None
    if data.startswith(_PNG) and len(data) >= 24:
        size = _number(data[16:20]), _number(data[20:24])
    elif data.startswith(_JPEG):
        size = _jpeg_size(data)
    return size if size and all(size) else None


def _jpeg_size(data: bytes) -> tuple[int, int] | None:
    position = len(_JPEG)
    # Segments have a marker, length, and content. Frames start with precision,
    # height, and width.
    while position + 9 <= len(data) and data[position] == 0xFF:
        marker = data[position + 1]
        if marker == 0xFF:
            # Padding before the marker
            position += 1
            continue
        if marker in _JPEG_FRAMES:
            height = _number(data[position + 5:position + 7])
            width = _number(data[position + 7:position + 9])
            return width, height
        position += 2 + _number(data[position + 2:position + 4])
    return None


def _number(data: bytes) -> int:
    return int.from_bytes(data, "big")
