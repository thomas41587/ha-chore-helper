<img src="custom_components/chore_helper/brand/icon.png" alt="Chore Helper icon" width="96" align="right">

# Chore Helper for Home Assistant

[![Release](https://img.shields.io/github/v/release/thomas41587/ha-chore-helper)](https://github.com/thomas41587/ha-chore-helper/releases)
[![Test](https://github.com/thomas41587/ha-chore-helper/actions/workflows/test.yml/badge.svg)](https://github.com/thomas41587/ha-chore-helper/actions/workflows/test.yml)
[![Validate](https://github.com/thomas41587/ha-chore-helper/actions/workflows/validate.yml/badge.svg)](https://github.com/thomas41587/ha-chore-helper/actions/workflows/validate.yml)
[![License](https://img.shields.io/github/license/thomas41587/ha-chore-helper)](LICENSE)

Set up and manage your recurring household chores with Home Assistant helpers. Each chore is a sensor with the number of days until it is due. Chores can follow a fixed schedule or count from the last time you did them.

> This is a fork of [Chore Helper](https://github.com/VolantisDev/ha-chore-helper) by [Ben McClure](https://github.com/bmcclure). It fixes the open bugs of version 0.5.2 and adds the features that were requested there. See the [changelog](CHANGELOG.md) for all changes, and read [Upgrading from 0.5.2](CHANGELOG.md#upgrading-from-052) before you switch.

## Features

- **Flexible schedules:** every or after a number of days, weeks, months or years, on a chosen weekday, day of the month or date, all year or in a season. [Scheduling](docs/scheduling.md)
- **Due time:** a chore can be due at a time of day. [Due time](docs/scheduling.md#due-time)
- **Dashboard card** with a button to complete each chore. [Dashboards](docs/dashboard.md)
- **Notifications:** events and a blueprint, so that one automation handles all chores. [Events and notifications](docs/events.md)
- **Owners**, and a record of who completed a chore. [Owners](docs/owners.md)
- **Notes** for instructions, and an **upcoming** attribute per chore. [Dashboards](docs/dashboard.md#notes)
- **Calendar** with all chores, and optionally the next due date in your own calendar. [Calendars](docs/calendar.md)
- **Actions** to complete, move, add, skip and create chores. [Actions](docs/actions.md)
- **YAML** import and export. [Chores in YAML](docs/yaml.md)

## Installation

You need Home Assistant 2026.12 or newer.

### Marketplace (recommended)

The Marketplace is built into Home Assistant and replaced HACS in version 2026.11. This repository is not in its public catalog, so add it with the link. An administrator has to do this, with a GitHub account connected to the Marketplace.

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=thomas41587&repository=ha-chore-helper&category=integration)

Without the button: open the Marketplace, select **Add from link**, and enter `https://github.com/thomas41587/ha-chore-helper`.

If you installed the original Chore Helper from the Marketplace, remove that repository there first, because two repositories cannot install the same integration. Do not delete your chores under **Helpers**: they stay and are used by this version.

### Manual

1. Using the tool of choice open the directory (folder) for your HA configuration (where you find `configuration.yaml`).
2. If you do not have a `custom_components` directory (folder) there, you need to create it.
3. In the `custom_components` directory (folder) create a new folder called `chore_helper`.
4. Download _all_ the files from the `custom_components/chore_helper/` directory (folder) in this repository.
5. Place the files you downloaded in the new directory (folder) you created.
6. Restart Home Assistant.

## Add a chore

1. Go to **Settings** > **Devices & services** > **Helpers**.
2. Select **Create helper** and search for "Chore".
3. Enter the details of the chore.

[![Open your Home Assistant instance and start setting up a new chore.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=chore_helper)

To complete a chore, use the [dashboard card](docs/dashboard.md#dashboard-card) or the action `chore_helper.complete`.

## State and attributes

The state of a chore is the number of days until its next due date: `0` on the due day, negative when it is overdue, and `unknown` without a due date.

| Attribute | Description |
| :--- | :--- |
| `next_due_date` | The next due date. |
| `due_time`, `next_due` | The due time, and the date and time the chore is due. Empty without a due time. |
| `overdue`, `overdue_days` | Whether the chore is overdue, and for how many days. |
| `upcoming` | Whether the chore is due within the number of days set for it. |
| `last_completed`, `last_completed_by` | When the chore was last completed, and by whom. |
| `owners`, `notes` | What you entered in the options of the chore. |
| `add_dates`, `remove_dates`, `offset_dates` | Dates that were changed with an action. |
| `last_updated` | When the due date was last calculated. |

## Known limits

- The interface of the integration is in English. Only the dashboard card is also in German.
- Completing a chore counts for the whole day, also if it has a due time.
- The **Due date offset** of monthly chores has no effect with a period of 1 month.
- The option **First week** of weekly chores has no effect.

## Help and contributions

Report bugs and ideas for this fork [here](https://github.com/thomas41587/ha-chore-helper/issues), not in the original project. Pull requests are welcome: see the [contribution guidelines](CONTRIBUTING.md).

If you like Chore Helper, consider supporting its original author: [Buy Ben McClure a coffee](https://www.buymeacoffee.com/benmcclure).

## License

[MIT](LICENSE), like the original project.
