"""Command line interface."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from piacere.config import ConfigError, load_site
from piacere.dev import serve
from piacere.generator import build_site


def main(argv: Sequence[str] | None = None) -> int:
    args = _create_parser().parse_args(argv)
    try:
        args.run(args)
    except (ConfigError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


def _create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="piacere",
        description="Generate a personal website from a YAML configuration.",
    )
    commands = parser.add_subparsers(required=True, metavar="command")

    build = commands.add_parser("build", help="write the site to a directory")
    build.add_argument(
        "config", type=Path, help="path to the YAML configuration"
    )
    build.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("public"),
        help="output directory (default: %(default)s)",
    )
    build.set_defaults(run=_build)

    dev = commands.add_parser("dev", help="preview the site locally")
    dev.add_argument(
        "config", type=Path, help="path to the YAML configuration"
    )
    dev.add_argument(
        "-b",
        "--bind",
        default="127.0.0.1",
        metavar="ADDRESS",
        help="address to listen on (default: %(default)s, this machine only)",
    )
    dev.add_argument(
        "-p",
        "--port",
        type=int,
        default=8000,
        help="port to listen on (default: %(default)s)",
    )
    dev.set_defaults(run=_dev)

    return parser


def _build(args: argparse.Namespace) -> None:
    paths = build_site(
        load_site(args.config),
        args.config.parent,
        args.output,
        render_images=True,
    )
    print(f"Site written to {args.output}:")
    sizes = [_format_size(path.stat().st_size) for path in paths]
    name_width = max(len(path.name) for path in paths)
    size_width = max(len(size) for size in sizes)
    for path, size in zip(paths, sizes):
        print(f"  {path.name:<{name_width}}  {size:>{size_width}}")


def _format_size(size: int) -> str:
    if size < 1000:
        return f"{size} B"
    if size < 999_950:
        return f"{size / 1000:.1f} kB"
    return f"{size / 1_000_000:.1f} MB"


def _dev(args: argparse.Namespace) -> None:
    serve(args.config, args.bind, args.port)
