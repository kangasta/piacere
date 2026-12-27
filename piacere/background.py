"""Generate random shapes for the default page background."""

import math
import random
from dataclasses import dataclass

# View box sizes for screens below and above the two column breakpoint
SIZES = {"mobile": (480, 960), "desktop": (1920, 1080)}

# Shortest allowed height of a shape, relative to its width
MIN_ASPECT_RATIO = 0.3

# Turning this much between shapes spreads them evenly around the center
GOLDEN_ANGLE = math.pi * (3 - math.sqrt(5))


@dataclass(frozen=True)
class Gradient:
    """Linear gradient between two CSS colors, angle in degrees."""

    start: str
    end: str
    angle: int


@dataclass(frozen=True)
class Shape:
    """Ellipse or rectangle, rotated around its center."""

    kind: str
    x: int
    y: int
    width: int
    height: int
    angle: int
    gradient: Gradient


@dataclass(frozen=True)
class GeneratedBackground:
    name: str
    width: int
    height: int
    blur: float
    gradient: Gradient
    shapes: tuple[Shape, ...]


def generate_background(name: str, seed: str) -> GeneratedBackground:
    """Generate a background. The same seed gives always the same result."""
    rng = random.Random(f"{name}:{seed}")
    width, height = SIZES[name]
    scale = math.sqrt(width * height)
    count = rng.randint(8, 15)
    direction = rng.uniform(0, 2 * math.pi)
    return GeneratedBackground(
        name=name,
        width=width,
        height=height,
        blur=round(scale * 0.0055, 1),
        gradient=_gradient(rng),
        shapes=tuple(
            _shape(
                rng,
                scale,
                closeness=i / (count - 1),
                center=_position(
                    rng,
                    width,
                    height,
                    direction=direction + i * GOLDEN_ANGLE,
                    closeness=i / (count - 1),
                ),
            )
            for i in range(count)
        ),
    )


def _position(
    rng: random.Random,
    width: int,
    height: int,
    direction: float,
    closeness: float,
) -> tuple[int, int]:
    """Pick a position, near the center at the back and the edges in front."""
    x, y = math.cos(direction), math.sin(direction)
    # Scale so that distance 1 is on the edge in every direction
    distance = 0.85 * closeness + rng.uniform(0, 0.15)
    distance /= max(abs(x), abs(y))
    return (
        round(width / 2 * (1 + distance * x)),
        round(height / 2 * (1 + distance * y)),
    )


def _shape(
    rng: random.Random,
    scale: float,
    closeness: float,
    center: tuple[int, int],
) -> Shape:
    """Generate a shape, closeness is 0 for the backmost and 1 for the front.

    Shapes get either smaller or narrower towards the front.
    """
    if rng.random() < closeness / 2:
        shape_width = rng.uniform(0.5, 0.8) * scale
        shape_height = rng.uniform(MIN_ASPECT_RATIO, 0.5) * shape_width
    else:
        shape_width = rng.uniform(0.7, 1) * (1 - 0.5 * closeness) * scale
        shape_height = rng.uniform(0.5, 1) * shape_width
    return Shape(
        kind=rng.choice(("ellipse", "rect")),
        x=center[0],
        y=center[1],
        width=round(shape_width),
        height=round(shape_height),
        angle=rng.randrange(180),
        gradient=_gradient(rng),
    )


def _gradient(rng: random.Random) -> Gradient:
    colors = [_color(rng, 0, 4), _color(rng, 10, 20)]
    rng.shuffle(colors)
    return Gradient(*colors, angle=rng.randrange(360))


def _color(rng: random.Random, low: int, high: int) -> str:
    """Return the background color tinted with another theme color."""
    tint = rng.choice(("accent", "accent", "foreground-muted"))
    return (
        f"color-mix(in srgb, var(--{tint}) {rng.randint(low, high)}%, "
        "var(--background))"
    )
