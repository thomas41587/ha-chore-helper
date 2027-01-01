# Changelog

The numbers link to the issues and pull requests of the [original project](https://github.com/VolantisDev/ha-chore-helper).

## 0.6.1

Nothing changes for your chores.

- The automatic checks now run all tests with the library versions that Home Assistant 2026.12.3 uses, and the Marketplace check runs without exceptions.
- The ZIP file of a release is built automatically.

## 0.6.0

The first release of this fork, based on Chore Helper 0.5.2.

### Upgrading from 0.5.2

Your chores, their options and their last completion are kept. Check these points:

- **Home Assistant 2026.12 or newer is required.** Older versions were not tested.
- **Some due dates change**, because the calculation was wrong for several periods ([#61](https://github.com/VolantisDev/ha-chore-helper/issues/61)) and "after" chores now count from the completion ([#76](https://github.com/VolantisDev/ha-chore-helper/issues/76)). Look through your chores once after the update.
- **"Manual" chores with added dates become due.** Dates added with `add_date` had no effect on them before. If old dates are still in the `add_dates` attribute, complete the chore or remove the dates. ([#41](https://github.com/VolantisDev/ha-chore-helper/issues/41))
- **Templates:** `add_dates`, `remove_dates` and `offset_dates` are now always `None` when there are no dates, not sometimes an empty text. ([#63](https://github.com/VolantisDev/ha-chore-helper/issues/63))
- **Automations on `chore_helper_loaded`:** the event is now also fired when a chore is completed, and only once a day for chores with the option "Manual update".
- **`configuration.yaml`:** remove the key `sensors:` under `chore_helper:` if you have it. It never created chores and is now an error. Use [`chores:`](docs/yaml.md).

### Added

- Events `chore_helper_due`, `chore_helper_overdue` and `chore_helper_completed`, and a blueprint, so that one automation can send the notifications for all chores. ([#82](https://github.com/VolantisDev/ha-chore-helper/issues/82))
- A dashboard card that lists chores with a button to complete each one. ([#35](https://github.com/VolantisDev/ha-chore-helper/issues/35))
- Optional due time. A chore becomes overdue at this time on its due day. ([#84](https://github.com/VolantisDev/ha-chore-helper/issues/84))
- Owners of a chore, and who completed it. ([#42](https://github.com/VolantisDev/ha-chore-helper/issues/42))
- Notes, shown as an attribute, on the card and in the calendar. ([#34](https://github.com/VolantisDev/ha-chore-helper/issues/34))
- An option for how many days before the due date a chore counts as upcoming, and the attribute `upcoming`. ([#69](https://github.com/VolantisDev/ha-chore-helper/issues/69))
- The next due date can be written to an existing calendar, such as a family calendar. ([#57](https://github.com/VolantisDev/ha-chore-helper/issues/57))
- Action `chore_helper.create`, which also works for users who are not administrators. ([#37](https://github.com/VolantisDev/ha-chore-helper/issues/37))
- Chores in YAML, and the action `chore_helper.export`. ([#77](https://github.com/VolantisDev/ha-chore-helper/issues/77))
- Action `chore_helper.clear_dates`, which undoes added, removed and moved dates. ([#83](https://github.com/VolantisDev/ha-chore-helper/issues/83))
- `remove_date` and `offset_date` also work on dates that were added with `add_date`.
- An icon for the integration.

### Fixed

- "Every" chores were shown as overdue the day after they were completed on time. ([#33](https://github.com/VolantisDev/ha-chore-helper/issues/33))
- "After" chores are counted from the day they were completed, also when that was early or late, and the next due date is updated at once. ([#76](https://github.com/VolantisDev/ha-chore-helper/issues/76))
- Due dates every or after a number of weeks, months or years were wrong for several periods, e.g. every 5 months or over new year. ([#61](https://github.com/VolantisDev/ha-chore-helper/issues/61))
- A monthly chore due at the end of the month and completed a day late skipped the next month.
- Due dates are up to date at once after a chore is created or changed, after a restart and after midnight. ([#39](https://github.com/VolantisDev/ha-chore-helper/issues/39))
- Dates added to chores with the frequency "Manual" had no effect. ([#41](https://github.com/VolantisDev/ha-chore-helper/issues/41))
- Chores stopped updating after their last added, removed or moved date had passed. ([#63](https://github.com/VolantisDev/ha-chore-helper/issues/63))
- Chores became unavailable after they were edited, and could not be reloaded or disabled. ([#63](https://github.com/VolantisDev/ha-chore-helper/issues/63))
- The chore calendar stayed after the last chore was removed. ([#83](https://github.com/VolantisDev/ha-chore-helper/issues/83))
- `date` is optional for `offset_date`, as documented. ([#33](https://github.com/VolantisDev/ha-chore-helper/issues/33))
- Errors with current Home Assistant versions. ([#66](https://github.com/VolantisDev/ha-chore-helper/issues/66)) ([#67](https://github.com/VolantisDev/ha-chore-helper/issues/67))
- The diagnostics download failed.

### Development

- A test suite with more than 600 tests, which runs on GitHub with the validation of Home Assistant and the Marketplace.
- Updated GitHub Actions.
- The documentation was rewritten and split into pages.

### Thanks

- [Ben McClure](https://github.com/bmcclure) for creating Chore Helper.
- The authors of these pull requests to the original project, whose fixes and ideas are used here: [Olen](https://github.com/Olen) ([#78](https://github.com/VolantisDev/ha-chore-helper/pull/78), [#79](https://github.com/VolantisDev/ha-chore-helper/pull/79)) and [SVNKoch](https://github.com/SVNKoch) ([#71](https://github.com/VolantisDev/ha-chore-helper/pull/71)).
- [Wallexus](https://github.com/Wallexus), who found the cause of ([#33](https://github.com/VolantisDev/ha-chore-helper/issues/33)).
- Everyone who reported the issues above.
