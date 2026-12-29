"""Render a site into a directory of static files."""

import logging
import re
import shutil
import tempfile
import unicodedata
from dataclasses import asdict
from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import unquote, urljoin, urlsplit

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
from piacere.favicon import generate_waves
from piacere.images import PHOTO_SIZES, get_image_size, resize_photo
from piacere.screenshot import (
    SCREENSHOT_SIZE,
    BrowserError,
    open_browser,
    render_icon,
    take_screenshot,
)

if TYPE_CHECKING:
    from playwright.sync_api import Browser

_log = logging.getLogger(__name__)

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
_GENERATED_FAVICON = re.compile(r"waves\(([^()]*)\)", re.IGNORECASE)

# Screenshot of the page as the Open Graph image, with an optional color scheme
_SCREENSHOT = re.compile(r"screenshot\(([^()]*)\)", re.IGNORECASE)

# Media queries for the displays, with same break point as in style.css
_MEDIA = {
    "": "all",
    "mobile": "not all and (min-width: 40rem)",
    "desktop": "(min-width: 40rem)",
}


def build_site(
    site: Site, source_dir: Path, output_dir: Path, render_images: bool = False
) -> list[Path]:
    """Write the site to output_dir and return the written files.

    Local image paths are relative to source_dir. If render_images is
    True, a browser is used to take a screenshot for the Open Graph image and
    to create PNG versions of the favicon.
    """
    photo_urls, photo_files, photo_versions = _resolve_photo(
        site.photo, source_dir
    )
    favicon_svg = _favicon_svg(site)
    if favicon_svg:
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

    og_source, og_name, og_size = None, None, None
    color_scheme = _screenshot_color_scheme(site)
    rendered = {}
    if render_images and (color_scheme or favicon_url == "favicon.svg"):
        rendered = _render_images(site, source_dir, color_scheme)
    if color_scheme:
        og_name = "og-image.png"
        if "og-image.jpg" in rendered:
            og_name = "og-image.jpg"
        og_size = SCREENSHOT_SIZE
    elif site.og:
        og_source, og_name = _resolve_image(
            "og-image", site.og.image, source_dir
        )
        if og_source:
            og_size = get_image_size(og_source.read_bytes())

    html = _env.get_template("index.html").render(
        site=site,
        cards=cards,
        photo_urls=photo_urls,
        favicon_url=favicon_url,
        backgrounds=backgrounds,
        og_image=_absolute_url(site.og.url, og_name) if site.og else None,
        og_image_size=og_size,
        has_png_icons="apple-touch-icon.png" in rendered,
    )

    copied = background_files | card_files | photo_files
    if favicon_source:
        copied[favicon_url] = favicon_source
    if og_source:
        copied[og_name] = og_source

    css = files("piacere").joinpath("static/style.css")
    created = rendered | photo_versions | {
        "index.html": html.encode(),
        "style.css": (
            css.read_text(encoding="utf-8")
            + _colors_css(site.colors)
            + background_css
        ).encode(),
    }
    if favicon_svg:
        created[favicon_url] = favicon_svg.encode()

    output_dir.mkdir(parents=True, exist_ok=True)
    for name, source in copied.items():
        shutil.copyfile(source, output_dir / name)
    for name, content in created.items():
        (output_dir / name).write_bytes(content)
    return [output_dir / name for name in sorted(copied | created)]


def _render_images(
    site: Site, source_dir: Path, color_scheme: str | None
) -> dict[str, bytes]:
    """Return images created with a browser by output name.

    The screenshot is taken only if it has a color scheme, and then a missing
    browser is an error. The PNG icons are optional.
    """
    images = {}
    _log.info("Opening browser to create images...")
    try:
        with (
            tempfile.TemporaryDirectory(prefix="piacere-") as temp_dir,
            open_browser() as browser,
        ):
            page_dir = Path(temp_dir)
            build_site(site, source_dir, page_dir)
            if color_scheme:
                _log.info("Creating preview image...")
                extension, image = take_screenshot(
                    browser, page_dir / "index.html", color_scheme
                )
                images[f"og-image{extension}"] = image
            if (page_dir / "favicon.svg").exists():
                _log.info("Creating PNG versions of the favicon...")
                images |= _render_icons(browser, site, page_dir)
    except BrowserError as error:
        if color_scheme:
            raise ConfigError(
                f"og.image: cannot take a screenshot. {error} "
                "To use an existing image instead, set og.image."
            ) from error
        _log.warning("PNG versions of the favicon not created. %s", error)
        return {}
    return images


