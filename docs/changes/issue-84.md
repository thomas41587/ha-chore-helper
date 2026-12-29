Added an optional due time: a chore becomes overdue after this time on its due day (#84).

## Due time

Set **Due time** in the chore's settings when a chore is due at a specific time of day. Clear the field to make the chore due all day again.

With a due time:

- On the due day the state stays `0`. The chore becomes overdue at the due time: `overdue` changes to `true` and the overdue icon is shown. `overdue_days` stays `0` until the next day.
- The next due time does not depend on when you complete the chore. A daily chore due at 20:00 that you complete at 21:00 is due at 20:00 the next day.
- The calendar shows a 30-minute event at the due time instead of an all-day event.

Without a due time, a chore becomes overdue the day after its due date.

| Attribute | Description |
|:----------|:------------|
| `due_time` | The due time, for example `20:00:00`. Empty without a due time. |
| `next_due` | Date and time the chore is next due, with time zone, for example `2026-01-05T20:00:00+01:00`. Empty without a due time. |

The due time is a local time, also after a daylight saving change. If the time is skipped that day, the chore is due an hour later (02:30 becomes 03:30). If it occurs twice, the first one counts.

Example: send a notification when the medicine was not taken at the due time.

```yaml
triggers:
  - trigger: state
    entity_id: sensor.take_medicine
    attribute: overdue
    from: false
    to: true
actions:
  - action: notify.notify
    data:
      message: "Time to take your medicine"
```
