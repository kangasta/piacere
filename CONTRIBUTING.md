# Contributing

## AI-generated code

The code in this project is mostly generated with AI, using
[Claude Code](https://claude.com/claude-code). Keep this in mind when reading,
using, or changing the code.

## Development installation

Requires Python 3.11 or later. Clone the repository and install the project in
editable mode, with the development dependencies, into a virtual environment:

```sh
git clone https://github.com/kangasta/piacere.git
cd piacere
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
```

Changes to the code take effect without installing the project again. However,
`piacere version` shows the version from the last installation, so run the last
command again after the version changes. Activate the virtual environment again in
each new terminal.

To try out your changes, preview one of the example sites:

```sh
piacere dev example/with-photo.yaml
```

## Tests and static analysis

Run the tests:

```sh
python -m unittest
```

Check the formatting and run static analysis:

```sh
pycodestyle piacere tests
pylint piacere tests
```

The tests take a screenshot with Chrome or Edge. If you have neither, run
`playwright install chromium` first.

The tests and checks are run for pull requests with all supported Python versions.

Most formatting errors can be fixed automatically with autopep8:

```sh
autopep8 --in-place --recursive piacere tests
```
