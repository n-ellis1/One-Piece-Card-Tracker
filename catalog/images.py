"""Which card images may be shown.

Demo cards use self-made mock images bundled under static/. Live catalog
images (TCGplayer CDN, some watermarked) stay hidden behind a placeholder
unless the LIVE_CARD_THUMBNAILS setting is on (off by default; LC-07). Even
then they're shown only on search results and the confirm page, loaded
straight from the original host. Image files are never downloaded or stored.
"""

import urllib.parse

from django.conf import settings
from django.templatetags.static import static

MAX_IMAGE_URL_LENGTH = 500  # CardVariant.image_url's max_length


def display_image_url(is_demo, image_url):
    """Return a URL to show, or None to show the placeholder."""
    if is_demo and image_url:
        return static(image_url)
    return None


def live_thumbnail_url(is_demo, image_url):
    """Return a live printing's own image URL when thumbnails are on, or None.

    The URL is used unchanged, so the browser loads the original image,
    watermark included. Only a plain https URL with a host is usable; anything
    else keeps the placeholder.
    """
    if is_demo or not getattr(settings, "LIVE_CARD_THUMBNAILS", False):
        return None
    if not isinstance(image_url, str) or not image_url:
        return None
    if len(image_url) > MAX_IMAGE_URL_LENGTH or image_url != image_url.strip():
        return None
    if any(char.isspace() or ord(char) < 32 for char in image_url):
        return None
    try:
        parts = urllib.parse.urlsplit(image_url)
        _ = parts.port  # raises ValueError for a malformed port
    except ValueError:
        return None
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        return None
    return image_url
