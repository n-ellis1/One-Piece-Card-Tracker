"""Which card images may be shown.

Demo cards use self-made mock images bundled under static/. Live catalog
images (TCGplayer CDN, watermarked) stay hidden behind a placeholder until
PRD open decision 2 is settled. Images are never stored locally.
"""

from django.templatetags.static import static


def display_image_url(is_demo, image_url):
    """Return a URL to show, or None to show the placeholder."""
    if is_demo and image_url:
        return static(image_url)
    return None
