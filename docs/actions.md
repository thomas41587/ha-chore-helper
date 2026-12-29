# Actions

[Back to the overview](../README.md)

Home Assistant used to call actions "services". All date actions and `complete` recalculate the schedule and update the chore at once.

`entity_id` can be one chore or a list of them. You can also use `target`.

## `chore_helper.complete`

Marks a chore as completed and calculates the next due date.

| Field | Required | Description |
| :--- | :--- | :--- |
| `entity_id` | yes | The chore or chores to complete. |
| `last_completed` | no | When the chore was completed. Default: now. |
| `completed_by` | no | The `person` who completed the chore. Default: the person linked to the user who called the action. See [Owners](owners.md). |

## `chore_helper.add_date`

Adds a due date to a chore, next to its schedule. A date before the start date or before the last completion of a scheduled chore has no effect.

| Field | Required | Description |
| :--- | :--- | :--- |
| `entity_id` | yes | The chore or chores to add a due date to. |
| `date` | yes | The date the chore is due. |

## `chore_helper.offset_date`

Moves one due date by a number of days. For an "after" chore, later dates change as well once you complete it, because they are counted from the completion.

| Field | Required | Description |
| :--- | :--- | :--- |
| `entity_id` | yes | The chore or chores to change. |
| `offset` | yes | The number of days, from -31 to 31. |
| `date` | no | The scheduled date to move. Default: the next due date. |

## `chore_helper.remove_date`

Removes one due date, e.g. to skip a chore once. A date that you added with `add_date` is removed again. A removed date of the schedule stays removed: use `clear_dates` to bring it back.

| Field | Required | Description |
| :--- | :--- | :--- |
| `entity_id` | yes | The chore or chores to change. |
| `date` | no | The date to remove. Default: the next due date. |

## `chore_helper.clear_dates`

Clears dates that were changed with `add_date`, `remove_date` or `offset_date`, and updates the chore.

| Attribute   | Description                                                                                     |
| :---------- | :---------------------------------------------------------------------------------------------- |
| `entity_id` | The chore entity ID (e.g. `sensor.sweep_floor`), or a list of them                               |
| `type`      | Which dates to clear: `add`, `remove` and/or `offset`. **Optional**, clears all three by default |

```yaml
action: chore_helper.clear_dates
data:
  entity_id: sensor.sweep_floor
  type:
    - remove
```

## `chore_helper.update_state`

Recalculates the schedule and the state. You only need it for chores with the option [Manual update](scheduling.md#the-manual-update-option).

| Field | Required | Description |
| :--- | :--- | :--- |
| `entity_id` | yes | The chore or chores to update. |

## `chore_helper.create`

Creates a new chore. It is stored like a chore from the UI, so an administrator can change or delete it later under **Settings > Devices & services > Helpers**.

> **Every user who can log in to Home Assistant can create chores with this action**, not only administrators. The action cannot change or delete chores.

| Field | Required | Description |
| --- | --- | --- |
| `name` | yes | Name of the chore. |
| `frequency` | no | `every-n-days` (default), `every-n-weeks`, `every-n-months`, `every-n-years`, `after-n-days`, `after-n-weeks`, `after-n-months`, `after-n-years` or `blank` (manual). |
| `period` | no | The number of days, weeks, months or years, 1 to 1000. Default: 1. Ignored for `blank`. |
| `start_date` | no | First day of the schedule, for example `"2026-01-31"`. Default: today. Ignored for `blank`. |
| `chore_day` | no | `mon`, `tue`, `wed`, `thu`, `fri`, `sat` or `sun`. Only for weekly and monthly frequencies. For monthly ones it is the first such day of the month. |
| `day_of_month` | no | 1 to 31. Only for monthly frequencies, not together with `chore_day`. |
| `date` | no | Due date as `"mm/dd"`. Only for yearly frequencies. |
| `icon` | no | Icon while the chore is not due. Default: `mdi:broom`. |
| `due_time` | no | Time of day the chore is due, for example `"18:00"`. |
| `notes` | no | Additional information about the chore. |
| `owners` | no | One or more `person` entities. |
| `upcoming_days` | no | Number of days before the due date from which the chore counts as upcoming, 0 to 365. |

The action also accepts all other options of [chores in YAML](yaml.md), such as `first_month`, `target_calendar` or `forecast_dates`.

Empty fields count as missing. If a value is wrong or does not fit the frequency, the action fails and creates nothing.

The action can return the entity ID of the new chore:

```yaml
- action: chore_helper.create
  data:
    name: Change bed linen
    frequency: every-n-weeks
    period: 2
    chore_day: sat
  response_variable: chore
- action: chore_helper.complete
  data:
    entity_id: "{{ chore.entity_id }}"
```

### Example: add chores from a dashboard

An administrator sets this up once. After that, everyone who can see the dashboard can add chores.

Add two helpers and a script to `configuration.yaml`, then restart Home Assistant. You can also create them in the UI.

```yaml
input_text:
  new_chore_name:
    name: New chore
    icon: mdi:broom

input_number:
  new_chore_days:
    name: Repeat every (days)
    min: 1
    max: 365
    step: 1
    mode: box

script:
  add_chore_from_dashboard:
    alias: Add chore from dashboard
    icon: mdi:plus
    sequence:
      # Do nothing while the name is empty
      - condition: template
        value_template: >-
          {{ states('input_text.new_chore_name') | trim
             not in ['', 'unknown', 'unavailable'] }}
      - action: chore_helper.create
        data:
          name: "{{ states('input_text.new_chore_name') }}"
          period: "{{ states('input_number.new_chore_days') }}"
      # Empty the text field for the next chore
      - action: input_text.set_value
        target:
          entity_id: input_text.new_chore_name
        data:
          value: ""
```

Add this card to the dashboard:

```yaml
type: vertical-stack
cards:
  - type: entities
    title: Add a chore
    entities:
      - input_text.new_chore_name
      - input_number.new_chore_days
  - type: button
    name: Add chore
    icon: mdi:plus
    tap_action:
      action: perform-action
      perform_action: script.add_chore_from_dashboard
```

### Example: a script with fields

A script with fields needs no helpers. Home Assistant asks for the fields in the dialog of the script.

```yaml
script:
  add_chore:
    alias: Add a chore
    icon: mdi:playlist-plus
    fields:
      name:
        name: Name
        required: true
        selector:
          text:
      frequency:
        name: Frequency
        selector:
          select:
            options:
              - label: Every [x] days
                value: every-n-days
              - label: Every [x] weeks
                value: every-n-weeks
              - label: Every [x] months
                value: every-n-months
      period:
        name: Period
        selector:
          number:
            min: 1
            max: 365
            mode: box
      chore_day:
        name: Day of the week (not for days)
        selector:
          select:
            options:
              - label: Monday
                value: mon
              - label: Tuesday
                value: tue
              - label: Wednesday
                value: wed
              - label: Thursday
                value: thu
              - label: Friday
                value: fri
              - label: Saturday
                value: sat
              - label: Sunday
                value: sun
      notes:
        name: Notes
        selector:
          text:
            multiline: true
    sequence:
      - action: chore_helper.create
        data:
          name: "{{ name }}"
          frequency: "{{ frequency | default('') }}"
          period: "{{ period | default('') }}"
          chore_day: "{{ chore_day | default('') }}"
          notes: "{{ notes | default('') }}"
```

Add this card to the dashboard. A tap opens the dialog of the script:

```yaml
type: button
entity: script.add_chore
name: Add chore
tap_action:
  action: more-info
```

## `chore_helper.export`

Returns all chores as YAML. See [Chores in YAML](yaml.md#export-chores).
