import pytest

from threadsift.images import image_size, pixel_count, should_replace
from tests.pictures import gif, jpeg, png, webp_extended, webp_lossless, webp_lossy


@pytest.mark.parametrize("data", [
    png(320, 150), gif(320, 150), jpeg(320, 150), jpeg(320, 150, leading_segment=False),
    jpeg(320, 150, marker=0xC2), webp_lossy(320, 150), webp_lossless(320, 150), webp_extended(320, 150),
])
def test_width_and_height_are_read_from_each_format(data: bytes) -> None:
    assert image_size(data) == (320, 150)


@pytest.mark.parametrize("data", [
    b"", b"\xff", b"\xff\xd8", b"\x89PNG\r\n\x1a\n", png(10, 10)[:20], gif(1, 1)[:8], jpeg(5, 5)[:30],
    webp_lossy(5, 5)[:20], b"RIFF\0\0\0\0WEBPVP8 ", b"not an image at all", bytes(range(256)),
    png(0, 10), gif(10, 0), b"\xff\xd8" + b"\x00" * 40,
])
def test_unrecognised_or_damaged_data_has_no_size(data: bytes) -> None:
    assert image_size(data) is None


def test_a_jpeg_that_reaches_the_scan_before_any_frame_header_has_no_size() -> None:
    assert image_size(b"\xff\xd8\xff\xda\x00\x04\x00\x00") is None


def test_pixel_count() -> None:
    assert pixel_count((320, 150)) == 48000
    assert pixel_count(None) == 0


# --- the replacement rule (spec: Keep the highest-resolution profile picture) ---

SMALL, BIG = (150, 150), (320, 320)


def test_an_empty_value_takes_any_picture_even_of_unknown_size() -> None:
    assert should_replace(False, None, SMALL)
    assert should_replace(False, None, None)


def test_a_larger_picture_replaces_a_stored_one() -> None:
    assert should_replace(True, SMALL, BIG)


@pytest.mark.parametrize("stored, new", [(BIG, SMALL), (BIG, BIG), ((300, 100), (100, 300))])
def test_a_smaller_or_equal_picture_never_replaces_a_stored_one(stored, new) -> None:
    assert not should_replace(True, stored, new)


def test_a_picture_of_unknown_size_never_replaces_a_stored_one() -> None:
    assert not should_replace(True, SMALL, None)
    assert not should_replace(True, None, None)


def test_any_known_size_beats_a_stored_picture_of_unknown_size() -> None:
    assert should_replace(True, None, SMALL)
