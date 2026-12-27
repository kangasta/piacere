"""Generate random waves for the default favicon."""

import random
from dataclasses import dataclass

SIZE = 100

# Drawn outside the icon to avoid the blur fading the edges
MARGIN = 10


@dataclass(frozen=True)
class Wave:
    """SVG path with a gradient from the highest crest towards the bottom.

    The shades are the shares of the accent color, mixed with black.
    """

    path: str
    top: int
    bottom: int
    shades: tuple[int, int]


def generate_waves(seed: str) -> tuple[Wave, ...]:
    """Generate two waves that together fill most of the icon.

    The same seed gives always the same result.
    """
    rng = random.Random(f"favicon:{seed}")
    # Both waves are dark at the crest and light at the bottom, where the crest
    # of the next wave stands out from it. The closer one is bigger and darker.
    return (
        Wave(_wave_path(rng, 29, 0.8), 19, 58, (58, 88)),
        Wave(_wave_path(rng, 61, 1), 49, 100, (36, 66)),
    )


def _wave_path(rng: random.Random, level: float, scale: float) -> str:
    """Return a path with a few turns around the level, filled below."""
    side = rng.choice((-1, 1))

    def turn() -> float:
        """Return the height of a crest or a trough."""
        return level + side * scale * rng.uniform(7, 12)

    x, y = -MARGIN - rng.uniform(0, 25), turn()
    path = f"M{x:.0f} {y:.0f}"
    while x < SIZE + MARGIN:
        side = -side
        length = scale * rng.uniform(36, 54)
        end = turn()
        # Level at both ends, which makes the curve continue smoothly
        bend = rng.uniform(0.4, 0.55) * length
        path += (
            f"C{x + bend:.0f} {y:.0f}"
            f" {x + length - bend:.0f} {end:.0f}"
            f" {x + length:.0f} {end:.0f}"
        )
        x += length
        y = end
    return f"{path}V{SIZE + MARGIN}H{-MARGIN - 25}Z"
