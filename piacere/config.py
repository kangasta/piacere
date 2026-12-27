"""Load and validate the site configuration."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar
from urllib.parse import urlsplit

import yaml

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
class LinksCard:
    type: ClassVar[str] = "links"
    links: tuple[Link, ...]


@dataclass(frozen=True)
class MarkdownCard:
    type: ClassVar[str] = "markdown"
    content: str


Card = LinksCard | MarkdownCard


@dataclass(frozen=True)
class Colors:
    """Page colors as CSS values. None keeps the default color."""

    foreground: str | None = None
    background: str | None = None
    accent: str | None = None


@dataclass(frozen=True)
class Background:
    """Image paths, URLs, CSS values, or generated images.

    Generated images are valley(seed) and waves(seed). None is the same as
    waves() for mobile and valley() for desktop.
    """

    mobile: str | None = None
    desktop: str | None = None


@dataclass(frozen=True)
class OpenGraph:
    """Metadata for link previews.

    Image is a path, a URL, or screenshot(light) or screenshot(dark) for a
    screenshot of the page. None is the same as screenshot(light).
    """

    url: str
    image: str | None = None


@dataclass(frozen=True)
class Site:
    title: str
    subtitle: str | None = None
    photo: str | None = None
    description: str | None = None
    cards: tuple[Card, ...] = ()
    favicon: str | None = None
    colors: Colors = Colors()
    background: Background = Background()
    credit: bool = True
    og: OpenGraph | None = None

    @property
    def full_title(self) -> str:
        """Title for browser tabs and link previews."""
        return ", ".join(filter(None, (self.title, self.subtitle)))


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
            "cards",
            "favicon",
            "colors",
            "background",
            "credit",
            "og",
        },
        "site",
    )

    return Site(
        title=_text(data, "title", required=True),
        subtitle=_text(data, "subtitle"),
        photo=_text(data, "photo"),
        description=_text(data, "description"),
        cards=tuple(
            _parse_card(card, f"cards[{i}]")
            for i, card in enumerate(_list(data, "cards"))
        ),
        favicon=_text(data, "favicon"),
        colors=_parse_colors(data.get("colors")),
        background=_parse_background(data),
        credit=_parse_credit(data),
        og=_parse_open_graph(data.get("og")),
    )


def _parse_card(data: Any, where: str) -> Card:
    if not isinstance(data, dict):
        raise ConfigError(f"{where}: expected a mapping")
    prefix = f"{where}."
    card_type = _text(data, "type", prefix, required=True)
    if card_type == LinksCard.type:
        _check_fields(data, {"type", "links"}, where)
        links = _list(data, "links", prefix, required=True)
        return LinksCard(
            links=tuple(
                _parse_link(link, f"{prefix}links[{i}]")
                for i, link in enumerate(links)
            )
        )
    if card_type == MarkdownCard.type:
        _check_fields(data, {"type", "content"}, where)
        return MarkdownCard(
            content=_text(data, "content", prefix, required=True)
        )
    raise ConfigError(
        f"{prefix}type: expected links or markdown, got {card_type}"
    )


def _parse_link(data: Any, where: str) -> Link:
    _check_fields(data, {"title", "description", "target"}, where)
    return Link(
        title=_text(data, "title", f"{where}.", required=True),
        target=_text(data, "target", f"{where}.", required=True),
        description=_text(data, "description", f"{where}."),
    )


def _parse_colors(data: Any) -> Colors:
    if data is None:
        return Colors()
    names = ("foreground", "background", "accent")
    _check_fields(data, set(names), "colors")
    return Colors(**{name: _color(data, name, "colors.") for name in names})


def _parse_credit(data: dict) -> bool:
    value = data.get("credit", True)
    if not isinstance(value, bool):
        raise ConfigError(f"credit: expected true or false, got {value!r}")
    return value


def _parse_open_graph(data: Any) -> OpenGraph | None:
    """Return None if there is no URL, as the metadata requires it."""
    if data is None:
        return None
    _check_fields(data, {"url", "image"}, "og")
    url = _text(data, "url", "og.")
    image = _text(data, "image", "og.")
    if url is None:
        return None
    if not _is_web_url(url):
        raise ConfigError(f"og.url: expected an http(s) URL, got {url}")
    return OpenGraph(url=url, image=image)


def _is_web_url(value: str) -> bool:
    try:
        parts = urlsplit(value)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)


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


def _list(
    data: dict, field: str, prefix: str = "", required: bool = False
) -> list:
    value = data.get(field)
    if value is not None and not isinstance(value, list):
        raise ConfigError(f"{prefix}{field}: expected a list")
    if required and not value:
        raise ConfigError(
            f"{prefix}{field}: required field is missing or empty"
        )
    return value or []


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