def _render_icons(
    browser: "Browser", site: Site, page_dir: Path
) -> dict[str, bytes]:
    """Return PNG versions of the SVG favicon by output name."""
    icons = {}
    # iOS rounds the corners and does not support transparency
    full_bleed_svg = _favicon_svg(site, full_bleed=True)
    if full_bleed_svg:
        (page_dir / "full-bleed.svg").write_bytes(full_bleed_svg.encode())
    for name, image_url, size, background in (
        ("favicon-32x32.png", "favicon.svg", 32, False),
        (
            "apple-touch-icon.png",
            "full-bleed.svg" if full_bleed_svg else "favicon.svg",
            180,
            True,
        ),
    ):
        page = page_dir / "icon.html"
        html = _env.get_template("icon.html").render(
            image_url=image_url, background=background
        )
        page.write_text(html, encoding="utf-8")
        icons[name] = render_icon(browser, page, size)
    return icons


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
            seed = _full_seed(site, generated[2])
            backgrounds.append(generate_background(landscape, name, seed))
    return backgrounds


def _full_seed(site: Site, seed: str) -> str:
    """Combine the optional seed with the title to get different results."""
    seed = seed.strip()
    return f"{site.title}:{seed}" if seed else site.title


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


def _resolve_photo(
    photo: str | None, source_dir: Path
) -> tuple[dict[str, int | None], dict[str, Path], dict[str, bytes]]:
    """Return widths by URL, and files to copy and to create by output name.

    The URLs are from the smallest to the largest. The width can be None only
    if there is a single URL.
    """
    source, url = _resolve_image("photo", photo, source_dir)
    if not source:
        return {url: None} if url else {}, {}, {}

    width, versions = resize_photo(source)
    created = {
        f"photo-{size}.webp": image for size, image in versions.items()
    }
    urls = dict(zip(created, versions))
    if len(versions) == len(PHOTO_SIZES):
        return urls, {}, created
    # The original is the largest version, as it is not larger than all sizes
    return urls | {url: width}, {url: source}, created


def _screenshot_color_scheme(site: Site) -> str | None:
    """Return None if the site does not use a screenshot."""
    if not site.og:
        return None
    match = _SCREENSHOT.fullmatch(site.og.image or "screenshot()")
    if not match:
        return None
    color_scheme = match[1].strip().lower() or "light"
    if color_scheme not in ("light", "dark"):
        raise ConfigError(
            "og.image: expected screenshot(light) or screenshot(dark), "
            f"got {site.og.image}"
        )
    return color_scheme


def _absolute_url(page_url: str, url: str) -> str:
    """Resolve a URL used in the page, as Open Graph needs absolute URLs."""
    parts = urlsplit(page_url)
    path = parts.path
    if "." not in path.rpartition("/")[2]:
        # The page is index.html of a directory, also without the last slash
        path = f"{path.rstrip('/')}/"
    base = parts._replace(path=path, query="", fragment="").geturl()
    return urljoin(base, url)


def _favicon_svg(site: Site, full_bleed: bool = False) -> str | None:
    """Return None if the favicon is an existing image."""
    generated = _GENERATED_FAVICON.fullmatch(site.favicon or "waves()")
    if generated:
        return _env.get_template("favicon.svg").render(
            accent=site.colors.accent,
            full_bleed=full_bleed,
            waves=generate_waves(_full_seed(site, generated[1])),
        )
    if _is_emoji(site.favicon):
        return _env.get_template("favicon-emoji.svg").render(
            emoji=site.favicon
        )
    return None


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
