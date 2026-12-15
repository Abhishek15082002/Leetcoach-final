"""Text must be easy to read: every text/background pair the website uses, in both themes."""

import re
from pathlib import Path

import pytest

CSS = (Path(__file__).parent.parent / "app/static/css/style.css").read_text(encoding="utf-8")
COLOURS = {
    name: (light, dark)
    for name, light, dark in re.findall(
        r"--([\w-]+): light-dark\((#[0-9a-f]{6}), (#[0-9a-f]{6})\)", CSS
    )
}


def luminance(colour: str) -> float:
    parts = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


# WCAG: 7 = best grade for text, 4.5 = minimum for text, 3 = minimum for borders and bars.
@pytest.mark.parametrize(("front", "back", "minimum"), [
    ("ink", "bg", 7), ("ink", "soft", 7), ("ink", "tint", 7), ("ink", "track2", 4.5),
    ("ink2", "bg", 7), ("ink2", "soft", 6), ("ink2", "tint", 6),
    ("accent", "bg", 4.5), ("accent", "soft", 4.5), ("accent", "tint", 4.5),
    ("on-accent", "accent", 4.5), ("field", "bg", 3), ("accent", "lane", 3),
])
@pytest.mark.parametrize("theme", [0, 1], ids=["light", "dark"])
def test_contrast(front: str, back: str, minimum: float, theme: int) -> None:
    ratio = contrast(COLOURS[front][theme], COLOURS[back][theme])
    assert ratio >= minimum, f"{front} on {back}: {ratio:.2f}"
