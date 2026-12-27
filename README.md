# piacere

Generate a personal website from a YAML configuration. The output is plain HTML and CSS
in a centered, mobile-first card layout that follows the visitor's light or dark
mode setting.

## Usage

Requires Python 3.11 or later.

```sh
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/piacere build example/with-photo.yaml
```

This writes the site to `public/`. Use `-o` to choose another directory.
Existing files that the generator does not write are left in place.

### Preview

```sh
.venv/bin/piacere dev example/with-photo.yaml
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
subtitle: Barista
photo: photo.jpg
favicon: ☕
description: I like latte art and good coffee.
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
| `theme` | no | Theme colors, see [Theme](#theme) |
| `links` | no | List of links, shown in one card |
| `links[].title` | yes | |
| `links[].description` | no | |
| `links[].target` | yes | Any link target, e.g. a URL or `mailto:` address. Opens in a new tab, except `mailto:` and `tel:` |

### Theme

See [with-theme.yaml](example/with-theme.yaml) for a complete example.

```yaml
theme:
  foreground:
    primary: "#3b2f2a"
    secondary: "#75655c"
  background:
    primary: "#f4ece2"
    secondary: "#fffaf3"
  accent: "#a8452c"
```

| Field | Used for |
| --- | --- |
| `foreground.primary` | Title and subtitle |
| `foreground.secondary` | Descriptions and icons |
| `background.primary` | Page background |
| `background.secondary` | Card background |
| `accent` | Link titles, and hover and focus styles |

All fields are optional. Borders and the placeholder image use colors mixed from
the theme colors.

Colors can be hex values, names, or CSS color functions. Use quotes around
values that contain `#`, as it starts a comment in YAML otherwise.

The default colors follow the visitor's light or dark mode setting, but a
configured color is used in both modes. If you change foreground or background
colors, either set all four of them or define a color for both modes with
`light-dark`, e.g. `"light-dark(#fffaf3, #2a211c)"`.

## Development

Install the development dependencies, then run the tests and check the
formatting:

```sh
.venv/bin/pip install -e '.[dev]'
.venv/bin/python -m unittest
.venv/bin/pycodestyle piacere tests
```
