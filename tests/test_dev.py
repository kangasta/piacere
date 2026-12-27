import io
import tempfile
import threading
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from piacere import cli
from piacere.dev import create_server


def get(url):
    with urlopen(url, timeout=5) as response:
        return response.read().decode()


class PreviewServerTest(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.config = Path(temp_dir.name) / "site.yaml"
        self.config.write_text("title: Before")

        # Hide the request log.
        stderr = redirect_stderr(io.StringIO())
        stderr.__enter__()
        self.addCleanup(stderr.__exit__, None, None, None)

        output = Path(temp_dir.name) / "public"
        server = create_server(self.config, output, "127.0.0.1", 0)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_address[1]}"

    def test_refresh_shows_changes(self):
        self.assertIn("<h1>Before</h1>", get(self.url))
        self.assertIn("--background", get(f"{self.url}/style.css"))

        self.config.write_text("title: After")
        self.assertIn("<h1>After</h1>", get(f"{self.url}/?refresh"))

    def test_does_not_take_screenshots(self):
        self.config.write_text("title: A\nog:\n  url: https://a.example")
        with patch("piacere.generator.take_screenshot") as screenshot:
            self.assertIn("https://a.example/og-image.png", get(self.url))
        screenshot.assert_not_called()

    def test_shows_config_errors_and_recovers(self):
        self.config.write_text("titl: Oops")
        with self.assertRaises(HTTPError) as context:
            get(self.url)
        with context.exception as error:
            self.assertEqual(error.code, 500)
            self.assertIn("unknown field(s): titl", error.read().decode())

        self.config.write_text("title: Fixed")
        self.assertIn("<h1>Fixed</h1>", get(self.url))


class DevCommandTest(unittest.TestCase):
    def test_bind_address(self):
        cases = [
            ([], ("127.0.0.1", 8000)),
            (["-b", "0.0.0.0", "-p", "9000"], ("0.0.0.0", 9000)),
        ]
        for options, address in cases:
            with self.subTest(options=options):
                with patch.object(cli, "serve") as serve:
                    status = cli.main(["dev", "site.yaml", *options])
                self.assertEqual(status, 0)
                serve.assert_called_once_with(Path("site.yaml"), *address)


if __name__ == "__main__":
    unittest.main()
