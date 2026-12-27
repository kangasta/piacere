"""Take a screenshot of the page to use as its preview image."""

from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING

from piacere.config import ConfigError

if TYPE_CHECKING:
    from playwright.sync_api import Page

# The recommended size for Open Graph images
_VIEWPORT = {"width": 1200, "height": 630}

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

_IMAGE_HINT = "or set og.image to use an existing image"


def take_screenshot(page_path: Path, color_scheme: str) -> tuple[str, bytes]:
    """Return an image of the page in ID card mode, and its file extension.

    The color scheme is either light or dark.
    """
    try:
        # Optional dependency that is only needed for the screenshot
        # pylint: disable-next=import-outside-toplevel
        from playwright.sync_api import Error, sync_playwright
    except ImportError as error:
        raise ConfigError(
            "og.image: taking a screenshot requires Playwright. "
            f"Run pip install 'piacere[screenshot]', {_IMAGE_HINT}"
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
            raise ConfigError(
                "og.image: no browser found for taking a screenshot. "
                f"Run playwright install chromium, {_IMAGE_HINT}"
            )
        try:
            page = browser.new_page(
                viewport=_VIEWPORT, color_scheme=color_scheme
            )
            page.goto(page_path.resolve().as_uri())
            css = files("piacere").joinpath("static/id-card.css")
            page.add_style_tag(content=css.read_text(encoding="utf-8"))
            page.evaluate(_FIT_CARD, _MARGIN)
            return _capture(page)
        except Error as error:
            raise ConfigError(
                f"og.image: taking a screenshot failed: {error}"
            ) from error
        finally:
            browser.close()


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
