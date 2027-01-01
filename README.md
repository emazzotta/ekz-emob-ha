# EKZ E-Mobilität for Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz/)
[![GitHub Release](https://img.shields.io/github/v/release/emazzotta/ekz-emob-ha)](https://github.com/emazzotta/ekz-emob-ha/releases)
[![CI](https://github.com/emazzotta/ekz-emob-ha/actions/workflows/ci.yml/badge.svg)](https://github.com/emazzotta/ekz-emob-ha/actions/workflows/ci.yml)
[![License](https://img.shields.io/github/license/emazzotta/ekz-emob-ha)](LICENSE)
[![GitHub Issues](https://img.shields.io/github/issues/emazzotta/ekz-emob-ha)](https://github.com/emazzotta/ekz-emob-ha/issues)
[![GitHub Stars](https://img.shields.io/github/stars/emazzotta/ekz-emob-ha)](https://github.com/emazzotta/ekz-emob-ha/stargazers)
[![GitHub Last Commit](https://img.shields.io/github/last-commit/emazzotta/ekz-emob-ha)](https://github.com/emazzotta/ekz-emob-ha/commits/main)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)

Unofficial Home Assistant integration for **EKZ E-Mobilität** private charging stations (the service behind the EKZ Lade-App and `https://emob.ekz.ch`).

> [!WARNING]
> **Unofficial Integration Disclaimer:** This project is an independent community integration and is not affiliated with, endorsed by, or supported by Elektrizitätswerke des Kantons Zürich (EKZ). It relies on the undocumented API behind `emob.ekz.ch` and the EKZ Lade-App, so authentication or endpoints may change or break at any time without notice. Provided "as is" under the MIT License; use at your own risk.

> [!NOTE]
> This integration is for **EKZ E-Mobilität** charging stations (`emob.ekz.ch`), such as multi-party underground garage wallboxes billed via EKZ RFID chips. For residential EKZ smart meters (`my.ekz.ch`), use a `myEKZ` meter integration instead.

## Preview

<p align="center">
  <img src="https://raw.githubusercontent.com/emazzotta/ekz-emob-ha/main/docs/dashboard-preview.png" alt="EKZ E-Mobilität Home Assistant dashboard preview" width="540" />
</p>

## Features

- **Live wallbox status (every 60 s):** online connectivity, connector state (`occupied` / `available`), charging process status, OCPP connector status, active tariff (`low` / `high`), and current HT/NT prices in `CHF/kWh`.
- **Live charging-session telemetry (every 60 s while a session runs):** current power (`W`), session energy (`kWh`), estimated session cost (`CHF`), session user (RFID chip label), session start timestamp and session status, with the RFID chip and user resolved as attributes — works for any vehicle on the wallbox, including e-bikes and e-scooters charging through the Type 2 outlet.
- **Private charging history (every 30 min + automatic refresh when a session finishes):** cumulative energy (`kWh`, Energy Dashboard compatible), cumulative cost (`CHF`), session count, and latest session details (energy, cost, end timestamp, user, HT/NT split).
- **Per-RFID-chip tracking:** automatically maps registered RFID access media labels to sessions so shared wallboxes expose individual total energy (`kWh`) and cost (`CHF`) sensors per user/chip.
- **Reauthentication & redacted diagnostics:** rejected tokens trigger Home Assistant's native reauthentication flow; diagnostic exports automatically redact the API token.

## Installation

Requires Home Assistant **2025.1.0** or newer.

[![Open your Home Assistant instance and open a repository inside the Home Assistant Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=emazzotta&repository=ekz-emob-ha&category=integration)

### Home Assistant Marketplace (2026.11+) or HACS

1. Click the button above, or open **Settings -> Marketplace -> Add from link** (in older HACS: **HACS -> Custom repositories**).
2. Enter `https://github.com/emazzotta/ekz-emob-ha` (category: **Integration**) and click **Add**.
3. Install **EKZ E-Mobilität** and restart Home Assistant.
4. Go to **Settings -> Devices & services -> Add integration -> EKZ E-Mobilität**.

### Manual

Copy `custom_components/ekz_emob` into your Home Assistant `/config/custom_components/` directory and restart Home Assistant.

## Configuration

1. Log in to [https://emob.ekz.ch](https://emob.ekz.ch) in your browser with Developer Tools open (**Network** tab, filtered to `be.emob.ekz.ch`).
2. Click any authenticated request (for example `user-charging-stations` or `private-history`) and read the `Authorization` request header: `Token <40-hex-token>`.
3. Paste the token into the Home Assistant setup form (a leading `Token ` prefix is stripped automatically).
4. Close the browser tab without clicking **Log out** (logging out invalidates the token on the server).

## Entities

### Station & Tariff (60 s poll)

| Entity | Type | Unit / Values |
|---|---|---|
| Online | Binary Sensor | Connected / Disconnected |
| Connector Status | Sensor | `occupied`, `available`, etc. |
| Charging Process Status | Sensor | `finished`, active states |
| Connector OCPP Status | Sensor | `Finishing`, `Charging`, etc. |
| Current Tariff | Sensor | `low`, `high` |
| Current Tariff Price | Sensor | `CHF/kWh` |
| High Tariff Price | Sensor | `CHF/kWh` |
| Low Tariff Price | Sensor | `CHF/kWh` |

### Live Charging Session (60 s poll, only while a session is active)

| Entity | Type | Unit / Values |
|---|---|---|
| Charging | Binary Sensor | On while a charging session runs |
| Live Power | Sensor | `W` |
| Session Energy | Sensor | `kWh` |
| Session Start | timestamp | `Europe/Zurich` |
| Session Status | Sensor | `ONGOING`, etc. |
| Session Cost | Sensor | `CHF`, estimate: each poll's new kWh priced at the tariff active then; kept across restarts. Exact figure in Last Session Cost once EKZ prices the session |
| Session User | Sensor | RFID chip label of the running session (e.g. `Emanuele`) |

All live-session sensors carry attributes: `session_id`, `transaction_id`, `id_tag`, `user` (resolved RFID label), `tariff_status`, `tariff_price`. They report `unknown` when no session is active.

### Private Charging History (30 min + on session finish)

| Entity | Unit | Notes |
|---|---|---|
| Total Energy | `kWh` | `total_increasing`, Energy Dashboard ready |
| Total Cost | `CHF` | `total_increasing` |
| Charging Sessions | count | Total private sessions |
| Last Session Energy | `kWh` | Attributes: timestamps, HT/NT kWh, `id_tag`, user |
| Last Session Cost | `CHF` | Final session cost |
| Last Session User | text | Resolved from registered RFID label |
| Last Session End | timestamp | `Europe/Zurich` |
| `<Label> Total Energy` | `kWh` | One sensor per registered RFID chip |
| `<Label> Total Cost` | `CHF` | Attributes: `serial_id`, `id_tag`, `session_count` |

## Actions

`ekz_emob.get_sessions` returns every finished charging session, the newest first. The optional `start_time` leaves out the sessions that started before it. Nothing is stored in the recorder, and a session that EKZ has not priced yet has no cost.

```yaml
action: ekz_emob.get_sessions
data:
  start_time: "2026-12-01 00:00:00"
response_variable: history
```

```yaml
sessions:
  - session_id: 101
    charging_station: BOX_001
    user: Alice
    start: "2026-12-07T21:10:09+01:00"
    stop: "2026-12-08T18:45:01+01:00"
    energy_kwh: 12.81
    high_tariff_kwh: 0.0
    low_tariff_kwh: 12.81
    cost_chf: 3.6342
```

## Energy Dashboard

1. Open **Energy -> Energy configuration -> Individual devices**.
2. Add **Total Energy** (or individual **`<Label> Total Energy`** sensors to track shared users separately).

## Development

```bash
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
uv run --locked pytest
```

## Releasing

Home Assistant Marketplace / HACS tracks GitHub Releases for updates:

1. Bump `"version"` in `custom_components/ekz_emob/manifest.json` and `version` in `pyproject.toml`.
2. Commit and push to `main`.
3. Tag and push `v<version>`:

```bash
git tag -a v0.3.0 -m "Release v0.3.0"
git push origin v0.3.0
```

The `Release` workflow verifies version parity across the tag, `manifest.json`, and `pyproject.toml`, runs `ruff`, `mypy`, `pytest`, `hassfest`, and `hacs`, and creates the GitHub Release with generated notes (tags containing `-` are published as pre-releases).

## License

[MIT](LICENSE)
