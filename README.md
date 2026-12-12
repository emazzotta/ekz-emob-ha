# EKZ E-Mobilität for Home Assistant

[![CI](https://github.com/emazzotta/ekz-emob-ha/actions/workflows/ci.yml/badge.svg)](https://github.com/emazzotta/ekz-emob-ha/actions/workflows/ci.yml)

Unofficial Home Assistant custom integration for **EKZ E-Mobilität** private charging stations (the service behind the EKZ Lade-App and `https://emob.ekz.ch`).

> **Disclaimer:** This project is an independent, unofficial community integration and is not affiliated with, endorsed by, or supported by Elektrizitätswerke des Kantons Zürich (EKZ). It relies on the undocumented web API used by `emob.ekz.ch` and the EKZ Lade-App, so authentication or endpoints may change or break at any time without notice. Use at your own risk.

## What It Provides (v0.1)

Two coordinators keep traffic light:

- **Station coordinator (every 60 s):** polls your assigned wallboxes for online state, connector status, charging process status, OCPP connector status, active tariff (`low` / `high`), and current HT/NT prices (`CHF/kWh`).
- **History coordinator (every 30 min, plus automatically when a charging session finishes):** polls your private charging history and RFID access media to expose total energy (`kWh`, Energy Dashboard compatible), total cost (`CHF`), session count, latest session details (energy, cost, end time, user), and per-RFID-chip energy and cost totals.

This integration is for **EKZ E-Mobilität** charging stations (`emob.ekz.ch`). For residential EKZ electricity meters (`my.ekz.ch`), use a `myEKZ` meter integration instead.

## Installation

### Home Assistant Marketplace / HACS

1. Open **HACS** (or the Home Assistant Marketplace) and add `https://github.com/emazzotta/ekz-emob-ha` as a custom repository of type **Integration**.
2. Install **EKZ E-Mobilität** and restart Home Assistant.
3. Go to **Settings -> Devices & services -> Add integration -> EKZ E-Mobilität**.

### Manual

Copy `custom_components/ekz_emob` into your Home Assistant `/config/custom_components/` directory and restart Home Assistant.

## Obtaining Your API Token

1. Log in to [https://emob.ekz.ch](https://emob.ekz.ch) in your browser with Developer Tools open (**Network** tab, filtered to `be.emob.ekz.ch`).
2. Click any authenticated request (such as `user-charging-stations` or `private-history`) and read the `Authorization` request header: `Token <40-hex-token>`.
3. Paste only the 40-character token (without the `Token ` prefix) into the Home Assistant setup dialog.
4. Close the browser tab without clicking **Log out** (logging out invalidates the token on the server).

## Development

```bash
uv sync --locked
uv run --locked ruff check .
uv run --locked mypy
uv run --locked pytest
```

## Releasing

Home Assistant Marketplace / HACS checks GitHub Releases for updates. To publish a new release:

1. Bump `"version"` in `custom_components/ekz_emob/manifest.json` and `version` in `pyproject.toml` (matching semver, e.g. `0.2.0`).
2. Commit and push to `main`.
3. Tag and push `v<version>`:

```bash
git tag v0.2.0
git push origin v0.2.0
```

The `Release` workflow verifies version parity, runs `ruff`, `mypy`, `pytest`, `hassfest`, and `hacs`, and creates the GitHub Release automatically.

## License

[MIT](LICENSE)
