Fixed: "every" chores no longer show as overdue the day after they were completed on their due day, and `date` is now optional for `chore_helper.offset_date` as documented (#33).

### Completing "every" chores

Completing an "every" chore on its due day, or later, finishes that due date. The chore then shows the first scheduled date after the day of completion. Completing a daily, weekly or yearly chore before its due day does not skip the coming due date. For monthly chores, a completion counts for the calendar month it is made in.

If you forgot to mark a chore as done, pass the day you did it:

```yaml
action: chore_helper.complete
data:
  entity_id: sensor.sweep_floor
  last_completed: "2026-01-17 18:00:00"
```

### Moving the next due date

Leave out `date` to move the next due date:

```yaml
action: chore_helper.offset_date
data:
  entity_id: sensor.sweep_floor
  offset: 2
```
