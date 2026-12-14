# Contributing

## Development setup

```bash
git clone https://github.com/eman/homeassistant-quilt-hp
cd homeassistant-quilt-hp
pip install -r requirements-dev.txt
```

## Tests and checks

```bash
pytest                                   # tests
ruff check . && ruff format --check .    # lint and format
mypy custom_components/quilt_hp          # type check
basedpyright custom_components/quilt_hp  # type check
```

## Local Home Assistant instance

`docker-compose.yml` runs a real Home Assistant instance with the integration loaded:

```bash
docker compose up -d       # start
docker compose restart     # pick up integration changes
docker compose down        # stop
```

Home Assistant is available at **http://localhost:8124**.

## Documentation

`README.md` covers what the integration does, installation, setup and where to get help.
Reference material lives in `docs/`: configuration, entities, automations and
troubleshooting. When you add or change an entity, update `docs/entities.md`.

## Versioning

This project follows [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html):

- **PATCH** (`0.2.x`): backwards-compatible bug fixes
- **MINOR** (`0.x.0`): backwards-compatible new features
- **MAJOR** (`x.0.0`): incompatible API or breaking changes

## Changelog

All notable changes are documented in [`CHANGELOG.md`](CHANGELOG.md) following the
[Keep a Changelog 1.0.0](https://keepachangelog.com/en/1.0.0/) format.

- Add new entries under `## [Unreleased]` as you work
- Use the standard change categories: `Added`, `Changed`, `Deprecated`, `Removed`, `Fixed`, `Security`

## Release Process

1. Update the `version` field in `custom_components/quilt_hp/manifest.json`
2. Update `CHANGELOG.md`:
   - Rename `## [Unreleased]` to `## [x.y.z] - YYYY-MM-DD`
   - Add a new empty `## [Unreleased]` section at the top
   - Update the comparison links at the bottom of the file
3. Commit: `git commit -m "chore: release vX.Y.Z"`
4. Tag and push: `git tag vX.Y.Z && git push origin vX.Y.Z`

The `release.yml` GitHub Action will automatically create the GitHub release from the tag and
the corresponding `CHANGELOG.md` entry.
