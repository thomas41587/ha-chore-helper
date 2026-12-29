- Fixed: "after" chores are scheduled from the date they were completed, and the next due date is updated immediately after `chore_helper.complete` (#76).

### How "after" chores are scheduled

Once an "after" chore has been completed, the previous due date no longer matters. It does not matter whether you completed it early, on time or late. For example, a chore is due 7 days after completion, and was due on October 14:

| Completed on | Next due date |
| ------------ | ------------- |
| October 12   | October 19    |
| October 14   | October 21    |
| October 18   | October 25    |

If you also choose a day, the chore is due on such a day close to the full period:

- **Weeks with a weekday:** the first such weekday at least N weeks after completion. Every 2 weeks on Saturday, completed on Sunday, January 11: due on Saturday, January 31.
- **Months with a day of the month:** that day of the month, closest to N months after completion. Every month on the 15th, completed two days late on January 17: due on February 15. If the month is shorter, its last day is used.
- **Months with a weekday (e.g. the 1st Saturday):** that weekday, closest to N months after completion. Completed on Saturday, July 4: due on Saturday, August 1.
- **Years with a date:** that date, closest to N years after completion. Every year on May 1, completed late on May 5, 2026: due on May 1, 2027. Leave the date empty to count from the completion only.

With a first and last month, a chore that would be due outside of these months is due on the first possible date of the next season. A chore is never due before its start date.

To enter a completion afterwards, pass `last_completed`. The next due date is calculated from that date, so the chore can be overdue right away:

```yaml
action: chore_helper.complete
data:
  entity_id: sensor.clean_oven
  last_completed: "2026-10-18 18:00:00"
```

`chore_helper.complete` also fires the `chore_helper_loaded` event with the new due dates, except for manual (blank) chores. Automations that adjust the schedule can use it right after a completion.
