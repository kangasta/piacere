"""Generate a random valley for the default page background."""

import math
import random
from dataclasses import dataclass
from typing import ClassVar

# View box sizes for screens below and above the two column breakpoint
SIZES = {"mobile": (480, 960), "desktop": (1920, 1080)}

# Drawn outside the view box to avoid the blur fading the edges
MARGIN = 50

# Number of distances with hills and clouds
ROWS = 6
CLOUD_ROWS = 3


@dataclass(frozen=True)
class Layer:
    """SVG path filled with a gradient from the start to the end point."""

    path: str
    start: tuple[float, float]
    end: tuple[float, float]
    start_color: str
    end_color: str


@dataclass(frozen=True)
class GeneratedBackground:
    name: str
    width: int
    height: int
    margin: ClassVar[int] = MARGIN
    blur: float
    layers: tuple[Layer, ...]


def generate_background(name: str, seed: str) -> GeneratedBackground:
    """Generate a valley with groups of hills on both sides.

    The same seed gives always the same result.
    """
    rng = random.Random(f"{name}:{seed}")
    width, height = SIZES[name]
    horizon = height * rng.uniform(0.36, 0.46)
    # All gradients have the same direction, from the top towards the bottom
    tilt = math.radians(rng.choice((-1, 1)) * rng.uniform(15, 35))

    def layer(
        path: str, top: tuple[float, float], length: float, tints: tuple
    ) -> Layer:
        x, y = top
        end = (x + length * math.sin(tilt), y + length * math.cos(tilt))
        return Layer(
            path=path,
            start=(round(x, 1), round(y, 1)),
            end=(round(end[0], 1), round(end[1], 1)),
            start_color=_tint(tints[0]),
            end_color=_tint(tints[1]),
        )

    def field(top: float, tints: tuple) -> Layer:
        """Flat ground from the given height to the bottom."""
        rise = height * rng.uniform(-0.015, 0.015)
        path = (
            f"M{-MARGIN} {top + rise:.0f}"
            f"Q{width / 2:.0f} {top - rise:.0f}"
            f" {width + MARGIN} {top + rise:.0f}"
            f"V{height + MARGIN}H{-MARGIN}Z"
        )
        return layer(path, (width / 2, top), height - top, tints)

    layers = [
        layer(
            f"M{-MARGIN} {-MARGIN}H{width + MARGIN}V{height + MARGIN}"
            f"H{-MARGIN}Z",
            (width / 2, 0),
            horizon,
            (4, 0),
        ),
        field(horizon, (5, 2)),
    ]
    # On flat ground, sizes and distances from the horizon on the screen are
    # both inversely proportional to the distance from the viewer. Thus, the
    # position below the horizon defines the scale of everything standing there
    ground = height - horizon
    center = width * rng.uniform(0.44, 0.56)
    valley = rng.uniform(0.4, 0.5) * width / 2 / ground

    # Behind the ground and hills, but in front of the sky. Clouds have their
    # own random numbers, so changes to them do not affect the landscape.
    layers[1:1] = [
        layer(*cloud)
        for cloud in _clouds(
            random.Random(f"clouds:{name}:{seed}"), width, horizon, center
        )
    ]

    for position in (0.1, 0.24, 0.55):
        top = horizon + ground * position * rng.uniform(0.85, 1.15)
        layers.append(field(top, (8 + 5 * position, 5 + 5 * position)))
    # Reflects the sky, which is the lightest at the horizon
    layers.append(
        layer(
            _river_path(rng, center, horizon, ground, valley),
            (center, horizon),
            ground,
            (0, 4),
        )
    )

    # Lower hills on narrow screens, as the slopes would not fit there
    steepness = min(1, width / 2 / ground)
    hills = []
    for row in range(ROWS):
        closeness = row / (ROWS - 1)
        for side in (-1, 1):
            # Distance from the center of the valley to the foot of the hill
            foot = valley * rng.uniform(0.8, 1.2)
            while True:
                scale = (
                    ground
                    * 0.09 ** (1 - closeness)
                    * rng.uniform(0.9, 1.1)
                )
                if foot * scale > width * 0.6:
                    break
                # Hills in the distance are higher to be visible over others
                hill_height = scale * (
                    (1 - closeness) * rng.uniform(1.4, 2.2)
                    + closeness * steepness * rng.uniform(0.85, 1.2)
                )
                radius = hill_height * rng.uniform(1.6, 2.2)
                x = center + side * (foot * scale + radius)
                hills.append((scale, x, radius, hill_height, closeness))
                foot += radius / scale * rng.uniform(1, 1.4)

    for scale, x, radius, hill_height, closeness in sorted(hills):
        base = horizon + scale
        peak_x = x + radius * rng.uniform(-0.25, 0.25)
        tint = 9 + 15 * closeness + rng.uniform(-1, 1)
        layers.append(
            layer(
                _hill_path(x, peak_x, radius, base, hill_height),
                (peak_x, base - hill_height),
                hill_height,
                (tint, tint - 7),
            )
        )

    return GeneratedBackground(
        name=name,
        width=width,
        height=height,
        blur=round(math.sqrt(width * height) * 0.007, 1),
        layers=tuple(layers),
    )


