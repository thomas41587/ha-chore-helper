- Due dates are up to date at once: after creating or changing a chore, after a restart, after every date action, and right after local midnight (#39).

### When due dates are updated

A chore shows its next due date as soon as it is created, its options are changed, or Home Assistant loads it after a restart. The actions `add_date`, `remove_date`, `offset_date` and `update_state` recalculate the schedule and show the result immediately. The number of days changes within about 10 seconds after midnight in your local time zone.

For example, this moves a chore forward by two days, and the new date is visible right away:

```yaml
action: chore_helper.offset_date
target:
  entity_id: sensor.sweep_floor
data:
  date: "2026-01-12"
  offset: 2
```

Chores with the **Manual update** option only change when you call one of their actions. A new one therefore has no due date until then. The event `chore_helper_loaded` is fired once a day for each chore, and within about 10 seconds after a chore is created or Home Assistant has started. Use it to adjust the dates and then call `chore_helper.update_state`:

```yaml
triggers:
  - trigger: event
    event_type: chore_helper_loaded
    event_data:
      entity_id: sensor.sweep_floor
actions:
  - action: chore_helper.update_state
    target:
      entity_id: sensor.sweep_floor
```
