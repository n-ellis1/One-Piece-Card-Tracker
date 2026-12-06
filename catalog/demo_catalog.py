"""The demo catalog: fictional cards with self-made mock images.

No real card names, artwork or logos. The numbers follow the real code format
(for example OP99-001) so scan code extraction is exercised in Phase 3. The
OP99-001 regular and parallel pair shares rarity and finish on purpose, like
real pairs do, so only the name suffix and the image tell them apart.
"""

DEMO_SET = "Demo Set: Sea of Lanterns"
DEMO_REPRINT_SET = "Demo Set: Harbor Reprints"
DEMO_STARTER = "Demo Starter: Shipwrights"

CARDS = [
    {
        "provider_id": "demo-op99-001",
        "name": "Captain Redbeard",
        "number": "OP99-001",
        "set_name": DEMO_SET,
        "rarity": "SR",
        "finish": "Foil",
        "image_url": "catalog/demo/op99-001.svg",
        "market_price": "1.25",
        "market_price_as_of": "2026-12-01",
    },
    {
        "provider_id": "demo-op99-001-p",
        "name": "Captain Redbeard (Parallel)",
        "number": "OP99-001",
        "set_name": DEMO_SET,
        "rarity": "SR",
        "finish": "Foil",
        "image_url": "catalog/demo/op99-001-parallel.svg",
        "market_price": "18.40",
        "market_price_as_of": "2026-12-01",
    },
    {
        "provider_id": "demo-op99-002",
        "name": "Navigator Mira",
        "number": "OP99-002",
        "set_name": DEMO_SET,
        "rarity": "R",
        "finish": "Foil",
        "image_url": "catalog/demo/op99-002.svg",
        "market_price": None,
        "market_price_as_of": None,
    },
    {
        "provider_id": "demo-op99-003",
        "name": "Swordsman Kaito",
        "number": "OP99-003",
        "set_name": DEMO_SET,
        "rarity": "UC",
        "finish": "Normal",
        "image_url": "catalog/demo/op99-003.svg",
        "market_price": "0.35",
        "market_price_as_of": "2026-12-01",
    },
    {
        "provider_id": "demo-op99-003-r",
        "name": "Swordsman Kaito (Reprint)",
        "number": "OP99-003",
        "set_name": DEMO_REPRINT_SET,
        "rarity": "UC",
        "finish": "Normal",
        "image_url": "catalog/demo/op99-003.svg",
        "market_price": "0.20",
        "market_price_as_of": "2026-12-01",
    },
    {
        "provider_id": "demo-st99-001",
        "name": "Shipwright Bram",
        "number": "ST99-001",
        "set_name": DEMO_STARTER,
        "rarity": "C",
        "finish": "Normal",
        "image_url": "catalog/demo/st99-001.svg",
        "market_price": None,
        "market_price_as_of": None,
    },
]
