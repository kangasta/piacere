import io
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from importlib import metadata
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch
from xml.etree import ElementTree

from PIL import Image

from piacere.background import generate_background
from piacere.cli import main
from piacere.config import (
    ConfigError,
    Link,
    LinksCard,
    MarkdownCard,
    Site,
    parse_site,
)
from piacere.generator import build_site
from piacere.images import get_image_size
from piacere.screenshot import _capture

EXAMPLES = Path(__file__).parent.parent / "example"


class TempDirTestCase(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.path = Path(temp_dir.name)


class BuildSiteTest(TempDirTestCase):
    def build(self, site):
        build_site(site, self.path, self.path)
        return (self.path / "index.html").read_text(encoding="utf-8")

    def test_renders_all_fields(self):
        (self.path / "me.JPG").write_bytes(b"image")
        link = Link("Photos", "https://example.com/photos", "From my travels")
        html = self.build(
            Site(
                title="Alex",
                subtitle="Developer",
                photo="me.JPG",
                description="Likes coffee",
                cards=(LinksCard((link,)),),
            )
        )

        self.assertIn("<title>Alex, Developer</title>", html)
        self.assertIn("<h1>Alex</h1>", html)
        self.assertIn('<p class="subtitle">Developer</p>', html)
        self.assertIn('<p class="description">Likes coffee</p>', html)
        self.assertIn('src="photo.jpg"', html)
        self.assertEqual((self.path / "photo.jpg").read_bytes(), b"image")
        self.assertIn('href="https://example.com/photos"', html)
        self.assertIn('<span class="link-title">Photos</span>', html)
        self.assertIn('<span class="description">From my travels</span>', html)

    def test_only_title_is_required(self):
        html = self.build(parse_site({"title": "Alex"}))

        self.assertIn("<title>Alex</title>", html)
        self.assertNotIn("<img", html)
        self.assertIn('<svg class="photo placeholder"', html)
        self.assertNotIn("subtitle", html)
        self.assertNotIn("<nav", html)

    def test_credit_can_be_disabled(self):
        link = 'href="https://github.com/kangasta/piacere"'

        self.assertIn(link, self.build(parse_site({"title": "Alex"})))
        html = self.build(parse_site({"title": "Alex", "credit": False}))
        self.assertNotIn(link, html)
        self.assertNotIn("<footer", html)

    def test_escapes_content(self):
        link = Link(title="A & B", target='"><script>')
        html = self.build(Site(title="<b>A</b>", cards=(LinksCard((link,)),)))

        self.assertNotIn("<b>", html)
        self.assertNotIn("<script>", html)
        self.assertIn("A &amp; B", html)

    def test_links_open_in_new_tab_except_mail_and_phone(self):
        targets = (
            "https://example.com",
            "/cv.pdf",
            "mailto:a@example.com",
            "tel:+123",
        )
        links = tuple(Link(title="Link", target=target) for target in targets)
        html = self.build(Site(title="Alex", cards=(LinksCard(links),)))

        new_tab = ' target="_blank" rel="noopener"'
        self.assertIn(f'href="https://example.com"{new_tab}>', html)
        self.assertIn(f'href="/cv.pdf"{new_tab}>', html)
        self.assertIn('href="mailto:a@example.com">', html)
        self.assertIn('href="tel:+123">', html)

    def build_markdown(self, content):
        card = MarkdownCard(content)
        return self.build(Site(title="Alex", cards=(card,)))

    def test_renders_cards_in_order(self):
        links = {"type": "links", "links": [{"title": "L", "target": "/l"}]}
        first = {"type": "markdown", "content": "First"}
        last = {"type": "markdown", "content": "Last"}
        html = self.build(
            parse_site({"title": "Alex", "cards": [first, links, last]})
        )

        positions = [
            html.index(text) for text in ("<p>First", 'href="/l"', "<p>Last")
        ]
        self.assertEqual(positions, sorted(positions))

    def test_renders_markdown(self):
        html = self.build_markdown(
            "# Title\n\n**bold** ~~old~~\n\n- item\n\n| a |\n| - |\n| b |"
        )

        for expected in (
            "<h2>Title</h2>",
            "<strong>bold</strong> <s>old</s>",
            "<li>item</li>",
            "<td>b</td>",
        ):
            self.assertIn(expected, html)

    def test_markdown_does_not_allow_html_or_scripts(self):
        html = self.build_markdown("<script>x</script> [a](javascript:x)")

        self.assertNotIn("<script>", html)
        self.assertNotIn('href="javascript:', html)

    def test_markdown_links_open_in_new_tab_except_mail(self):
        html = self.build_markdown("[a](https://a.example) [b](mailto:b@c.d)")

        self.assertIn(
            '<a href="https://a.example" target="_blank" rel="noopener">', html
        )
        self.assertIn('<a href="mailto:b@c.d">', html)

    def test_markdown_images(self):
        (self.path / "my cat.PNG").write_bytes(b"cat")
        url = "https://example.com/dog.png"
        html = self.build_markdown(f"![Cat](<my cat.PNG>) ![Dog]({url})")

        self.assertIn('<img src="card-1-image-1.png" alt="Cat"', html)
        self.assertIn(f'<img src="{url}" alt="Dog"', html)
        image = (self.path / "card-1-image-1.png").read_bytes()
        self.assertEqual(image, b"cat")

        with self.assertRaisesRegex(ConfigError, "card-1-image-1: file not"):
            self.build_markdown("![Missing](nope.png)")

    def test_remote_photo_is_linked(self):
        url = "https://example.com/me.jpg"
        html = self.build(Site(title="Alex", photo=url))

        self.assertIn(f'src="{url}"', html)
        self.assertNotIn("placeholder", html)

    def build_default_favicon(self, **fields):
        html = self.build(parse_site({"title": "Alex", **fields}))
        self.assertIn(
            '<link rel="icon" href="favicon.svg" type="image/svg+xml">', html
        )
        svg = (self.path / "favicon.svg").read_text(encoding="utf-8")
        ElementTree.fromstring(svg)
        return svg

    def test_default_favicon_depends_on_title(self):
        svg = self.build_default_favicon()

        self.assertEqual(svg.count("<path"), 2)
        self.assertEqual(self.build_default_favicon(), svg)
        self.assertNotEqual(self.build_default_favicon(title="Sam"), svg)

    def test_generated_favicon_with_seed(self):
        default = self.build_default_favicon()
        seeded = self.build_default_favicon(favicon="waves(1234)")

        self.assertEqual(
            self.build_default_favicon(favicon="waves()"), default
        )
        self.assertEqual(
            self.build_default_favicon(favicon="Waves( 1234 )"), seeded
        )
        for other in (
            default,
            self.build_default_favicon(favicon="waves(1)"),
            self.build_default_favicon(title="Sam", favicon="waves(1234)"),
        ):
            self.assertNotEqual(other, seeded)

    def test_default_favicon_uses_accent_color(self):
        accent = re.compile(r"--accent: (.*);")
        colors = accent.findall(self.build_default_favicon())
        css = (self.path / "style.css").read_text(encoding="utf-8")
        self.assertEqual(len(colors), 2)
        self.assertEqual(colors, accent.findall(css))

        color = "light-dark(tomato, #ff8866)"
        svg = self.build_default_favicon(colors={"accent": color})
        self.assertEqual(accent.findall(svg), [color])

    def test_favicon_emoji(self):
        # Single character, joined sequence, flag, and keycap
        for emoji in ("🦊", "👩🏽‍💻", "🇫🇮", "1️⃣"):
            with self.subTest(emoji=emoji):
                site = parse_site({"title": "Alex", "favicon": emoji})
                html = self.build(site)

                self.assertIn('href="favicon.svg"', html)
                svg = (self.path / "favicon.svg").read_text(encoding="utf-8")
                self.assertIn(f">{emoji}</text>", svg)

    def test_favicon_image(self):
        for name in ("icon.PNG", "🌊.png"):
            with self.subTest(name=name):
                (self.path / name).write_bytes(b"image")
                html = self.build(Site(title="Alex", favicon=name))

                self.assertIn('href="favicon.png"', html)
                image = (self.path / "favicon.png").read_bytes()
                self.assertEqual(image, b"image")

    def test_missing_favicon(self):
        for favicon in ("nope.png", "nope"):
            with self.subTest(favicon=favicon):
                message = "favicon: file not found"
                with self.assertRaisesRegex(ConfigError, message):
                    self.build(Site(title="Alex", favicon=favicon))

    def test_overrides_default_colors(self):
        self.build(Site(title="Alex"))
        default = (self.path / "style.css").read_text(encoding="utf-8")

        colors = {
            "foreground": "rgb(1 2 3 / 50%)",
            "background": "light-dark(white, #000000)",
            "accent": "tomato",
        }
        self.build(parse_site({"title": "Alex", "colors": colors}))
        css = (self.path / "style.css").read_text(encoding="utf-8")

        self.assertEqual(
            css.removeprefix(default),
            "\n:root {\n"
            "  --foreground: rgb(1 2 3 / 50%);\n"
            "  --background: light-dark(white, #000000);\n"
            "  --accent: tomato;\n"
            "}\n",
        )

    def test_missing_photo_writes_nothing(self):
        output = self.path / "public"
        with self.assertRaisesRegex(ConfigError, "photo: file not found"):
            build_site(Site(title="Alex", photo="nope.jpg"), self.path, output)
        self.assertFalse(output.exists())


class BackgroundTest(TempDirTestCase):
    def build(self, **fields):
        site = parse_site({"title": "Alex", **fields})
        build_site(site, self.path, self.path / "public")
        return tuple(
            (self.path / "public" / name).read_text(encoding="utf-8")
            for name in ("index.html", "style.css")
        )

    def test_generated_by_default(self):
        html, css = self.build()

        self.assertIn('<svg class="background background-mobile"', html)
        self.assertIn('<svg class="background background-desktop"', html)
        self.assertIn("var(--accent)", html)
        self.assertNotIn("--page-background:", css)

    def test_generated_depends_only_on_title(self):
        html, _ = self.build()

        self.assertEqual(self.build(), self.build())
        self.assertNotEqual(self.build(title="Sam")[0], html)

    def test_default_is_waves_for_mobile_and_valley_for_desktop(self):
        default = self.build()

        self.assertEqual(
            self.build(background={"mobile": "waves()"}), default
        )
        self.assertEqual(
            self.build(background={"desktop": "valley()"}), default
        )
        self.assertNotEqual(self.build(background="waves()"), default)
        self.assertNotEqual(self.build(background="valley()"), default)

    def test_generated_with_seed(self):
        for name in ("valley", "waves"):
            with self.subTest(name=name):
                seeded = self.build(background=f"{name}(1234)")

                self.assertEqual(
                    self.build(background=f"{name}( 1234 )"), seeded
                )
                for other in (f"{name}()", f"{name}(1)"):
                    self.assertNotEqual(self.build(background=other), seeded)
                self.assertNotEqual(
                    self.build(title="Sam", background=f"{name}(1234)"),
                    seeded,
                )

    def test_hill_gradients_have_same_direction(self):
        for name in ("mobile", "desktop"):
            layers = generate_background("valley", name, "Alex").layers
            slopes = [
                (layer.end[0] - layer.start[0])
                / (layer.end[1] - layer.start[1])
                for layer in layers
            ]
            for slope in slopes:
                self.assertAlmostEqual(slope, slopes[0], delta=0.05)

    def test_valley_with_seed_only_for_desktop(self):
        html, css = self.build(
            background={"mobile": "tomato", "desktop": "valley(1234)"}
        )

        self.assertNotIn('<svg class="background background-mobile"', html)
        self.assertIn('<svg class="background background-desktop"', html)
        self.assertIn("--page-background: tomato;", css)
        self.assertEqual(css.count("--page-background:"), 1)

    def test_same_value_for_mobile_and_desktop(self):
        (self.path / "beach (1).JPG").write_bytes(b"image")
        for value, expected in (
            (
                "beach (1).JPG",
                'url("background.jpg") center / cover no-repeat',
            ),
            (
                "https://example.com/bg?size=1",
                'url("https://example.com/bg?size=1") '
                "center / cover no-repeat",
            ),
            ("linear-gradient(#fff, 50.5%, red)",) * 2,
            ("#123456",) * 2,
        ):
            with self.subTest(value=value):
                html, css = self.build(background=value)

                self.assertNotIn("<svg class=\"background", html)
                self.assertIn(
                    "@media all {\n  :root {\n"
                    f"    --page-background: {expected};\n"
                    "    --card-opacity: "
                    "var(--custom-background-card-opacity);\n",
                    css,
                )
        image = (self.path / "public" / "background.jpg").read_bytes()
        self.assertEqual(image, b"image")

    def test_different_values_for_mobile_and_desktop(self):
        (self.path / "wide.png").write_bytes(b"wide")
        html, css = self.build(
            background={"mobile": "tomato", "desktop": "wide.png"}
        )

        self.assertNotIn("<svg class=\"background", html)
        self.assertIn(
            "@media not all and (min-width: 40rem) {\n  :root {\n"
            "    --page-background: tomato;\n",
            css,
        )
        self.assertIn(
            "@media (min-width: 40rem) {\n  :root {\n"
            '    --page-background: url("background-desktop.png") ',
            css,
        )
        image = (self.path / "public" / "background-desktop.png").read_bytes()
        self.assertEqual(image, b"wide")

    def test_missing_value_uses_generated_background(self):
        html, css = self.build(background={"desktop": "tomato"})

        self.assertIn('<svg class="background background-mobile"', html)
        self.assertNotIn('<svg class="background background-desktop"', html)
        self.assertEqual(css.count("--page-background:"), 1)

    def test_none_uses_only_background_color(self):
        html, css = self.build(background="none")

        self.assertNotIn('<svg class="background', html)
        self.assertNotIn("--page-background:", css)

    def test_invalid_values(self):
        for value, message in (
            (None, "background: value is empty. Use quotes"),
            ({"mobile": None}, "background.mobile: value is empty"),
            ({"tablet": "red"}, r"background: unknown field\(s\): tablet"),
            (["red"], "background: expected text"),
            ("nope.png", "background: file not found"),
            ({"mobile": "nope.png"}, "background-mobile: file not found"),
            ("linear-gradient(red,", "background: not an image path or a"),
            ("red; } body { color: red", "background: not an image path or a"),
        ):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ConfigError, message):
                    self.build(background=value)


