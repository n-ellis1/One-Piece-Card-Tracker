"""Links to a printing's product page on TCGplayer (LC-06).

Only a link: the artwork stays behind a placeholder until display permission
is confirmed (PRD open decision 2).
"""

import re

TCGPLAYER_PRODUCT_URL = "https://www.tcgplayer.com/product/{}"

# A positive whole number in ASCII digits only, so nothing else reaches the URL.
_VALID_TCGPLAYER_ID = re.compile(r"[1-9][0-9]{0,11}")


def tcgplayer_product_url(is_demo, tcgplayer_id):
    """Return the TCGplayer product page for a live printing, or None."""
    if is_demo or tcgplayer_id is None:
        return None
    tcgplayer_id = str(tcgplayer_id)
    if not _VALID_TCGPLAYER_ID.fullmatch(tcgplayer_id):
        return None
    return TCGPLAYER_PRODUCT_URL.format(tcgplayer_id)
