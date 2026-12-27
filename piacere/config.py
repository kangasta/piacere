"""Load and validate the site configuration."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

DEFAULT_FAVICON = "🌊"

_QUOTE_HINT = 'Use quotes around colors that contain #, e.g. "#1f5fbf"'

# Hex color, color name, or color function, such as rgb() or light-dark()
_COLOR = re.compile(
    r"#(?:[0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})"
    r"|[a-z]+"
    r"|[a-z-]+\([\w\s.,%/#()+-]*\)",
    re.IGNORECASE,
)


class ConfigError(Exception):
    """The site configuration is missing or invalid."""


@dataclass(frozen=True)
class Link:
    title: str
    target: str
    description: str | None = None


@dataclass(frozen=True)
class Theme:
    """Theme colors as CSS values. None keeps the default color."""

    foreground_primary: str | None = None
    foreground_secondary: str | None = None
    background_primary: str | None = None
    background_secondary: str | None = None
    accent: str | None = None


@dataclass(frozen=True)
class Background:
    """Image paths, URLs, CSS values, or shapes(seed) for generated shapes.

    None is the same as shapes().
    """

    mobile: str | None = None
    desktop: str | None = None


@dataclass(frozen=True)
class Site:
    title: str
    subtitle: str | None = None
    photo: str | None = None
    description: str | None = None
    links: tuple[Link, ...] = ()
    favicon: str = DEFAULT_FAVICON
    theme: Theme = Theme()
    background: Background = Background()


def load_site(path: Path) -> Site:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as error:
        raise ConfigError(f"cannot read {path}: {error}") from error
    except yaml.YAMLError as error:
        raise ConfigError(f"{path} is not valid YAML: {error}") from error
    return parse_site(data)


def parse_site(data: Any) -> Site:
    _check_fields(
        data,
        {
            "title",
            "subtitle",
            "photo",
            "description",
            "links",
            "favicon",
            "theme",
            "background",
        },
        "site",
    )

    links = data.get("links")
    if links is None:
        links = []
    if not isinstance(links, list):
        raise ConfigError("links: expected a list")

    return Site(
        title=_text(data, "title", required=True),
        subtitle=_text(data, "subtitle"),
        photo=_text(data, "photo"),
        description=_text(data, "description"),
        links=tuple(
            _parse_link(link, f"links[{i}]") for i, link in enumerate(links)
        ),
        favicon=_text(data, "favicon") or DEFAULT_FAVICON,
        theme=_parse_theme(data.get("theme")),
        background=_parse_background(data),
    )


def _parse_link(data: Any, where: str) -> Link:
    _check_fields(data, {"title", "description", "target"}, where)
    return Link(
        title=_text(data, "title", f"{where}.", required=True),
        target=_text(data, "target", f"{where}.", required=True),
        description=_text(data, "description", f"{where}."),
    )


def _parse_theme(data: Any) -> Theme:
    if data is None:
        return Theme()
    _check_fields(data, {"foreground", "background", "accent"}, "theme")

    colors = {"accent": _color(data, "accent", "theme.")}
    for group in ("foreground", "background"):
        values = data.get(group)
        if values is None:
            continue
        where = f"theme.{group}"
        _check_fields(values, {"primary", "secondary"}, where)
        for shade in ("primary", "secondary"):
            colors[f"{group}_{shade}"] = _color(values, shade, f"{where}.")
    return Theme(**colors)


def _parse_background(data: dict) -> Background:
    values = data.get("background")
    if isinstance(values, dict):
        _check_fields(values, {"mobile", "desktop"}, "background")
        return Background(
            mobile=_background(values, "mobile", "background."),
            desktop=_background(values, "desktop", "background."),
        )
    value = _background(data, "background")
    return Background(mobile=value, desktop=value)


def _background(data: dict, field: str, prefix: str = "") -> str | None:
    if field not in data:
        return None
    value = _text(data, field, prefix)
    if value is None:
        raise ConfigError(f"{prefix}{field}: value is empty. {_QUOTE_HINT}")
    return value


def _color(data: dict, field: str, prefix: str) -> str | None:
    if field not in data:
        return None
    value = _text(data, field, prefix)
    if (
        value is None
        or not _COLOR.fullmatch(value)
        or value.count("(") != value.count(")")
    ):
        # In YAML, an unquoted # starts a comment and cuts the value short.
        raise ConfigError(
            f"{prefix}{field}: not a valid color: {value or '(empty)'}. "
            f"{_QUOTE_HINT}"
        )
    return value


def _check_fields(data: Any, allowed: set[str], where: str) -> None:
    if not isinstance(data, dict):
        raise ConfigError(f"{where}: expected a mapping")
    unknown = sorted(str(key) for key in data if key not in allowed)
    if unknown:
        raise ConfigError(f"{where}: unknown field(s): {', '.join(unknown)}")


def _text(
    data: dict, field: str, prefix: str = "", required: bool = False
) -> str | None:
    value = data.get(field)
    if value is not None and not isinstance(value, str):
        raise ConfigError(f"{prefix}{field}: expected text, got {value!r}")
    value = (value or "").strip()
    if required and not value:
        raise ConfigError(
            f"{prefix}{field}: required field is missing or empty"
        )
    return value or None