class OpenGraphTest(TempDirTestCase):
    def build(self, og, render_images=False, **fields):
        site = parse_site({"title": "A & B", "og": og, **fields})
        build_site(site, self.path, self.path / "public", render_images)
        return (self.path / "public/index.html").read_text(encoding="utf-8")

    def assert_property(self, html, name, content):
        self.assertIn(
            f'<meta property="og:{name}" content="{content}">', html
        )

    def test_not_added_without_url(self):
        for og in (None, {}, {"url": ""}, {"image": "nope.png"}):
            with self.subTest(og=og):
                html = self.build(og)
                for text in ("og:", "twitter:", "canonical"):
                    self.assertNotIn(text, html)

    def test_local_image(self):
        (self.path / "me.JPG").write_bytes(b"image")
        html = self.build(
            {"url": "https://example.com/me", "image": "me.JPG"},
            subtitle="Developer",
            description="Likes\ncoffee",
        )

        self.assert_property(html, "title", "A &amp; B, Developer")
        self.assert_property(html, "type", "website")
        self.assert_property(html, "url", "https://example.com/me")
        self.assert_property(html, "description", "Likes coffee")
        self.assert_property(
            html, "image", "https://example.com/me/og-image.jpg"
        )
        image = (self.path / "public/og-image.jpg").read_bytes()
        self.assertEqual(image, b"image")

    def test_image_url(self):
        image = "https://cdn.example.com/me.png"
        for page, configured, expected in (
            ("https://a.example", image, image),
            ("https://a.example", None, "https://a.example/og-image.png"),
            ("https://a.example/b/", None, "https://a.example/b/og-image.png"),
            (
                "https://a.example/b/index.html?c=d/e.f#g",
                None,
                "https://a.example/b/og-image.png",
            ),
        ):
            with self.subTest(page=page, configured=configured):
                html = self.build({"url": page, "image": configured})
                self.assert_property(html, "image", expected)

    def test_card_type_and_canonical_url(self):
        html = self.build({"url": "https://a.example/?b&c"})

        self.assertIn(
            '<meta name="twitter:card" content="summary_large_image">', html
        )
        self.assertIn(
            '<link rel="canonical" href="https://a.example/?b&amp;c">', html
        )

    def test_dimensions_of_configured_image(self):
        Image.new("RGB", (1024, 512)).save(self.path / "me.png")
        (self.path / "me.webp").write_bytes(b"image")
        og = {"url": "https://a.example"}

        html = self.build(og | {"image": "me.png"})
        self.assert_property(html, "image:width", "1024")
        self.assert_property(html, "image:height", "512")
        # Not known
        for image in ("me.webp", "https://a.example/b.png"):
            with self.subTest(image=image):
                html = self.build(og | {"image": image})
                self.assertNotIn("og:image:", html)

    def test_optional_fields_are_left_out(self):
        og = {"url": "https://a.example", "image": "https://a.example/b.png"}

        html = self.build(og)
        self.assert_property(html, "title", "A &amp; B")
        self.assertNotIn("og:description", html)

        html = self.build(og, subtitle="Developer")
        self.assert_property(html, "title", "A &amp; B, Developer")
        self.assertNotIn("og:description", html)

    def test_default_image_is_screenshot(self):
        html = self.build(
            {"url": "https://a.example"}, True, background="none"
        )

        image = (self.path / "public/og-image.png").read_bytes()
        self.assertEqual(image[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(get_image_size(image), (1200, 630))
        self.assert_property(html, "image:width", "1200")
        self.assert_property(html, "image:height", "630")

    def test_screenshot_color_scheme(self):
        for image, expected in (
            (None, "light"),
            ("screenshot()", "light"),
            ("screenshot(light)", "light"),
            ("Screenshot( Dark )", "dark"),
        ):
            with (
                self.subTest(image=image),
                patch("piacere.generator.open_browser", MagicMock()),
                patch(
                    "piacere.generator.take_screenshot",
                    return_value=(".png", b"png"),
                ) as screenshot,
                patch("piacere.generator.render_icon", return_value=b"png"),
            ):
                html = self.build(
                    {"url": "https://a.example", "image": image}, True
                )
                self.assert_property(
                    html, "image", "https://a.example/og-image.png"
                )
                self.assertEqual(screenshot.call_args.args[2], expected)

    def test_invalid_screenshot_color_scheme(self):
        og = {"url": "https://a.example", "image": "screenshot(blue)"}
        with self.assertRaisesRegex(ConfigError, "og.image: expected screen"):
            self.build(og)

    def test_light_and_dark_screenshots_are_different(self):
        images = []
        for scheme in ("light", "dark"):
            image = f"screenshot({scheme})"
            self.build({"url": "https://a.example", "image": image}, True)
            images.append((self.path / "public/og-image.jpg").read_bytes())

        self.assertFalse(images[0] == images[1], "screenshots are the same")

    def test_screenshot_shows_only_basic_details(self):
        og = {"url": "https://a.example"}
        links = {"type": "links", "links": [{"title": "L", "target": "/l"}]}
        text = {"type": "markdown", "content": "Text"}
        images = []
        for fields in ({"credit": False}, {"cards": [text, links]}):
            self.build(og, True, **fields)
            images.append((self.path / "public/og-image.jpg").read_bytes())

        self.assertTrue(images[0] == images[1], "screenshots are different")

    def test_large_screenshot_is_saved_as_jpeg(self):
        html = self.build({"url": "https://a.example"}, True)

        self.assert_property(html, "image", "https://a.example/og-image.jpg")
        self.assertFalse((self.path / "public/og-image.png").exists())
        image = (self.path / "public/og-image.jpg").read_bytes()
        self.assertEqual(image[:3], b"\xff\xd8\xff")
        self.assertLessEqual(len(image), 475_000)
        self.assertEqual(get_image_size(image), (1200, 630))

    def test_screenshot_quality_is_lowered_until_it_fits(self):
        def page(sizes):
            return Mock(screenshot=Mock(side_effect=map(bytes, sizes)))

        for sizes, expected in (
            ([475_000], (".png", 475_000)),
            ([475_001, 475_000], (".jpg", 475_000)),
            ([900_000, 700_000, 400_000], (".jpg", 400_000)),
            # Uses the smallest one if none of them fits
            ([900_000, 800_000, 700_000, 600_000, 500_000], (".jpg", 500_000)),
        ):
            with self.subTest(sizes=sizes):
                extension, image = _capture(page(sizes))
                self.assertEqual((extension, len(image)), expected)

    def test_missing_playwright_writes_nothing(self):
        with patch.dict("sys.modules", {"playwright.sync_api": None}):
            with self.assertRaisesRegex(ConfigError, r"piacere\[screenshot\]"):
                self.build({"url": "https://a.example"}, True)
        self.assertFalse((self.path / "public").exists())

    def test_missing_image(self):
        with self.assertRaisesRegex(ConfigError, "og-image: file not found"):
            self.build({"url": "https://a.example", "image": "nope.png"})


class PngIconsTest(TempDirTestCase):
    LINKS = (
        '<link rel="icon" href="favicon-32x32.png" type="image/png" '
        'sizes="32x32">',
        '<link rel="apple-touch-icon" href="apple-touch-icon.png">',
    )

    def build(self, **fields):
        site = parse_site({"title": "Alex", **fields})
        output = self.path / "public"
        build_site(site, self.path, output, render_images=True)
        return (output / "index.html").read_text(encoding="utf-8")

    def assert_icons(self, html):
        for link in self.LINKS:
            self.assertIn(link, html)
        for name, size in (("favicon-32x32", 32), ("apple-touch-icon", 180)):
            icon = (self.path / f"public/{name}.png").read_bytes()
            self.assertEqual(get_image_size(icon), (size, size))

    def test_created_from_svg_favicons(self):
        (self.path / "me.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"/>'
        )
        for favicon in ("waves()", "🦊", "me.svg"):
            with self.subTest(favicon=favicon):
                self.assert_icons(self.build(favicon=favicon))

    def test_not_created_from_other_favicons(self):
        (self.path / "me.png").write_bytes(b"image")
        for favicon in ("me.png", "https://a.example/b.svg"):
            with (
                self.subTest(favicon=favicon),
                patch("piacere.generator.open_browser") as open_browser,
            ):
                html = self.build(favicon=favicon)
                self.assertNotIn("apple-touch-icon", html)
                open_browser.assert_not_called()

    def test_invalid_svg(self):
        (self.path / "me.svg").write_text("image")
        with self.assertRaisesRegex(ConfigError, "favicon: not a valid"):
            self.build(favicon="me.svg")

    def test_site_is_built_without_playwright(self):
        with (
            patch.dict("sys.modules", {"playwright.sync_api": None}),
            self.assertLogs("piacere", "WARNING") as logs,
        ):
            html = self.build()

        self.assertIn("piacere[screenshot]", logs.output[0])
        self.assertIn('href="favicon.svg"', html)
        self.assertNotIn("apple-touch-icon", html)


class ImagesTest(TempDirTestCase):
    def save(self, name, size, mode="RGB", **options):
        Image.new(mode, size).save(self.path / name, **options)

    def build(self, photo):
        output = self.path / "public"
        build_site(Site(title="Alex", photo=photo), self.path, output)
        html = (output / "index.html").read_text(encoding="utf-8")
        photos = {}
        for path in output.glob("photo*"):
            with Image.open(path) as image:
                photos[path.name] = image.size
        return re.search("<img[^>]*>", html)[0], photos

    def test_image_size(self):
        for name in ("a.png", "a.jpg"):
            self.save(name, (120, 63))
            data = (self.path / name).read_bytes()
            self.assertEqual(get_image_size(data), (120, 63))
        for data in (b"", b"<svg/>", b"\x89PNG\r\n\x1a\n", b"\xff\xd8"):
            with self.subTest(data=data):
                self.assertIsNone(get_image_size(data))

    def test_large_photo_is_replaced_with_square_versions(self):
        for name in ("a.JPG", "b.png", "c.webp"):
            with self.subTest(name=name):
                self.save(name, (1500, 1025))
                img, photos = self.build(name)
                self.assertEqual(
                    photos,
                    {
                        "photo-512.webp": (512, 512),
                        "photo-1024.webp": (1024, 1024),
                    },
                )
                self.assertIn('src="photo-1024.webp"', img)
                self.assertIn(
                    'srcset="photo-512.webp 512w, photo-1024.webp 1024w" '
                    'sizes="',
                    img,
                )

    def test_original_is_used_if_not_larger_than_all_versions(self):
        self.save("me.png", (1100, 1024))
        img, photos = self.build("me.png")

        self.assertEqual(
            photos,
            {"photo-512.webp": (512, 512), "photo.png": (1100, 1024)},
        )
        self.assertIn('src="photo.png"', img)
        self.assertIn('"photo-512.webp 512w, photo.png 1100w"', img)

    def test_small_photo_is_copied(self):
        self.save("me.png", (2000, 512))
        img, photos = self.build("me.png")

        self.assertEqual(photos, {"photo.png": (2000, 512)})
        self.assertNotIn("srcset", img)

    def test_photo_is_cropped_from_center(self):
        image = Image.new("RGB", (1200, 3000), "red")
        image.paste("blue", (0, 900, 1200, 2100))
        image.save(self.path / "me.png")
        self.build("me.png")

        with Image.open(self.path / "public/photo-512.webp") as result:
            for y in (5, 256, 506):
                red, _, blue = result.getpixel((256, y))
                self.assertGreater(blue, red)

    def test_rotation_is_applied_and_metadata_removed(self):
        image = Image.new("RGB", (1600, 1200), "red")
        image.paste("blue", (800, 0, 1600, 1200))
        exif = Image.Exif()
        exif[0x0112] = 6  # Rotate 90 degrees clockwise
        exif[0x010F] = "Camera"
        for name in ("me.jpg", "me.png", "me.webp"):
            with self.subTest(name=name):
                image.save(
                    self.path / name, exif=exif, icc_profile=b"profile"
                )
                self.build(name)
                path = self.path / "public" / "photo-512.webp"
                with Image.open(path) as result:
                    red, _, blue = result.convert("RGB").getpixel((256, 20))
                    self.assertGreater(red, blue)
                    self.assertFalse(result.getexif())
                    self.assertEqual(result.info["icc_profile"], b"profile")

    def test_transparency_is_kept(self):
        self.save("me.png", (600, 600), "P", transparency=0)
        self.build("me.png")

        with Image.open(self.path / "public/photo-512.webp") as result:
            self.assertEqual(result.getpixel((0, 0))[3], 0)

    def test_other_color_spaces(self):
        for mode in ("L", "CMYK"):
            with self.subTest(mode=mode):
                self.save("me.jpg", (600, 600), mode, icc_profile=b"profile")
                self.build("me.jpg")
                path = self.path / "public/photo-512.webp"
                with Image.open(path) as result:
                    self.assertEqual(result.mode, "RGB")
                    self.assertNotIn("icc_profile", result.info)

        self.save("me.png", (600, 600), "I;16")
        (self.path / "public/photo-512.webp").unlink()
        self.assertEqual(
            self.build("me.png")[1].get("photo.png"), (600, 600)
        )
        self.assertFalse((self.path / "public/photo-512.webp").exists())

    def test_photo_with_multiple_images(self):
        images = [Image.new("RGB", (600, 600), c) for c in ("red", "blue")]
        options = {"save_all": True, "append_images": images[1:]}
        # Phones save additional images, but animations are copied as they are
        images[0].save(self.path / "me.jpg", "MPO", **options)
        images[0].save(self.path / "me.webp", **options)

        self.assertNotIn("srcset", self.build("me.webp")[0])
        self.assertIn("photo-512.webp", self.build("me.jpg")[1])

    def test_broken_photo(self):
        self.save("me.png", (600, 600))
        data = (self.path / "me.png").read_bytes()
        (self.path / "me.png").write_bytes(data[:len(data) // 2])
        with self.assertRaisesRegex(ConfigError, "photo: cannot resize"):
            self.build("me.png")

    def test_changed_photo_is_resized_again(self):
        self.save("me.png", (600, 600))
        self.assertIn("photo.png", self.build("me.png")[1])
        self.save("me.png", (1200, 1200))
        self.assertIn("photo-1024.webp", self.build("me.png")[1])


class ParseSiteTest(unittest.TestCase):
    def test_invalid_config(self):
        cases = [
            (None, "site: expected a mapping"),
            ({}, "title: required"),
            ({"title": 42}, "title: expected text"),
            ({"title": "A", "foto": "x"}, r"unknown field\(s\): foto"),
            ({"title": "A", "links": []}, r"unknown field\(s\): links"),
            ({"title": "A", "cards": {}}, "cards: expected a list"),
            ({"title": "A", "credit": "no"}, "credit: expected true or"),
            ({"title": "A", "credit": None}, "credit: expected true or"),
        ]
        for card, message in (
            ("x", r"cards\[0\]: expected a mapping"),
            ({}, r"cards\[0\]\.type: required"),
            ({"type": "x"}, r"cards\[0\]\.type: expected links or markdown"),
            ({"type": "links"}, r"cards\[0\]\.links: required"),
            (
                {"type": "links", "links": {"title": "x"}},
                r"cards\[0\]\.links: expected a list",
            ),
            (
                {"type": "links", "links": [{"title": "x"}]},
                r"cards\[0\]\.links\[0\]\.target: required",
            ),
            ({"type": "markdown"}, r"cards\[0\]\.content: required"),
            (
                {"type": "markdown", "content": "x", "links": []},
                r"cards\[0\]: unknown field\(s\): links",
            ),
        ):
            cases.append(({"title": "A", "cards": [card]}, message))
        for colors, message in (
            ("blue", "colors: expected a mapping"),
            ({"text": "red"}, r"colors: unknown field\(s\): text"),
            ({"background": {"primary": "red"}}, "colors.background: expect"),
            ({"accent": None}, "colors.accent: .*empty.*Use quotes"),
            ({"accent": "light-dark(#fff,"}, "colors.accent: not a valid"),
            ({"accent": "#12"}, "colors.accent: not a valid color"),
            ({"accent": "red; }"}, "colors.accent: not a valid color"),
            ({"accent": "rgb((1)"}, "colors.accent: not a valid color"),
        ):
            cases.append(({"title": "A", "colors": colors}, message))
        for og, message in (
            ("https://a.example", "og: expected a mapping"),
            ({"title": "x"}, r"og: unknown field\(s\): title"),
            ({"url": 1}, "og.url: expected text"),
            ({"url": "a.example"}, r"og.url: expected an http\(s\) URL"),
            ({"url": "https://"}, r"og.url: expected an http\(s\) URL"),
            ({"url": "https://[a"}, r"og.url: expected an http\(s\) URL"),
        ):
            cases.append(({"title": "A", "og": og}, message))
        for data, message in cases:
            with self.subTest(data=data):
                with self.assertRaisesRegex(ConfigError, message):
                    parse_site(data)


class VersionCommandTest(unittest.TestCase):
    def run_command(self):
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(main(["version"]), 0)
        version, empty, title, *lines = stdout.getvalue().splitlines()
        self.assertEqual((empty, title), ("", "Dependencies:"))
        for line in lines:
            self.assertRegex(line, r"^  \w")
        return version, dict(line.split(maxsplit=1) for line in lines)

    def test_prints_versions(self):
        version, versions = self.run_command()

        self.assertRegex(version, r"^\d+\.\d+")
        self.assertEqual(
            list(versions),
            [
                "Jinja2",
                "markdown-it-py",
                "pillow",
                "PyYAML",
                "playwright",
                "Python",
            ],
        )
        for name, version in versions.items():
            with self.subTest(name=name):
                self.assertRegex(version, r"^\d+\.\d+")

    def test_missing_optional_dependency(self):
        def version(name):
            if name == "playwright":
                raise metadata.PackageNotFoundError(name)
            return "1.0"

        with patch("piacere.cli.metadata.version", version):
            piacere_version, versions = self.run_command()
        self.assertEqual(versions["playwright"], "N/A (not installed)")
        self.assertEqual(piacere_version, "1.0")


class BuildCommandTest(TempDirTestCase):
    def test_builds_examples(self):
        common = {
            "index.html",
            "style.css",
            "favicon.svg",
            "favicon-32x32.png",
            "apple-touch-icon.png",
        }
        for name, files in (
            ("with-photo", common | {"photo.svg", "og-image.jpg"}),
            ("with-colors", common),
        ):
            with self.subTest(name=name):
                config = EXAMPLES / f"{name}.yaml"
                output = self.path / name / "public"

                stderr = io.StringIO()
                with redirect_stdout(io.StringIO()), redirect_stderr(stderr):
                    status = main(["build", str(config), "-o", str(output)])

                self.assertEqual(status, 0)
                self.assertEqual({p.name for p in output.iterdir()}, files)
                messages = [
                    "Opening browser to create images...",
                    "Creating preview image...",
                    "Creating PNG versions of the favicon...",
                    "",
                ]
                if "og-image.jpg" not in files:
                    del messages[1]
                self.assertEqual(stderr.getvalue().splitlines(), messages)

    def test_lists_written_files_with_sizes(self):
        for name, size in (("me.jpg", 1_250_000), ("cat.png", 999)):
            (self.path / name).write_bytes(b"x" * size)
        config = self.path / "site.yaml"
        config.write_text(
            "title: Alex\nphoto: me.jpg\n"
            "cards: [{type: markdown, content: '![Cat](cat.png)'}]"
        )
        output = self.path / "public"
        output.mkdir()
        (output / "other.txt").write_text("Not written by the build")

        stdout = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(io.StringIO()):
            main(["build", str(config), "-o", str(output)])

        title, *lines = stdout.getvalue().splitlines()
        self.assertEqual(title, f"Site written to {output}:")
        self.assertEqual(
            [line.split()[0] for line in lines],
            [
                "apple-touch-icon.png",
                "card-1-image-1.png",
                "favicon-32x32.png",
                "favicon.svg",
                "index.html",
                "photo.jpg",
                "style.css",
            ],
        )
        self.assertRegex(lines[1], r"^  card-1-image-1\.png +999 B$")
        self.assertRegex(lines[4], r"^  index\.html +\d+\.\d kB$")
        self.assertRegex(lines[5], r"^  photo\.jpg +1\.2 MB$")

    def test_no_messages_without_slow_tasks(self):
        (self.path / "me.png").write_bytes(b"image")
        config = self.path / "site.yaml"
        config.write_text("title: Alex\nfavicon: me.png")

        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            main(["build", str(config), "-o", str(self.path / "public")])

        self.assertEqual(stderr.getvalue(), "")
        self.assertTrue(stdout.getvalue().startswith("Site written to"))

    def test_reports_errors(self):
        invalid = self.path / "invalid.yaml"
        invalid.write_text("title: [")
        empty_title = self.path / "empty_title.yaml"
        empty_title.write_text("title: ''")

        for config in (self.path / "missing.yaml", invalid, empty_title):
            with self.subTest(config=config.name):
                stderr = io.StringIO()
                output = self.path / "out"
                with redirect_stderr(stderr):
                    status = main(["build", str(config), "-o", str(output)])
                self.assertEqual(status, 1)
                self.assertTrue(stderr.getvalue().startswith("error: "))


if __name__ == "__main__":
    unittest.main()
