import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from piacere.cli import main
from piacere.config import ConfigError, Link, Site, parse_site
from piacere.generator import build_site

EXAMPLE = Path(__file__).parent.parent / "example" / "site.yaml"


class TempDirTestCase(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.path = Path(temp_dir.name)


class BuildSiteTest(TempDirTestCase):
    def build(self, site):
        build_site(site, self.path, self.path)
        return (self.path / "index.html").read_text(encoding="utf-8")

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

    def test_missing_photo_writes_nothing(self):
        output = self.path / "public"
        with self.assertRaisesRegex(ConfigError, "photo: file not found"):
            build_site(Site(title="Alex", photo="nope.jpg"), self.path, output)
        self.assertFalse(output.exists())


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
        for data, message in cases:
            with self.subTest(data=data):
                with self.assertRaisesRegex(ConfigError, message):
                    parse_site(data)


class BuildCommandTest(TempDirTestCase):
    def test_builds_example(self):
        output = self.path / "nested" / "public"

        with redirect_stdout(io.StringIO()):
            status = main(["build", str(EXAMPLE), "-o", str(output)])
        self.assertEqual(status, 0)

        self.assertEqual(
            {path.name for path in output.iterdir()},
            {"index.html", "style.css", "photo.svg", "favicon.svg"},
        )
        html = (output / "index.html").read_text(encoding="utf-8")
        self.assertIn("<h1>Alex Example</h1>", html)
        self.assertIn('<p class="subtitle">Software developer</p>', html)
        self.assertIn('src="photo.svg"', html)
        self.assertIn('href="https://github.com/"', html)
        self.assertIn("Pictures from my travels", html)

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
