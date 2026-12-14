<p align="center">
  <img src="https://raw.githubusercontent.com/eman/homeassistant-quilt-hp/main/images/banner.svg" alt="Quilt Home Assistant Integration" width="100%">
</p>

[![Validate](https://github.com/eman/homeassistant-quilt-hp/actions/workflows/validate.yml/badge.svg)](https://github.com/eman/homeassistant-quilt-hp/actions/workflows/validate.yml)
[![GitHub Release](https://img.shields.io/github/v/release/eman/homeassistant-quilt-hp)](https://github.com/eman/homeassistant-quilt-hp/releases)
[![Home Assistant Marketplace](https://img.shields.io/badge/Home%20Assistant-Marketplace-41BDF5.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=eman&repository=homeassistant-quilt-hp&category=integration)

Control and monitor [Quilt](https://www.quilt.com/) mini-split heat pumps from Home
Assistant. Each room gets its own thermostat, and you also get radar presence, energy,
LED, fan and louver control, with changes arriving in real time from the Quilt cloud.

## Features

- **Room-by-room climate control:** mode, setpoints and an Away preset for each Quilt room
- **Presence and occupancy:** realtime radar presence plus Quilt's own auto-away decision
- **Energy and performance:** per-room energy for the Energy dashboard, power and efficiency diagnostics
- **Indoor unit control:** fan speed, louvers, and the RGBW LED with effects
- **Quilt Dial:** temperature, humidity, light level and presence from each Dial
- **Schedules:** pause or resume all Quilt schedules for a home
- **Real-time updates:** a streaming connection with automatic reconnect and a polling fallback

See [Entities](docs/entities.md) for everything the integration creates.

## Requirements

- A [Quilt](https://www.quilt.com/) account with at least one configured system
- Home Assistant 2026.12.0 or newer

## Installation

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=eman&repository=homeassistant-quilt-hp&category=integration)

Or, in Home Assistant, go to **Settings** → **Marketplace**, search for **Quilt**, and
select **Install**. No restart is needed.

To install manually instead, copy `custom_components/quilt_hp/` into your
`config/custom_components/` directory and restart Home Assistant.

## Setup

[![Open your Home Assistant instance and start setting up the Quilt integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=quilt_hp)

Setup opens automatically after a Marketplace install. You can also start it from
**Settings** → **Devices & services** → **Add integration** → **Quilt**.

1. Enter the email address of your Quilt account.
2. Enter the 6-digit code Quilt emails you.
3. If your account has more than one home, pick one. Run setup again to add the others.

See [Configuration](docs/configuration.md) for options, re-authentication and removal.

## Documentation

- [Configuration](docs/configuration.md): options, reconfiguring, re-authentication, removal
- [Entities](docs/entities.md): every entity per device, with notes on what each reading means
- [Automations](docs/automations.md): use cases and example automations
- [Troubleshooting](docs/troubleshooting.md): common problems and debug logging

The integration is built on [`quilt-hp-python`](https://github.com/eman/quilt-hp-python).
Its [documentation](https://eman.github.io/quilt-hp-python/) covers the Quilt protocol
and streaming behavior.

## Support

Report bugs and request features in
[GitHub issues](https://github.com/eman/homeassistant-quilt-hp/issues). Please read
[Troubleshooting](docs/troubleshooting.md#reporting-an-issue) first for what to include.

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the development
setup, checks and release process.

## License

MIT License. See [LICENSE](LICENSE).

This project is not affiliated with or endorsed by Quilt.
