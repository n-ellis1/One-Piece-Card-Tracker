"""Scan photo uploads: which images are accepted, and keeping them in memory.

A photo is read into memory, sent to the vision provider, and discarded. It is
never written to disk, the database or the logs (PRD scan flow).
"""

import io
from dataclasses import dataclass

from django.core.files.uploadedfile import InMemoryUploadedFile
from django.core.files.uploadhandler import FileUploadHandler
from PIL import Image, UnidentifiedImageError

MAX_SCAN_BYTES = 5 * 1024 * 1024  # 5 MB
SUPPORTED_LABEL = "JPEG, PNG or WebP"

# Pillow format name -> the MIME type sent to the vision provider. Grok accepted
# all three in the live checks (LC-04: P-05 was WebP).
SUPPORTED_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


class InMemoryOnlyUploadHandler(FileUploadHandler):
    """The only upload handler (settings.FILE_UPLOAD_HANDLERS): never writes a temporary file.

    Django's default handlers move uploads over 2.5 MB to a temporary file on disk.
    This one keeps at most MAX_SCAN_BYTES + 1 bytes in memory and drops the rest,
    while reporting the full size, so the form refuses an oversized photo without
    the photo ever touching the disk.
    """

    def new_file(self, *args, **kwargs):
        super().new_file(*args, **kwargs)
        self.buffer = io.BytesIO()
        self.total_size = 0

    def receive_data_chunk(self, raw_data, start):
        self.total_size += len(raw_data)
        room = MAX_SCAN_BYTES + 1 - self.buffer.tell()
        if room > 0:
            self.buffer.write(raw_data[:room])
        return None  # nothing is passed on to any other handler

    def file_complete(self, file_size):
        self.buffer.seek(0)
        return InMemoryUploadedFile(
            file=self.buffer,
            field_name=self.field_name,
            name=self.file_name,
            content_type=self.content_type,
            size=self.total_size,
            charset=self.charset,
            content_type_extra=self.content_type_extra,
        )


class UnsupportedImage(Exception):
    """The file isn't an image, or is an image in a format the scan doesn't accept."""


class DamagedImage(Exception):
    """The file looks like a supported image but can't be fully decoded."""


@dataclass(frozen=True, repr=False)
class ScanImage:
    """A photo's bytes and its real MIME type. repr hides the bytes so they never reach logs."""

    data: bytes
    mime_type: str

    def __repr__(self):
        return f"ScanImage({self.mime_type}, {len(self.data)} bytes)"


def inspect_image(data):
    """Return a ScanImage with the MIME type found by decoding `data`.

    The original bytes pass through unchanged. Raises UnsupportedImage or DamagedImage.
    """
    try:
        with Image.open(io.BytesIO(data)) as image:
            image_format = image.format
            if image_format not in SUPPORTED_FORMATS:
                raise UnsupportedImage
            # A full decode catches files whose header is fine but whose pixel data is cut off.
            image.load()
    except UnidentifiedImageError:
        raise UnsupportedImage from None
    except UnsupportedImage:
        raise
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise DamagedImage from None
    return ScanImage(data=data, mime_type=SUPPORTED_FORMATS[image_format])
