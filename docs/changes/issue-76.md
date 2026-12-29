- Fixed: "after" chores are scheduled from the date they were completed, and the next due date is updated immediately after `chore_helper.complete` (#76).

### How "after" chores are scheduled

Once an "after" chore has been completed, the previous due date no longer matters. It does not matter whether you completed it early, on time or late. For example, a chore is due 7 days after completion, and was due on October 14:

| Completed on | Next due date |
| ------------ | ------------- |
| October 12   | October 19    |
| October 14   | October 21    |
| October 18   | October 25    |

If you also choose a day, the chore is due on the first such day after the period:

- **Weeks with a weekday:** the first such weekday at least N weeks after completion. Every 2 weeks on Saturday, completed on Sunday, January 11: due on Saturday, January 31.
- **Months with a day of the month:** the first such day at least N months after completion. If the month is shorter, its last day is used.
- **Months with a weekday (e.g. the 1st Saturday):** the first such weekday about N months after completion. It can be up to 9 days less than N months, because the date of the 1st Saturday changes from month to month. Completed on Saturday, July 4: due on Saturday, August 1.
- **Years with a date:** the first such date at least N years after completion. If you complete a yearly chore a few days late, it is therefore due on that date one year later than you might expect. Leave the date empty to count from the completion only.

With a first and last month, a chore that would be due outside of these months is due on the first possible date of the next season. A chore is never due before its start date.

To enter a completion afterwards, pass `last_completed`. The next due date is calculated from that date, so the chore can be overdue right away:

```yaml
action: chore_helper.complete
data:
  entity_id: sensor.clean_oven
  last_completed: "2026-10-18 18:00:00"
```

`chore_helper.complete` also fires the `chore_helper_loaded` event with the new due dates, except for manual (blank) chores. Automations that adjust the schedule can use it right after a completion.
