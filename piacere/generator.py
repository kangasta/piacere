"""Render a site into a directory of static files."""

import re
import shutil
import unicodedata
from dataclasses import asdict
from importlib.resources import files
from pathlib import Path
from urllib.parse import unquote

from jinja2 import Environment, PackageLoader, StrictUndefined
from markdown_it import MarkdownIt
from markupsafe import Markup

from piacere.background import GeneratedBackground, generate_background
from piacere.config import (
    Background,
    Colors,
    ConfigError,
    MarkdownCard,
    Site,
)

_env = Environment(
    loader=PackageLoader("piacere"),
    autoescape=True,
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)

# HTML in the content is shown as text, like in the other fields
_markdown = MarkdownIt("commonmark", {"html": False}).enable(
    ["strikethrough", "table"]
)

_IMAGE = re.compile(r"https?://.*|.*\.[a-z][a-z0-9]{1,4}", re.IGNORECASE)

# Generated background with an optional seed
_GENERATED = re.compile(r"(valley|waves)\(([^()]*)\)", re.IGNORECASE)
_DEFAULT_BACKGROUNDS = {"mobile": "waves()", "desktop": "valley()"}

# Media queries for the displays, with same break point as in style.css
_MEDIA = {
    "": "all",
    "mobile": "not all and (min-width: 40rem)",
    "desktop": "(min-width: 40rem)",
}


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

    backgrounds = _generate_backgrounds(site)
    background_files, background_css = _resolve_background(
        site.background, source_dir
    )

    cards = []
    card_files = {}
    for i, card in enumerate(site.cards, start=1):
        content = None
        if isinstance(card, MarkdownCard):
            content, images = _render_markdown(
                card.content, f"card-{i}", source_dir
            )
            card_files |= images
        cards.append((card, content))

    html = _env.get_template("index.html").render(
        site=site,
        cards=cards,
        photo_url=photo_url,
        favicon_url=favicon_url,
        backgrounds=backgrounds,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    if photo_source:
        shutil.copyfile(photo_source, output_dir / photo_url)
    if favicon_source:
        shutil.copyfile(favicon_source, output_dir / favicon_url)
    for name, source in (background_files | card_files).items():
        shutil.copyfile(source, output_dir / name)
    if favicon_emoji:
        svg = _env.get_template("favicon.svg").render(emoji=favicon_emoji)
        (output_dir / favicon_url).write_text(svg, encoding="utf-8")
    css = files("piacere").joinpath("static/style.css")
    (output_dir / "style.css").write_text(
        css.read_text(encoding="utf-8")
        + _colors_css(site.colors)
        + background_css,
        encoding="utf-8",
    )
    (output_dir / "index.html").write_text(html, encoding="utf-8")


def _opens_in_new_tab(target: str) -> bool:
    return not target.lower().startswith(("mailto:", "tel:", "#"))


_env.tests["opened_in_new_tab"] = _opens_in_new_tab


def _render_markdown(
    content: str, name: str, source_dir: Path
) -> tuple[Markup, dict[str, Path]]:
    """Return the content as HTML, and the images to copy by output name."""
    copies = {}
    image_count = 0
    tokens = _markdown.parse(content)
    for token in tokens:
        if token.type in ("heading_open", "heading_close"):
            # The site title is the only first level heading
            token.tag = f"h{min(int(token.tag[1]) + 1, 6)}"
        for child in token.children or ():
            if child.type == "link_open":
                if _opens_in_new_tab(child.attrs["href"]):
                    child.attrs |= {"target": "_blank", "rel": "noopener"}
            elif child.type == "image":
                image_count += 1
                path = child.attrs["src"]
                if not path.lower().startswith(("http://", "https://")):
                    path = unquote(path)
                source, url = _resolve_image(
                    f"{name}-image-{image_count}", path, source_dir
                )
                if source:
                    copies[url] = source
                child.attrs["src"] = url or ""
    html = _markdown.renderer.render(tokens, _markdown.options, {})
    return Markup(html), copies


def _colors_css(colors: Colors) -> str:
    """Return CSS that replaces the default colors with configured ones."""
    variables = [
        f"  --{name}: {color};\n"
        for name, color in asdict(colors).items()
        if color
    ]
    if not variables:
        return ""
    return "\n:root {\n" + "".join(variables) + "}\n"


def _generate_backgrounds(site: Site) -> list[GeneratedBackground]:
    """Generate images for the displays that do not use other background."""
    backgrounds = []
    for name, value in asdict(site.background).items():
        generated = _GENERATED.fullmatch(value or _DEFAULT_BACKGROUNDS[name])
        if generated:
            landscape = generated[1].lower()
            seed = generated[2].strip()
            seed = f"{site.title}:{seed}" if seed else site.title
            backgrounds.append(generate_background(landscape, name, seed))
    return backgrounds


def _resolve_background(
    background: Background, source_dir: Path
) -> tuple[dict[str, Path], str]:
    """Return the files to copy by output name, and CSS for the background."""
    values = asdict(background)
    if background.mobile == background.desktop:
        values = {"": background.mobile}

    copies = {}
    css = ""
    for name, value in values.items():
        if value in (None, "none") or _GENERATED.fullmatch(value):
            continue

        field = f"background-{name}" if name else "background"
        if _IMAGE.fullmatch(value):
            source, url = _resolve_image(field, value, source_dir)
            if source:
                copies[url] = source
            url = url.replace("\\", "%5C").replace('"', "%22")
            value = f'url("{url}") center / cover no-repeat'
        else:
            _check_css_value(field, value)
        css += (
            f"\n@media {_MEDIA[name]} {{\n  :root {{\n"
            f"    --page-background: {value};\n"
            "    --card-opacity: var(--custom-background-card-opacity);\n"
            "    --card-brightness: "
            "var(--custom-background-card-brightness);\n"
            "  }\n}\n"
        )
    return copies, css


def _check_css_value(field: str, value: str) -> None:
    """Check that the value does not break the rest of the stylesheet."""
    if (
        re.search(r"[;{}\\]|/\*", value)
        or value.count("(") != value.count(")")
        or value.count('"') % 2
        or value.count("'") % 2
    ):
        raise ConfigError(
            f"{field}: not an image path or a valid CSS value: {value}. "
            "Use quotes around values that contain #"
        )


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
