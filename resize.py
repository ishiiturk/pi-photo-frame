"""Decode one image in an isolated process so codec memory is always released."""
import sys

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()
FORMATS = ("JPEG", "PNG", "HEIF", "WEBP")


def read_photo(source, size):
    with Image.open(source, formats=FORMATS) as photo:
        if photo.width * photo.height > 52_000_000:
            raise ValueError("Too many pixels")
        # Ask libjpeg to downsample before allocating the decoded image.
        scale = min(1, size[0] / photo.width, size[1] / photo.height)
        photo.draft("RGB", (max(1, int(photo.width * scale)),
                            max(1, int(photo.height * scale))))
        photo.thumbnail(size, Image.Resampling.LANCZOS)
        ImageOps.exif_transpose(photo, in_place=True)
        result = photo.convert("RGB")
        result.info.clear()
        return result


if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        import resource
        limit = 384 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    try:
        edge = int(sys.argv[1])
        image = read_photo(sys.stdin.buffer, (edge, edge))
        image.save(sys.stdout.buffer, "JPEG", quality=90)
    except (ValueError, SyntaxError, OSError, MemoryError, Image.DecompressionBombError):
        sys.exit(1)
