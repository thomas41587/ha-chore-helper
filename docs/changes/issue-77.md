Chores can be created in YAML, and the new action `chore_helper.export` returns all chores as YAML (#77).

## Chores in YAML

You can write chores in `configuration.yaml` or in a package, for example to create many by copy and paste:

```yaml
chore_helper:
  chores:
    - unique_id: clean_litter
      name: Clean litter
      frequency: every-n-weeks
      period: 1
      chore_day: sat
      start_date: 2026-01-03
    - unique_id: water_plants
      name: Water plants
      frequency: after-n-days
      period: 4
      icon_normal: mdi:watering-can
```

Check the configuration, then restart Home Assistant. Each entry becomes a normal chore that you can also edit in the UI.

- `unique_id`, `name` and `frequency` are required, and `period` for every frequency except `blank`. Each `unique_id` can be used once.
- Options that you leave out get the same defaults as in the UI. Without `start_date`, a chore starts on the day it is first imported.
- When you change a chore in YAML, the next restart replaces all its options, including changes made in the UI. As long as its YAML stays the same, changes made in the UI are kept.
- When you remove a chore from YAML, the chore stays. Delete it in the UI. If you delete a chore only in the UI, the next restart creates it again.
- If one chore in YAML is wrong, Home Assistant does not load Chore Helper at all until it is corrected. The log says which option is wrong.

| Option | Values | Frequencies |
| --- | --- | --- |
| `frequency` | `every-n-days`, `every-n-weeks`, `every-n-months`, `every-n-years`, `after-n-days`, `after-n-weeks`, `after-n-months`, `after-n-years`, `blank` (manual) | |
| `period` | 1 to 1000 | all except `blank` |
| `start_date` | date, like `2026-01-03` | all except `blank` |
| `first_month`, `last_month` | `jan` to `dec` | days, weeks, months |
| `chore_day` | `mon` to `sun` | weeks, months |
| `first_week` | 1 to 52 | weeks |
| `day_of_month` | 1 to 31, not together with `chore_day` | months |
| `weekday_order_number` | 1 to 5, or -1 (last) to -4, needs `chore_day` | months |
| `force_week_order_numbers` | `true` or `false`, needs `chore_day` | months |
| `due_date_offset` | -7 to 7 days | months |
| `date` | `mm/dd`, like `05/31` | years |
| `due_time` | time in quotes, like `"18:30:00"` | all |
| `notes` | text | all |
| `owners` | list of `person` entities | all |
| `upcoming_days` | 0 to 365 | all |
| `target_calendar` | a `calendar` entity | all |
| `forecast_dates` | 0 to 100, default 10 | all |
| `hidden`, `manual_update`, `show_overdue_today` | `true` or `false`, default `false` | all |
| `icon_normal`, `icon_tomorrow`, `icon_today`, `icon_overdue` | icon, like `mdi:broom`, or `null` for no icon | all |

## Export chores

The action `chore_helper.export` returns all chores in the form shown above. Run it in **Developer tools > Actions** and copy the response to `configuration.yaml`, on the same or on another system:

```yaml
action: chore_helper.export
```

On the same system, the exported YAML takes over the existing chores. It does not create copies, because the `unique_id` in the export identifies the chore. The export contains the options only, not when a chore was last completed or dates that were added, removed or moved with an action.
