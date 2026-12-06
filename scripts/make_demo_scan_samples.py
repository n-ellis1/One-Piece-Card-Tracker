"""Generate the self-made demo scan samples in static/catalog/demo/scan/.

Run from the repo root:  uv run python scripts/make_demo_scan_samples.py

Fictional cards only: no real card artwork, names, logos or fonts. Each image
carries a "DEMO SAMPLE" mark. The demo vision provider recognizes the samples by
their bytes, so regenerate them only on purpose and commit the results.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "static" / "catalog" / "demo" / "scan"
W, H = 300, 420
CREAM = (246, 236, 214)
INK = (43, 33, 24)
RED = (158, 35, 28)
GOLD = (190, 150, 60)
SEA = (60, 110, 150)
GREEN = (60, 120, 70)


def font(size):
    return ImageFont.load_default(size=size)


def card(name, code, rarity, colour, *, parallel=False, language_mark=None):
    image = Image.new("RGB", (W, H), CREAM)
    draw = ImageDraw.Draw(image)
    border = GOLD if parallel else colour
    draw.rectangle([0, 0, W - 1, H - 1], outline=border, width=10)
    # Name band.
    draw.rectangle([18, 18, W - 19, 62], fill=colour)
    draw.text((28, 28), name, fill=CREAM, font=font(20))
    # Art area: simple shapes only.
    draw.rectangle([18, 74, W - 19, 290], fill=(225, 212, 186), outline=INK, width=2)
    if parallel:
        for x in range(-200, W, 24):
            draw.line([(x, 290), (x + 216, 74)], fill=GOLD, width=6)
    draw.ellipse([100, 110, 200, 210], fill=colour, outline=INK, width=3)
    draw.polygon([(40, 280), (150, 220), (260, 280)], fill=SEA)
    if language_mark:
        draw.rectangle([W - 80, 84, W - 28, 116], fill=INK)
        draw.text((W - 70, 88), language_mark, fill=CREAM, font=font(22))
    # Number, rarity and the demo mark.
    draw.text((24, 304), code, fill=INK, font=font(30))
    draw.text((W - 64, 308), rarity, fill=RED, font=font(24))
    draw.text((24, 350), "PARALLEL" if parallel else "", fill=GOLD, font=font(16))
    draw.text((24, 380), "DEMO SAMPLE - NOT A REAL CARD", fill=RED, font=font(14))
    return image


def glare(image):
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    # The soft halo first: drawing on an RGBA layer replaces pixels, it doesn't blend.
    draw.ellipse([40, 220, 220, 300], fill=(255, 255, 255, 170))
    draw.ellipse([-90, 268, 360, 382], fill=(255, 255, 255, 255))
    return Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")


def two_cards():
    canvas = Image.new("RGB", (W * 2 + 30, H + 30), (90, 70, 50))
    canvas.paste(card("Navigator Mira", "OP99-002", "R", SEA), (10, 15))
    canvas.paste(card("Shipwright Bram", "ST99-001", "C", GOLD), (W + 20, 15))
    return canvas


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    images = {
        "op99-001-regular.png": card("Captain Redbeard", "OP99-001", "SR", RED),
        "op99-001-parallel.png": card("Captain Redbeard", "OP99-001", "SR", RED, parallel=True),
        "two-codes.png": two_cards(),
        "glare.png": glare(card("Swordsman Kaito", "OP99-003", "UC", GREEN)),
        "non-english.png": card("Swordsman Kaito", "OP99-003", "UC", GREEN, language_mark="JP"),
    }
    for filename, image in images.items():
        image.save(OUT / filename, "PNG", optimize=True)
        print(f"wrote {OUT / filename}")


if __name__ == "__main__":
    main()
