import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from piacere.background import generate_background
from piacere.cli import main
from piacere.config import ConfigError, Link, Site, parse_site
from piacere.generator import build_site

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
                links=(link,),
            )
        )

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

        self.assertNotIn("<img", html)
        self.assertIn('<svg class="photo placeholder"', html)
        self.assertNotIn("subtitle", html)
        self.assertNotIn("<nav", html)

    def test_escapes_content(self):
        link = Link(title="A & B", target='"><script>')
        html = self.build(Site(title="<b>A</b>", links=(link,)))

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
        html = self.build(Site(title="Alex", links=links))

        new_tab = ' target="_blank" rel="noopener"'
        self.assertIn(f'href="https://example.com"{new_tab}>', html)
        self.assertIn(f'href="/cv.pdf"{new_tab}>', html)
        self.assertIn('href="mailto:a@example.com">', html)
        self.assertIn('href="tel:+123">', html)

    def test_remote_photo_is_linked(self):
        url = "https://example.com/me.jpg"
        html = self.build(Site(title="Alex", photo=url))

        self.assertIn(f'src="{url}"', html)
        self.assertNotIn("placeholder", html)

    def test_favicon_defaults_to_ocean_emoji(self):
        html = self.build(parse_site({"title": "Alex"}))

        self.assertIn('<link rel="icon" href="favicon.svg">', html)
        svg = (self.path / "favicon.svg").read_text(encoding="utf-8")
        self.assertIn("🌊", svg)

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

    def test_theme_overrides_default_colors(self):
        self.build(Site(title="Alex"))
        default = (self.path / "style.css").read_text(encoding="utf-8")

        theme = {
            "foreground": {"primary": "#123", "secondary": "rgb(1 2 3 / 50%)"},
            "background": {"secondary": "light-dark(white, #000000)"},
            "accent": "tomato",
        }
        self.build(parse_site({"title": "Alex", "theme": theme}))
        css = (self.path / "style.css").read_text(encoding="utf-8")

        self.assertEqual(
            css.removeprefix(default),
            "\n:root {\n"
            "  --foreground-primary: #123;\n"
            "  --foreground-secondary: rgb(1 2 3 / 50%);\n"
            "  --background-secondary: light-dark(white, #000000);\n"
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
        self.assertEqual(
            generate_background("mobile", "Alex"),
            generate_background("mobile", "Alex"),
        )
        self.assertNotEqual(
            generate_background("mobile", "Alex"),
            generate_background("mobile", "Sam"),
        )

    def test_shapes_with_seed(self):
        default = self.build()
        seeded = self.build(background="shapes(1234)")

        self.assertEqual(self.build(background="shapes()"), default)
        self.assertEqual(self.build(background="shapes( 1234 )"), seeded)
        self.assertNotEqual(seeded[0], default[0])
        self.assertNotEqual(self.build(background="shapes(1)"), seeded)
        self.assertNotEqual(
            self.build(title="Sam", background="shapes(1234)"), seeded
        )

    def test_shapes_with_seed_only_for_desktop(self):
        html, css = self.build(
            background={"mobile": "tomato", "desktop": "shapes(1234)"}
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

    def test_none_uses_theme_background_color(self):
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


class ParseSiteTest(unittest.TestCase):
    def test_invalid_config(self):
        cases = [
            (None, "site: expected a mapping"),
            ({}, "title: required"),
            ({"title": 42}, "title: expected text"),
            ({"title": "A", "foto": "x"}, r"unknown field\(s\): foto"),
            ({"title": "A", "links": {}}, "links: expected a list"),
            (
                {"title": "A", "links": ["x"]},
                r"links\[0\]: expected a mapping",
            ),
            (
                {"title": "A", "links": [{"title": "x"}]},
                r"links\[0\]\.target: required",
            ),
        ]
        for theme, message in (
            ("blue", "theme: expected a mapping"),
            ({"text": "red"}, r"theme: unknown field\(s\): text"),
            ({"background": "red"}, "theme.background: expected a mapping"),
            ({"accent": None}, "theme.accent: .*empty.*Use quotes"),
            ({"accent": "light-dark(#fff,"}, "theme.accent: not a valid"),
            ({"accent": "#12"}, "theme.accent: not a valid color"),
            ({"accent": "red; }"}, "theme.accent: not a valid color"),
            ({"accent": "rgb((1)"}, "theme.accent: not a valid color"),
        ):
            cases.append(({"title": "A", "theme": theme}, message))
        for data, message in cases:
            with self.subTest(data=data):
                with self.assertRaisesRegex(ConfigError, message):
                    parse_site(data)


class BuildCommandTest(TempDirTestCase):
    def test_builds_examples(self):
        common = {"index.html", "style.css", "favicon.svg"}
        for name, files in (
            ("with-photo", common | {"photo.svg"}),
            ("with-theme", common),
        ):
            with self.subTest(name=name):
                config = EXAMPLES / f"{name}.yaml"
                output = self.path / name / "public"

                with redirect_stdout(io.StringIO()):
                    status = main(["build", str(config), "-o", str(output)])

                self.assertEqual(status, 0)
                self.assertEqual({p.name for p in output.iterdir()}, files)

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
