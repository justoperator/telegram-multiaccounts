# Installation and launch

The project currently runs from source; a ready-to-use installer is not
provided. You need Windows, Python 3.10 or later, and
[uv](https://docs.astral.sh/uv/).

## Set up and run

In PowerShell, navigate to the project directory and run:

```powershell
uv sync --group dev
uv run pybabel compile -d locales -D messages
uv run flet run
```

Run the project checks with:

```powershell
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

## Preview the documentation

Install the documentation dependency group and start the local preview:

```powershell
uv sync --group docs
uv run mkdocs serve
```

Build and validate the site with:

```powershell
uv run mkdocs build --strict
```

The site is published to GitHub Pages through GitHub Actions. In the repository
settings, select **GitHub Actions** as the GitHub Pages build and deployment
source.
