"""Generate random shapes for the default page background."""

import math
import random
from dataclasses import dataclass

# View box sizes for screens below and above the two column breakpoint
SIZES = {"mobile": (480, 960), "desktop": (1920, 1080)}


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
    return GeneratedBackground(
        name=name,
        width=width,
        height=height,
        blur=round(scale * 0.0055, 1),
        gradient=_gradient(rng),
        shapes=tuple(
            _shape(rng, width, height, scale, i / (count - 1))
            for i in range(count)
        ),
    )


def _shape(
    rng: random.Random, width: int, height: int, scale: float, closeness: float
) -> Shape:
    """Generate a shape, closeness is 0 for the backmost and 1 for the front.

    Shapes get either smaller or narrower towards the front.
    """
    if rng.random() < closeness / 2:
        shape_width = rng.uniform(0.5, 1) * scale
        shape_height = rng.uniform(0.08, 0.25) * shape_width
    else:
        shape_width = rng.uniform(0.7, 1) * (1 - 0.7 * closeness) * scale
        shape_height = rng.uniform(0.5, 1) * shape_width
    return Shape(
        kind=rng.choice(("ellipse", "rect")),
        x=rng.randint(0, width),
        y=rng.randint(0, height),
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
    """Return the primary background tinted with another theme color."""
    tint = rng.choice(("accent", "accent", "foreground-secondary"))
    return (
        f"color-mix(in srgb, var(--{tint}) {rng.randint(low, high)}%, "
        "var(--background-primary))"
    )
