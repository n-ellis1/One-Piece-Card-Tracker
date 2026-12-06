"""Wanted Poster wear for My Collection tiles (PRD "Poster look", story 38).

A Python port of the approved prototype's generator
(prototypes/my-collection-layouts.html: wearFor, outline, paperBg, mottleHtml).
Each poster's wear comes only from a seed tied to its entry's pk, so it stays
the same across requests, searches and sorts, and when other cards are added.

The look: a gently wavy outline with small nicks and fine tears, a thin soft
brown rim, amber and cream mottling, an occasional faint crease, a couple of
warm stains, and on a few posters a barely lifted corner tip. Every layer sits
behind the text, and the tile's box never changes size, so the grid stays aligned.

Only `random.Random(int).random()` is used: Python guarantees that sequence
stays the same across versions, so a poster never changes on an upgrade.
"""

import math
import random
import zlib
from dataclasses import dataclass, field

# Points per edge. Enough for the fine tears to show, without bloating the page.
EDGE_POINTS = {"top": 100, "right": 115, "bottom": 100, "left": 115}
EDGES = ("top", "right", "bottom", "left")
# Size of the corner cut under a lifted tip, in percent of width and height.
CURL_X, CURL_Y = 5, 3.6
CURL_CHANCE = 0.15

AMBER = "196,120,52"
BROWN = "150,95,45"


@dataclass(frozen=True)
class Wear:
    edge: str = ""  # CSS clip-path polygon shared by the rim and the paper
    paper: str = ""  # stain and crease layers for the paper's background-image
    mottles: list = field(default_factory=list)  # [{"tone": "amber"|"cream", "style": str}]
    curl: str = ""  # "", "tl", "tr", "br" or "bl"


def entry_seed(entry):
    """A stable seed from the entry's primary key, never from its place in the grid."""
    return zlib.crc32(f"collection-entry:{entry.pk}".encode())


def _num(value):
    """Short CSS number: two decimals at most, no trailing zeros."""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def _outline(seed, curl):
    """Gently wavy outline with small nicks and fine tears, clockwise, in percent."""
    r = random.Random(seed).random
    # Nicks and tears cluster unevenly on edges weighted by the seed,
    # which leaves smooth stretches of edge.
    events = {edge: [] for edge in EDGES}
    weights = [r() ** 1.3 + 0.25 for _ in EDGES]
    weight_sum = sum(weights)
    for _ in range(18 + math.floor(r() * 8)):
        pick, index = r() * weight_sum, 0
        while pick > weights[index] and index < 3:
            pick -= weights[index]
            index += 1
        found = events[EDGES[index]]
        if found and r() < 0.6:
            near = found[math.floor(r() * len(found))]["at"]
            at = min(0.97, max(0.03, near + (r() - 0.5) * 0.08))
        else:
            at = 0.04 + r() * 0.92
        if r() < 0.55:
            found.append({"at": at, "half": 0.01 + r() * 0.014, "depth": 0.5 + r() * 0.8})  # nick
        else:
            found.append({"at": at, "half": 0.005 + r() * 0.005, "depth": 1 + r() * 0.9})  # tear

    points = []
    for edge in EDGES:
        n = EDGE_POINTS[edge]
        p1, p2 = r() * 6.28, r() * 6.28
        f1, f2 = 1.2 + r() * 1.3, 4 + r() * 3
        for i in range(n):
            t = i / n
            offset = (
                0.9
                + 0.5 * math.sin(t * 6.283 * f1 + p1)
                + 0.15 * math.sin(t * 6.283 * f2 + p2)
                + (r() - 0.5) * 0.12
            )
            for event in events[edge]:
                distance = abs(t - event["at"])
                if distance < event["half"]:
                    offset += event["depth"] * (1 - distance / event["half"]) + (r() - 0.5) * 0.3
            offset = max(offset, 0)
            if edge == "top":
                points.append((t * 100, offset))
            elif edge == "right":
                points.append((100 - offset, t * 100))
            elif edge == "bottom":
                points.append((100 - t * 100, 100 - offset))
            else:
                points.append((offset, 100 - t * 100))

    def outside_curl(point):
        x, y = point
        if curl == "tr":
            return (100 - x) / CURL_X + y / CURL_Y >= 1
        if curl == "tl":
            return x / CURL_X + y / CURL_Y >= 1
        if curl == "br":
            return (100 - x) / CURL_X + (100 - y) / CURL_Y >= 1
        if curl == "bl":
            return x / CURL_X + (100 - y) / CURL_Y >= 1
        return True

    kept = [point for point in points if outside_curl(point)]
    return "polygon(" + ",".join(f"{_num(x)}% {_num(y)}%" for x, y in kept) + ")"


def _paper(crease, stains):
    """Stains as soft radial gradients, with a faint crease line on top when there is one."""
    layers = [
        f"radial-gradient(ellipse {_num(s['rx'])}% {_num(s['ry'])}% at {_num(s['x'])}% "
        f"{_num(s['y'])}%, rgba({s['color']},{_num(s['alpha'])}), transparent)"
        for s in stains
    ]
    if crease["type"] != "none":
        angle = {"horiz": 180, "vert": 90}.get(crease["type"], crease["angle"])
        pos, alpha = _num(crease["pos"]), crease["alpha"]
        layers.insert(
            0,
            f"linear-gradient({_num(angle)}deg, transparent calc({pos}% - 1px), "
            f"rgba(90,60,25,{_num(alpha)}) {pos}%, "
            f"rgba(255,250,235,{alpha * 1.8:.3f}) calc({pos}% + 1.5px), "
            f"transparent calc({pos}% + 3px))",
        )
    return ",".join(layers)


def _mottles(seed):
    """Two soft noise layers. Some posters lean amber, some lean cream."""
    r = random.Random(seed + 9001).random
    lean = r()

    def layer(tone, opacity):
        size = round(240 + r() * 300)
        x, y = round(r() * 360), round(r() * 360)
        return {
            "tone": tone,
            "style": (
                f"background-size: {size}px; background-position: {x}px {y}px; "
                f"opacity: {opacity:.2f}"
            ),
        }

    return [layer("amber", 0.12 + 0.3 * lean), layer("cream", 0.15 + 0.35 * (1 - lean))]


def poster_wear(entry):
    r = random.Random(entry_seed(entry)).random
    crease_type = ["diag", "diag", "horiz", "vert", "none"][math.floor(r() * 5)]
    seed = math.floor(r() * 1e6)
    curl = ["tl", "tr", "br", "bl"][math.floor(r() * 4)] if r() < CURL_CHANCE else ""
    crease = {
        "type": crease_type,
        "angle": 35 + r() * 15 if r() < 0.5 else 125 + r() * 20,
        "pos": 30 + r() * 40,
        "alpha": 0.06 + r() * 0.1,
    }
    stains = [
        {"x": r() * 100, "y": r() * 100, "rx": 40, "ry": 35, "alpha": 0.22, "color": AMBER},
        {"x": r() * 100, "y": r() * 100, "rx": 45, "ry": 35, "alpha": 0.2, "color": BROWN},
    ]
    return Wear(
        edge=_outline(seed, curl),
        paper=_paper(crease, stains),
        mottles=_mottles(seed),
        curl=curl,
    )
