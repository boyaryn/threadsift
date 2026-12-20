"""Tiny images with real headers, for tests. Only the header is meaningful."""
import struct


def png(width: int, height: int) -> bytes:
    return (b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR"
            + struct.pack(">II", width, height) + b"\x08\x02\x00\x00\x00" + b"\0\0\0\0")


def gif(width: int, height: int) -> bytes:
    return b"GIF89a" + struct.pack("<HH", width, height) + b"\x00\x00\x00"


def jpeg(width: int, height: int, marker: int = 0xC0, leading_segment: bool = True) -> bytes:
    data = b"\xff\xd8"
    if leading_segment:  # an APP0 segment before the frame header
        data += b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\0" + b"\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    data += b"\xff\xc4" + struct.pack(">H", 4) + b"\x00\x00"  # a Huffman table: has a length but no size
    data += bytes([0xFF, marker]) + struct.pack(">HBHHB", 17, 8, height, width, 3) + b"\x01\x22\x00" * 3
    return data + b"\xff\xda"


def webp_lossy(width: int, height: int) -> bytes:
    body = b"\x00\x00\x00" + b"\x9d\x01\x2a" + struct.pack("<HH", width, height)
    return b"RIFF" + struct.pack("<I", 4 + 8 + len(body)) + b"WEBP" + b"VP8 " + struct.pack("<I", len(body)) + body


def webp_lossless(width: int, height: int) -> bytes:
    bits = (width - 1) | ((height - 1) << 14)
    body = b"\x2f" + struct.pack("<I", bits)
    return b"RIFF" + struct.pack("<I", 4 + 8 + len(body)) + b"WEBPVP8L" + struct.pack("<I", len(body)) + body


def webp_extended(width: int, height: int) -> bytes:
    body = b"\x00\x00\x00\x00" + (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
    return b"RIFF" + struct.pack("<I", 4 + 8 + len(body)) + b"WEBP" + b"VP8X" + struct.pack("<I", len(body)) + body


def picture(width: int, height: int, tag: bytes = b"") -> bytes:
    """A JPEG-looking picture of the given size; `tag` tells two same-size pictures apart."""
    return jpeg(width, height) + tag
