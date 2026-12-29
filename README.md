# Niko Allegretto for Home Assistant

Control a Niko Allegretto A44 or A88 multi-room audio system over its serial port.

This integration is not made or supported by Niko.

## Supported devices

| Device | Zones | Sources | Status |
|---|---|---|---|
| Allegretto A44 | 4 | 4 | Tested over COM 1, except the presets and the microphone |
| Allegretto A88 | 8 | 8 | Built from the documentation, not tested |

## What you need

- Home Assistant 2026.12 or newer.
- A serial port that Home Assistant can use, connected to one of these ports of the amplifier:
  - **COM 1 (RS-232):** an RS-232 port and a *straight* DB9 cable, male at the amplifier. A null modem cable does not work.
  - **COM 2 (RS-485, four wires):** an RS-485/RS-422 full duplex converter.

A serial port on the network works too. Enter its address as the port, such as `socket://192.0.2.10:4999`.

<!-- ha-marketplace:exclude-start -->
## Installation

You need to be an administrator and have a GitHub account connected to the Marketplace.

1. Open the Marketplace in Home Assistant and search for **Niko Allegretto**.
2. Install it and restart Home Assistant.

If the search does not find it, add this repository yourself. Select the button below, or choose **Add from link** in the Marketplace and enter the address of this repository.

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=roswennen&repository=ha-niko-allegretto&category=integration)
<!-- ha-marketplace:exclude-end -->

## Setup

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=niko_allegretto)

Go to **Settings > Devices & services > Add integration** and choose **Niko Allegretto**.

| Field | Description |
|---|---|
| Port | The serial port that is connected to the amplifier |

To use another port later, choose **Reconfigure** in the menu of the integration.

## Options

Choose **Configure** to name the sources. A source without a name shows the number of its input.

## What you get

Every zone is a separate device, so you can put it in its own area.

| Entity | For | Description |
|---|---|---|
| Media player | Zone | On, off, volume and source |
| Bass, Treble | Zone | -14 to 14 dB |
| Balance | Zone | -50 to 49, with 0 in the centre |
| Microphone call | Zone | Plays the microphone in the zone. The zone then returns to what it did before. Disabled by default |
| Microphone volume | Zone | 0 to 99. Disabled by default |
| Power | Amplifier | Turning this off turns off every zone |
| Gain | Zone | 0 to 30 dB. Disabled by default. The documentation of Niko calls this the gain of an input, but on a real A44 it belongs to the zone |
| Microphone gain | Amplifier | 0 to 30 dB. Disabled by default |

### Actions

| Action | Description |
|---|---|
| `niko_allegretto.recall_preset` | Recall a preset in a zone |
| `niko_allegretto.store_preset` | Store the current state of a zone in a preset. This overwrites the preset |

Both need a media player of a zone as the target and a `preset` from 1 to 16.

## Example

Play the TV in the bedroom when it is turned on:

```yaml
triggers:
  - trigger: state
    entity_id: media_player.bedroom_tv
    to: "on"
actions:
  - action: media_player.select_source
    target:
      entity_id: media_player.allegretto_a44_zone_3
    data:
      source: TV
  - action: media_player.volume_set
    target:
      entity_id: media_player.allegretto_a44_zone_3
    data:
      volume_level: 0.6
```

## How it works

The amplifier does not report changes, so the integration reads it every 10 seconds. A change on the front panel or with a remote control can take that long to show. The integration reads back every change that it makes itself, and repeats a command that was lost.

Reading the amplifier does not keep it awake. It still goes to standby after about 10 minutes without an active zone.

## Known limitations

- Volume, tone and balance can only change while a zone is on. The amplifier ignores these commands for a zone that is off, so the integration shows an error.
- Choosing a source turns the zone on.
- The amplifier has one state for *off* and *muted*, so there is no separate mute.
- The amplifier has about 80 steps for the volume and the balance, so a value can end up one lower or higher.
- Waking up from standby takes about 1.5 seconds.
- The contents of a preset cannot be read.
- One amplifier for each serial port.

## Troubleshooting

| Message | What to check |
|---|---|
| Failed to open the serial port | Another program or integration uses the port, or the adapter is not connected |
| The port works, but the amplifier does not answer | The cable type (straight, not null modem), the COM port of the amplifier and its mains power |

For more detail, choose **Enable debug logging** in the menu of the integration. You can attach the diagnostics to an issue: they do not contain the serial port.

## Removal

1. Go to **Settings > Devices & services > Niko Allegretto** and choose **Delete** in the menu.
2. Remove **Niko Allegretto** in the Marketplace and restart Home Assistant.

<!-- ha-marketplace:exclude-start -->
## Development

The protocol is in [`allegretto`](custom_components/niko_allegretto/allegretto), which does not depend on Home Assistant.

```bash
uv sync --no-install-project
uv run --no-project pytest
```
<!-- ha-marketplace:exclude-end -->

## License

[Apache License 2.0](LICENSE)
