# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.5.0] - 2026-12-29

### Added

- `piacere version` command for printing the versions of piacere and its key
  dependencies.
- Messages about starting slow tasks, such as creating the preview image, in
  `piacere build`.

### Changed

- Large JPEG, PNG, and WebP photos are cropped to a square and scaled down to
  512x512 and 1024x1024 pixel WebP images. The metadata of the photo, such as
  location, is not included in these versions.
- Pillow is a new required dependency.

## [0.4.0] - 2026-12-28

### Added

- PNG versions of generated, emoji, and SVG favicons: `favicon-32x32.png` and
  `apple-touch-icon.png`. Creating them requires the `screenshot` extra.
- Image dimensions, Twitter card type, and canonical URL in the metadata of pages
  that have `og.url` configured.

### Changed

- The generated favicon uses lighter shades of the accent color in light mode.

## [0.3.0] - 2026-12-27

### Added

- `screenshot(light)` and `screenshot(dark)` as supported values of `og.image`, to choose
  the color scheme of the screenshot.
- List of the written files with their sizes in the output of `piacere build`.
- `waves(seed)` as a supported value of `favicon`, to choose the generated waves.

### Changed

- Screenshots larger than 475 kB are saved as `og-image.jpg` instead of
  `og-image.png`, to make them smaller.
- The default favicon is an image of generated waves in the accent color instead
  of 🌊.
- The title and subtitle have a slight tint of the accent color, and the subtitle
  is softer than the title.
- The page title and the Open Graph title include the subtitle, e.g.
  `Max Mustermann, Barista`. The subtitle is no longer used as the Open Graph
  description if there is no description.

## [0.2.0] - 2026-12-27

### Added

- "Created with piacere" text in the page footer. Set `credit: false` to hide it.
- Open Graph metadata for link previews with the `og` field. A screenshot of the
  basic details is used as the image by default, which requires the new
  `screenshot` extra.

## [0.1.1] - 2026-12-27

### Added

- License and project links in the package metadata.

### Changed

- Installation instructions in the README use the package from PyPI.

## [0.1.0] - 2026-12-27

### Added

- `piacere build` command for generating a static website from a YAML file.
- `piacere dev` command for previewing the website locally.
- Mobile-first page with a title, subtitle, photo, and description. A
  placeholder image is shown if there is no photo.
- Cards with links or Markdown content.
- Favicon from an emoji or an image.
- Configurable foreground, background, and accent colors, with support for light
  and dark mode.
- Generated `valley` and `waves` backgrounds, and support for images and CSS
  values as the background.

[Unreleased]: https://github.com/kangasta/piacere/compare/v0.5.0...HEAD
[0.5.0]: https://github.com/kangasta/piacere/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/kangasta/piacere/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/kangasta/piacere/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/kangasta/piacere/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/kangasta/piacere/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/kangasta/piacere/releases/tag/v0.1.0
