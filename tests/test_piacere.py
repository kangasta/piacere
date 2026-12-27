import io
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch
from xml.etree import ElementTree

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
        self.assertIn('<link rel="icon" href="favicon.svg">', html)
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
    def build(self, og, **fields):
        site = parse_site({"title": "A & B", "og": og, **fields})
        build_site(site, self.path, self.path / "public")
        return (self.path / "public/index.html").read_text(encoding="utf-8")

    def assert_property(self, html, name, content):
        self.assertIn(
            f'<meta property="og:{name}" content="{content}">', html
        )

    def test_not_added_without_url(self):
        with patch("piacere.generator.take_screenshot") as screenshot:
            for og in (None, {}, {"url": ""}, {"image": "nope.png"}):
                with self.subTest(og=og):
                    self.assertNotIn("og:", self.build(og))
        screenshot.assert_not_called()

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
            with (
                self.subTest(page=page, configured=configured),
                patch(
                    "piacere.generator.take_screenshot",
                    return_value=(".png", b"png"),
                ),
            ):
                html = self.build({"url": page, "image": configured})
                self.assert_property(html, "image", expected)

    def test_optional_fields_are_left_out(self):
        og = {"url": "https://a.example", "image": "https://a.example/b.png"}

        html = self.build(og)
        self.assert_property(html, "title", "A &amp; B")
        self.assertNotIn("og:description", html)

        html = self.build(og, subtitle="Developer")
        self.assert_property(html, "title", "A &amp; B, Developer")
        self.assertNotIn("og:description", html)

    def test_default_image_is_screenshot(self):
        self.build({"url": "https://a.example"}, background="none")

        image = (self.path / "public/og-image.png").read_bytes()
        self.assertEqual(image[:8], b"\x89PNG\r\n\x1a\n")
        width, height = image[16:20], image[20:24]
        self.assertEqual(int.from_bytes(width), 1200)
        self.assertEqual(int.from_bytes(height), 630)

    def test_screenshot_color_scheme(self):
        for image, expected in (
            (None, "light"),
            ("screenshot()", "light"),
            ("screenshot(light)", "light"),
            ("Screenshot( Dark )", "dark"),
        ):
            with (
                self.subTest(image=image),
                patch(
                    "piacere.generator.take_screenshot",
                    return_value=(".png", b"png"),
                ) as screenshot,
            ):
                html = self.build({"url": "https://a.example", "image": image})
                self.assert_property(
                    html, "image", "https://a.example/og-image.png"
                )
                self.assertEqual(screenshot.call_args.args[1], expected)

    def test_invalid_screenshot_color_scheme(self):
        og = {"url": "https://a.example", "image": "screenshot(blue)"}
        with self.assertRaisesRegex(ConfigError, "og.image: expected screen"):
            self.build(og)

    def test_light_and_dark_screenshots_are_different(self):
        images = []
        for scheme in ("light", "dark"):
            image = f"screenshot({scheme})"
            self.build({"url": "https://a.example", "image": image})
            images.append((self.path / "public/og-image.jpg").read_bytes())

        self.assertFalse(images[0] == images[1], "screenshots are the same")

    def test_screenshot_shows_only_basic_details(self):
        og = {"url": "https://a.example"}
        links = {"type": "links", "links": [{"title": "L", "target": "/l"}]}
        text = {"type": "markdown", "content": "Text"}
        images = []
        for fields in ({"credit": False}, {"cards": [text, links]}):
            self.build(og, **fields)
            images.append((self.path / "public/og-image.jpg").read_bytes())

        self.assertTrue(images[0] == images[1], "screenshots are different")

    def test_large_screenshot_is_saved_as_jpeg(self):
        html = self.build({"url": "https://a.example"})

        self.assert_property(html, "image", "https://a.example/og-image.jpg")
        self.assertFalse((self.path / "public/og-image.png").exists())
        image = (self.path / "public/og-image.jpg").read_bytes()
        self.assertEqual(image[:3], b"\xff\xd8\xff")
        self.assertLessEqual(len(image), 475_000)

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
                self.build({"url": "https://a.example"})
        self.assertFalse((self.path / "public").exists())

    def test_missing_image(self):
        with self.assertRaisesRegex(ConfigError, "og-image: file not found"):
            self.build({"url": "https://a.example", "image": "nope.png"})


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


class BuildCommandTest(TempDirTestCase):
    def test_builds_examples(self):
        common = {"index.html", "style.css", "favicon.svg"}
        for name, files in (
            ("with-photo", common | {"photo.svg", "og-image.jpg"}),
            ("with-colors", common),
        ):
            with self.subTest(name=name):
                config = EXAMPLES / f"{name}.yaml"
                output = self.path / name / "public"

                with redirect_stdout(io.StringIO()):
                    status = main(["build", str(config), "-o", str(output)])

                self.assertEqual(status, 0)
                self.assertEqual({p.name for p in output.iterdir()}, files)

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
        with redirect_stdout(stdout):
            main(["build", str(config), "-o", str(output)])

        title, *lines = stdout.getvalue().splitlines()
        self.assertEqual(title, f"Site written to {output}:")
        self.assertEqual(
            [line.split()[0] for line in lines],
            [
                "card-1-image-1.png",
                "favicon.svg",
                "index.html",
                "photo.jpg",
                "style.css",
            ],
        )
        self.assertRegex(lines[0], r"^  card-1-image-1\.png +999 B$")
        self.assertRegex(lines[2], r"^  index\.html +\d+\.\d kB$")
        self.assertRegex(lines[3], r"^  photo\.jpg +1\.2 MB$")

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
