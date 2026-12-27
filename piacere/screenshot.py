"""Create images with a browser, such as a screenshot of the page."""

from collections.abc import Iterator
from contextlib import contextmanager
from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING

from piacere.config import ConfigError

if TYPE_CHECKING:
    from playwright.sync_api import Browser, Page

# The recommended size for Open Graph images
SCREENSHOT_SIZE = (1200, 630)

# Scale the card to fill the height of the image, except for the margins
_FIT_CARD = """margin => {
  const height = document.querySelector(".profile").offsetHeight;
  const zoom = (window.innerHeight - 2 * margin) / height;
  document.querySelector("main").style.zoom = zoom;
}"""
_MARGIN = 40

# Some apps do not show large preview images. The grain in the backgrounds does
# not compress well as PNG, so larger images are saved as JPEG instead.
_MAX_SIZE = 475_000
_JPEG_QUALITIES = (95, 85, 70, 50)

# Chromium installed with Playwright, and browsers installed by the user
_CHANNELS = (None, "chrome", "msedge")


class BrowserError(Exception):
    """There is no browser to use, or using it failed."""


@contextmanager
def open_browser() -> Iterator["Browser"]:
    try:
        # Optional dependency that is only needed for creating images
        # pylint: disable-next=import-outside-toplevel
        from playwright.sync_api import Error, sync_playwright
    except ImportError as error:
        raise BrowserError(
            "Playwright is not installed. "
            "Run pip install 'piacere[screenshot]' to install it."
        ) from error

    with sync_playwright() as playwright:
        browser = None
        for channel in _CHANNELS:
            try:
                browser = playwright.chromium.launch(channel=channel)
                break
            except Error:
                continue
        if browser is None:
            raise BrowserError(
                "No browser found. "
                "Run playwright install chromium to install one."
            )
        try:
            yield browser
        except Error as error:
            raise BrowserError(str(error)) from error
        finally:
            browser.close()


def take_screenshot(
    browser: "Browser", page_path: Path, color_scheme: str
) -> tuple[str, bytes]:
    """Return an image of the page in ID card mode, and its file extension.

    The color scheme is either light or dark.
    """
    page = _open_page(browser, page_path, SCREENSHOT_SIZE, color_scheme)
    css = files("piacere").joinpath("static/id-card.css")
    page.add_style_tag(content=css.read_text(encoding="utf-8"))
    page.evaluate(_FIT_CARD, _MARGIN)
    return _capture(page)


def render_icon(browser: "Browser", page_path: Path, size: int) -> bytes:
    """Return a PNG image of a page with only the icon, in light mode."""
    page = _open_page(browser, page_path, (size, size), "light")
    if not page.evaluate("document.images[0].naturalWidth"):
        raise ConfigError("favicon: not a valid image")
    return page.screenshot(omit_background=True)


def _open_page(
    browser: "Browser", path: Path, size: tuple[int, int], color_scheme: str
) -> "Page":
    width, height = size
    page = browser.new_page(
        viewport={"width": width, "height": height}, color_scheme=color_scheme
    )
    page.goto(path.resolve().as_uri())
    return page


def _capture(page: "Page") -> tuple[str, bytes]:
    """Use the best quality that fits the maximum size, or the smallest."""
    image = page.screenshot()
    if len(image) <= _MAX_SIZE:
        return ".png", image
    for quality in _JPEG_QUALITIES:
        image = page.screenshot(type="jpeg", quality=quality)
        if len(image) <= _MAX_SIZE:
            break
    return ".jpg", image
