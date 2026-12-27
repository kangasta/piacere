"""Render a site into a directory of static files."""

import shutil
import unicodedata
from dataclasses import asdict
from importlib.resources import files
from pathlib import Path

from jinja2 import Environment, PackageLoader, StrictUndefined

from piacere.config import ConfigError, Site, Theme

_env = Environment(
    loader=PackageLoader("piacere"),
    autoescape=True,
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)


def build_site(site: Site, source_dir: Path, output_dir: Path) -> None:
    """Write the site to output_dir.

    Local image paths are relative to source_dir.
    """
    photo_source, photo_url = _resolve_image("photo", site.photo, source_dir)
    favicon_emoji = site.favicon if _is_emoji(site.favicon) else None
    if favicon_emoji:
        favicon_source, favicon_url = None, "favicon.svg"
    else:
        favicon_source, favicon_url = _resolve_image(
            "favicon", site.favicon, source_dir
        )

    html = _env.get_template("index.html").render(
        site=site, photo_url=photo_url, favicon_url=favicon_url
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    if photo_source:
        shutil.copyfile(photo_source, output_dir / photo_url)
    if favicon_source:
        shutil.copyfile(favicon_source, output_dir / favicon_url)
    if favicon_emoji:
        svg = _env.get_template("favicon.svg").render(emoji=favicon_emoji)
        (output_dir / favicon_url).write_text(svg, encoding="utf-8")
    css = files("piacere").joinpath("static/style.css")
    (output_dir / "style.css").write_text(
        css.read_text(encoding="utf-8") + _theme_css(site.theme),
        encoding="utf-8",
    )
    (output_dir / "index.html").write_text(html, encoding="utf-8")


def _theme_css(theme: Theme) -> str:
    """Return CSS that overrides the default colors with the theme colors."""
    variables = [
        f"  --{name.replace('_', '-')}: {color};\n"
        for name, color in asdict(theme).items()
        if color
    ]
    if not variables:
        return ""
    return "\n:root {\n" + "".join(variables) + "}\n"


def _resolve_image(
    field: str, image: str | None, source_dir: Path
) -> tuple[Path | None, str | None]:
    """Return the file to copy, if any, and the URL to use in the page."""
    if not image:
        return None, None
    if image.lower().startswith(("http://", "https://")):
        return None, image
    source = source_dir / image
    if not source.is_file():
        raise ConfigError(f"{field}: file not found: {source}")
    return source, f"{field}{source.suffix.lower()}"


def _is_emoji(value: str) -> bool:
    """Tell emojis apart from file paths and URLs."""
    if any(char in "./" or char.isalpha() for char in value):
        return False
    # Emojis newer than Python's Unicode data are unassigned (Cn). Keycap
    # emojis consist of an ordinary character and a combining keycap (U+20E3).
    return any(
        unicodedata.category(char) in ("So", "Cn") or char == "\u20e3"
        for char in value
    )
