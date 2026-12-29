# piacere

Generate a personal website from a YAML configuration. The output is plain HTML and CSS
in a centered, mobile-first card layout that follows the visitor's light or dark
mode setting.

## Installation

Requires Python 3.11 or later. Install the latest version from
[PyPI](https://pypi.org/project/piacere/) with pip:

```sh
pip install piacere
```

To also create a preview image of the page and PNG versions of the favicon,
install the `screenshot` extra, which uses a browser through Playwright:

```sh
pip install 'piacere[screenshot]'
```

Chrome or Edge is used if you have it installed. Otherwise, run
`playwright install chromium` to install a browser.

## Usage

Create a file named `site.yaml`. Only the title is required, see
[Configuration](#configuration) for the other fields:

```yaml
title: Max Mustermann
```

Then, build the site:

```sh
piacere build site.yaml
```

This writes the site to `public/` and lists the written files with their sizes.
Use `-o` to choose another directory.
Existing files that the generator does not write are left in place.

### Preview

```sh
piacere dev site.yaml
```

This serves the site at <http://127.0.0.1:8000/>. Refresh the page to see
changes to the YAML file or images. Nothing is written to `public/`.

The server only accepts connections from this machine by default. Use `--bind`
to change the address and `--port` to change the port. For example,
`--bind 0.0.0.0` makes the preview available to other devices on your network,
such as a phone.

### Version

```sh
piacere version
```

This prints the versions of piacere, its key dependencies, and Python. Include
them when reporting a problem.

## Configuration

```yaml
title: Max Mustermann
subtitle: Barista
photo: photo.jpg
favicon: ☕
description: I like latte art and good coffee.
cards:
  - type: markdown
    content: |
      # About me

      I have been making **coffee** since 2015.
  - type: links
    links:
      - title: Photos
        description: Pictures from my travels
        target: https://example.com/photos
```

| Field | Required | Notes |
| --- | --- | --- |
| `title` | yes | Heading, e.g. your name. Also used as the page title, together with the subtitle |
| `subtitle` | no | Short line below the title |
| `photo` | no | Path relative to the YAML file, or an `http(s)` URL. See [Photo](#photo). A placeholder image is shown if not set |
| `favicon` | no | Emoji, path relative to the YAML file, an `http(s)` URL, or generated waves, see [Favicon](#favicon). Defaults to `waves()` |
| `description` | no | Plain text; line breaks are kept |
| `background` | no | Page background, see [Background](#background). Generated from the page colors by default |
| `colors` | no | Page colors, see [Colors](#colors) |
| `cards` | no | List of cards to show below the basic details, see [Cards](#cards) |
| `credit` | no | Set to `false` to hide the "Created with piacere" text in the footer. Defaults to `true` |
| `og` | no | Open Graph metadata for link previews, see [Link previews](#link-previews) |

### Photo

The photo is shown as a square. If it has another shape, it is cropped from the
center.

JPEG, PNG, and WebP photos are also cropped and scaled down to 512x512 and
1024x1024 pixels when they are larger than that, and saved as WebP. The browser
downloads the version that fits the screen. The original is included in the output
only if it is not larger than 1024x1024 pixels. Metadata, such as the location, is
removed from the scaled versions but not from the original.

Other images, such as SVGs and animations, are copied as they are.

### Cards

Cards are shown in the order they are listed. The `type` field, which is
required, defines the other fields of the card.

A card with `type: links` shows a list of links:

| Field | Required | Notes |
| --- | --- | --- |
| `links` | yes | List of links |
| `links[].title` | yes | |
| `links[].description` | no | |
| `links[].target` | yes | Any link target, e.g. a URL or `mailto:` address. Opens in a new tab, except `mailto:` and `tel:` |

A card with `type: markdown` shows formatted text:

| Field | Required | Notes |
| --- | --- | --- |
| `content` | yes | Text in [CommonMark](https://commonmark.org/help/) format. Tables and `~~strikethrough~~` are also supported |

Use `|` after `content:`, as in the example above, to keep the line breaks.
Image paths are relative to the YAML file. Links open in a new tab like in links
cards. Headings are rendered one level lower, because the site title is the main
heading of the page. HTML tags are shown as text.

### Colors

```yaml
colors:
  foreground: "#3b2f2a"
  background: "#f4ece2"
  accent: "#a8452c"
```

| Field | Used for |
| --- | --- |
| `foreground` | Text |
| `background` | Page and cards |
| `accent` | Link titles, hover and focus styles, the default favicon, and a slight tint in the title and subtitle |

All fields are optional. Other colors are calculated from these: for example,
descriptions use a softer shade of the foreground and cards a lighter shade of
the background.

Colors can be hex values, names, or CSS color functions. Use quotes around
values that contain `#`, as it starts a comment in YAML otherwise.

The default colors follow the visitor's light or dark mode setting, but a
configured color is used in both modes. If you change the foreground or
background, either set both of them or define a color for both modes with
`light-dark`, e.g. `"light-dark(#fffaf3, #2a211c)"`.

### Favicon

By default, the favicon is an image of random waves drawn in the accent color. The
waves depend on the `title`, so they stay the same between builds. To get
different waves, add any number or text as a seed:

```yaml
favicon: waves(1234)
```

You can also use an emoji or your own image instead.

If the favicon is generated, an emoji, or an SVG image, `piacere build` also
creates PNG versions of it: `favicon-32x32.png` for browsers and services that do
not support SVG, and `apple-touch-icon.png` for the iOS home screen. This requires
the `screenshot` extra, see [Installation](#installation). Without it, the build
shows a warning and leaves them out.

The PNG versions use the light mode colors.

Emojis look different on different systems. The SVG favicon uses the emoji font of
the visitor's device, but the PNG versions use the one on the computer that builds
the site. The icons can therefore differ from each other, and from those built on
another system, e.g. in CI. The computer needs to have an emoji font.

### Background

By default, the page background is a random SVG image drawn in the page colors:
waves in the sea on narrow displays, and a valley between hills on wide ones. The
images depend on the `title`, so they stay the same between builds.

To use the same landscape on all displays, set the background to `waves()` or
`valley()`. To get a different image, add any number or text as a seed:

```yaml
background: valley(1234)
```

You can also replace the generated images with an image or any value of the CSS
[background](https://developer.mozilla.org/en-US/docs/Web/CSS/background)
property. To use only the background color, set it to `none`.

```yaml
background: beach.jpg
```

To use different backgrounds on narrow and wide displays, define `mobile` and
`desktop` separately. If one of them is not defined, it uses its default
background.

```yaml
background:
  mobile: "linear-gradient(#a8452c, #f4ece2)"
  desktop: beach.jpg
```

Images are paths relative to the YAML file, or `http(s)` URLs, and they are
scaled to cover the whole page. A value that ends with a file extension is
handled as an image. As with `colors`, use quotes around values that contain
`#`.

The cards are slightly transparent. They are more solid on top of images and CSS
values than on top of the generated images, to keep the text readable.

### Link previews

Many social media and messaging apps show a preview of the page when someone
shares a link to it. To define the preview with [Open Graph](https://ogp.me/)
metadata, set the public address of the page:

```yaml
og:
  url: https://example.com/
```

| Field | Required | Notes |
| --- | --- | --- |
| `url` | no | Public `http(s)` URL of the page. The metadata is only added if this is set |
| `image` | no | Path relative to the YAML file, an `http(s)` URL, or a [screenshot](#screenshot). Defaults to `screenshot(light)` |

The title is the page title, e.g. `Max Mustermann, Barista`, and the description
is the same as on the page. The URL is also set as the canonical URL of the page,
which search engines use if the page is available in many addresses.

To use your own image, prefer a PNG or JPEG of 1200x630 pixels. The dimensions of
the image are included in the metadata if it is a local file in a common image
format, such as PNG, JPEG, or WebP.

#### Screenshot

By default, the image is a screenshot of the page in light mode. To use dark mode
instead, set the image to `screenshot(dark)`:

```yaml
og:
  url: https://example.com/
  image: screenshot(dark)
```

The screenshot shows only the card with the photo and other basic details, like
an ID card, on top of the desktop background. The card is scaled to fit the
image, so a short description keeps the text larger.

The image is saved as `og-image.png` when running `piacere build`, but not in
`piacere dev`. If it would be larger than 475 kB, it is saved as `og-image.jpg`
instead, with a quality that fits the limit if possible.

Taking the screenshot requires the `screenshot` extra and a browser, see
[Installation](#installation).
