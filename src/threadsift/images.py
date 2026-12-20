"""Image sizes read from file headers, and the rule for keeping the larger picture.

Only the first bytes of an image are read. Anything that is not a recognised, intact
header gives no size (None), never an exception.
"""
import struct

Size = tuple[int, int]

# Start-of-frame markers that carry the image size (not DHT, JPG, DAC).
_JPEG_FRAME_MARKERS = frozenset(set(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC})


def image_size(data: bytes) -> Size | None:
    """Width and height in pixels of a JPEG, PNG, WebP or GIF image, else None."""
    try:
        size = _read_size(data)
    except (struct.error, IndexError):
        return None
    if size is None or size[0] <= 0 or size[1] <= 0:
        return None
    return size


def pixel_count(size: Size | None) -> int:
    return size[0] * size[1] if size else 0


def should_replace(stored_present: bool, stored_size: Size | None, new_size: Size | None) -> bool:
    """Whether a received picture replaces the stored one.

    An empty value takes any picture. A stored picture is replaced only by a picture
    of known, strictly larger size; an unknown stored size counts as zero pixels.
    """
    if not stored_present:
        return True
    return pixel_count(new_size) > pixel_count(stored_size)


def _read_size(data: bytes) -> Size | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return _png(data)
    if data.startswith((b"GIF87a", b"GIF89a")):
        return struct.unpack("<HH", data[6:10])
    if data.startswith(b"\xff\xd8"):
        return _jpeg(data)
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return _webp(data)
    return None


def _png(data: bytes) -> Size | None:
    if data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


def _jpeg(data: bytes) -> Size | None:
    position = 2
    while position + 4 <= len(data):
        if data[position] != 0xFF:
            return None
        marker = data[position + 1]
        if marker == 0xFF:  # padding before a marker
            position += 1
            continue
        if marker in _JPEG_FRAME_MARKERS:
            height, width = struct.unpack(">HH", data[position + 5:position + 9])
            return width, height
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:  # no length field
            position += 2
            continue
        if marker in (0xD9, 0xDA):  # end of image or start of scan: no frame header came first
            return None
        (length,) = struct.unpack(">H", data[position + 2:position + 4])
        if length < 2:
            return None
        position += 2 + length
    return None


def _webp(data: bytes) -> Size | None:
    kind = data[12:16]
    if kind == b"VP8 ":
        if data[23:26] != b"\x9d\x01\x2a":
            return None
        width, height = struct.unpack("<HH", data[26:30])
        return width & 0x3FFF, height & 0x3FFF
    if kind == b"VP8L":
        if data[20] != 0x2F:
            return None
        (bits,) = struct.unpack("<I", data[21:25])
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if kind == b"VP8X":
        width = int.from_bytes(data[24:27], "little") + 1
        height = int.from_bytes(data[27:30], "little") + 1
        return width, height
    return None
