# piacere

Generate a personal website from a YAML configuration. The output is plain HTML and CSS
in a centered, mobile-first card layout that follows the visitor's light or dark
mode setting.

## Usage

Requires Python 3.11 or later.

```sh
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/piacere build example/site.yaml
```

This writes the site to `public/`. Use `-o` to choose another directory.
Existing files that the generator does not write are left in place.

### Preview

```sh
.venv/bin/piacere dev example/site.yaml
```

This serves the site at <http://127.0.0.1:8000/>. Refresh the page to see
changes to the YAML file or images. Nothing is written to `public/`.

The server only accepts connections from this machine by default. Use `--bind`
to change the address and `--port` to change the port. For example,
`--bind 0.0.0.0` makes the preview available to other devices on your network,
such as a phone.

## Configuration

```yaml
title: Max Mustermann
subtitle: Software developer
photo: photo.jpg
favicon: ☕
description: I like small tools and good coffee.
links:
  - title: Photos
    description: Pictures from my travels
    target: https://example.com/photos
```

| Field | Required | Notes |
| --- | --- | --- |
| `title` | yes | Heading and page title, e.g. your name |
| `subtitle` | no | Short line below the title |
| `photo` | no | Path relative to the YAML file, or an `http(s)` URL. A placeholder image is shown if not set |
| `favicon` | no | Emoji, path relative to the YAML file, or an `http(s)` URL. Defaults to 🌊 |
| `description` | no | Plain text; line breaks are kept |
| `links` | no | List of links, shown in one card |
| `links[].title` | yes | |
| `links[].description` | no | |
| `links[].target` | yes | Any link target, e.g. a URL or `mailto:` address. Opens in a new tab, except `mailto:` and `tel:` |

## Development

Install the development dependencies, then run the tests and check the
formatting:

```sh
.venv/bin/pip install -e '.[dev]'
.venv/bin/python -m unittest
.venv/bin/pycodestyle piacere tests
```