def _river_path(
    rng: random.Random,
    center: float,
    horizon: float,
    ground: float,
    valley: float,
) -> str:
    """Return a path that winds from the horizon and fills the valley in front.

    The river gets narrower than the perspective alone would make it.
    """
    size = valley * ground
    bend = rng.choice((-1, 1)) * rng.uniform(0.35, 0.5)
    phase = rng.uniform(-0.5, 0.5)
    left, right = [], []
    steps = 36
    for i in range(steps + 1):
        # Position from the horizon to a bit below the bottom of the screen
        y = 0.04 * (1.15 / 0.04) ** (i / steps)
        x = center + size * y * bend * math.sin(phase - 5.5 * math.log(y))
        half_width = 0.6 * size * y ** 1.7
        for side, points in ((-1, left), (1, right)):
            points.append(
                f"{x + side * half_width:.0f} {horizon + y * ground:.0f}"
            )
    return f"M{'L'.join(left + right[::-1])}Z"


def _hill_path(
    x: float, peak_x: float, radius: float, base: float, height: float
) -> str:
    """Return a path with a round top, gentle slopes, and a round foot."""
    left, right, peak = x - radius, x + radius, base - height

    def between(a: float, b: float, share: float) -> str:
        return f"{a + (b - a) * share:.0f}"

    return (
        f"M{left:.0f} {base:.0f}"
        f"C{between(left, peak_x, 0.4)} {base:.0f}"
        f" {between(left, peak_x, 0.5)} {peak:.0f}"
        f" {peak_x:.0f} {peak:.0f}"
        f"C{between(peak_x, right, 0.5)} {peak:.0f}"
        f" {between(peak_x, right, 0.6)} {base:.0f}"
        f" {right:.0f} {base:.0f}"
        f"A{radius:.0f} {0.15 * height:.0f} 0 0 1 {left:.0f} {base:.0f}Z"
    )


def _clouds(
    rng: random.Random, width: int, horizon: float, center: float
) -> list[tuple]:
    """Return paths and gradients for clouds on both sides of an opening.

    Clouds get smaller and closer to the center towards the horizon.
    """
    clouds = []
    for row in range(CLOUD_ROWS):
        closeness = row / (CLOUD_ROWS - 1)
        for side in (-1, 1):
            altitude = 0.4 + 0.4 * closeness + rng.uniform(-0.08, 0.08)
            # Distance from the center of the opening
            inner = rng.uniform(0.45, 0.65) * altitude * width / 2
            while inner < width * 0.55:
                size = width * (0.16 + 0.2 * closeness) * rng.uniform(0.8, 1.2)
                height = size * rng.uniform(0.22, 0.3)
                x = center + side * (inner + size / 2)
                base = horizon * (1 - altitude + rng.uniform(-0.05, 0.05))
                tint = 8 + 5 * closeness
                clouds.append(
                    (
                        _cloud_path(rng, x, base, size, height),
                        (x, base - height),
                        height,
                        (tint, tint - 6),
                    )
                )
                inner += size * rng.uniform(1.1, 1.5)
    return clouds


def _cloud_path(
    rng: random.Random, x: float, base: float, width: float, height: float
) -> str:
    """Return a path with a bumpy top and an almost flat bottom."""
    count = rng.randint(4, 6)
    left = x - width / 2
    path = f"M{left:.0f} {base:.0f}"
    previous = (left, base)
    for i in range(1, count + 1):
        share = i / count
        if i < count:
            share += rng.uniform(-0.25, 0.25) / count
        top = math.sin(math.pi * share) * rng.uniform(0.6, 0.9)
        point = (left + share * width, base - top * height)
        radius = 0.6 * math.dist(previous, point)
        path += (
            f"A{radius:.0f} {radius:.0f} 0 0 1 {point[0]:.0f} {point[1]:.0f}"
        )
        previous = point
    return (
        f"{path}A{width / 2:.0f} {0.15 * height:.0f} 0 0 1"
        f" {left:.0f} {base:.0f}Z"
    )


def _tint(amount: float) -> str:
    """Return the background color tinted with the accent color."""
    return (
        f"color-mix(in srgb, var(--accent) {round(amount, 1):g}%, "
        "var(--background))"
    )
