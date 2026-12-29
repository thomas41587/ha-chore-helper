# Scheduling

[Back to the overview](../README.md)

## Every vs After

Chores that schedule themselves use the prefix of either "after" or "every", and the distinction may seem slight but it can make a big difference in your chore schedule.

Chores that use the "every" prefix are always scheduled based on your start date of the chore. For example, if you start a monthly chore in January and you choose a period of 6 months, then your chore will always be in January and July. If you complete the chore in March, your next due date will still be in July because that is 6 months from the previous due date.

This is perfect for chores that depend on happening on certain days/weeks/months/years, but it's not ideal for many common chores. If you just cleaned the oven 3 days ago, but today is your scheduled oven cleaning day, you're likely not going to clean the oven again. If it's a monthly chore, then you probably aren't going to clean it for another month, right?

That's where the "after" prefix comes in. With an "after" chore, once you've completed it at least one time, it's then always scheduled based on the date you last completed it. Let's take the same example from last time: you start a monthly chore in January and choose a period of 6 months. If you complete the chore in March, then your next due date will be in September, and not July.

"After" chores are perfect for most types of cleaning. Even cleaning chores that should only happen during certain seasons work well with "after" periods because you can choose starting and ending months that will always be in effect. For example, you could configure a chore to mow the lawn every 2 weeks on Saturday between the months of April and November, and the next chore will always be on the Saturday that occurs at least 2 weeks since you last mowed the lawn.

## Time Period Options

The time periods are daily, weekly, monthly, yearly, and manual. All of the options except manual allow entering a numeric period of the selected units (e.g. 7 days, 1 week, 6 months, etc...). The time periods other than yearly and manual can also be configured with starting and ending months each year. Manual chores do not schedule any due dates automatically: see [Chores without a schedule](#chores-without-a-schedule-frequency-manual).

Daily chores simply get scheduled to occur every day, or every N days.

Weekly chores can be scheduled to occur on certain days of the week, or the weekdays can be left blank if you just want it to happen every 2 weeks regardless of the day.

Monthly chores can be scheduled in several ways based on the options you choose:
- On a certain day each due month
- On the Nth chosen weekday of the month
- On the chosen weekday of the Nth week of the month
- With none of the options chosen, an "every" chore is due on the same day of the month as the start date, and an "after" chore exactly N months after its completion

Yearly chores are scheduled to occur on a certain day and month each year, or every N years.

## How "after" chores are scheduled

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

## How periods are counted

"Every" chores count from the month, week or year of the start date, also over new year.
For example, a chore every 5 months that starts on 15 January 2026 is due on 15 January,
15 June and 15 November 2026, and then on 15 April 2027.

- If a month is too short for the chosen day, the chore is due on the last day of that
  month. Yearly chores on 29 February (`02/29`) are due on 28 February in other years.
- If you choose a first and last month, monthly chores skip due dates outside that range.
  If none of the due months is in the range, the period is counted from the first due
  date in the range instead.

## Completing "every" chores

Completing an "every" chore on its due day, or later, finishes that due date. The chore then shows the first scheduled date after the day of completion. Completing a daily, weekly or yearly chore before its due day does not skip the coming due date. For monthly chores, a completion counts for the closest due date: a chore due on the 15th that you complete on the 12th is done for that month.

If you forgot to mark a chore as done, pass the day you did it:

```yaml
action: chore_helper.complete
data:
  entity_id: sensor.sweep_floor
  last_completed: "2026-01-17 18:00:00"
```

## Moving the next due date

Leave out `date` to move the next due date:

```yaml
action: chore_helper.offset_date
data:
  entity_id: sensor.sweep_floor
  offset: 2
```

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

## When due dates are updated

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

## Chores without a schedule (frequency "Manual")

A chore with the frequency **Manual** has no schedule of its own. It is due only on the dates that you, or an automation, add to it. Use it for chores that depend on something Home Assistant can measure, such as emptying the vacuum after a number of running hours.

| You want to | Action | What happens |
| ----------- | ------ | ------------ |
| Make the chore due | `chore_helper.add_date` | The date is added. Today makes it due now, a past date makes it overdue. You can add several dates. |
| Mark it as done | `chore_helper.complete` | All dates up to and including the completion date are finished. Later dates stay. |
| Move a date | `chore_helper.offset_date` | The date moves by the given number of days. |
| Cancel a date | `chore_helper.remove_date` | The date is removed; without `date`, the next one. You can add it again later. |

The `add_dates` attribute lists the dates that are still open. They are kept when Home Assistant restarts. If there are none, the state is `unknown` and the chore is not on the calendar.

If you complete a chore before its date, that date stays open. Use `remove_date` if you no longer need it. If you add today's date after completing the chore today, it is due again.

You do not need `update_state` after these actions.

### Example: make a chore due today

This automation makes "Empty the vacuum" due when the robot has run for more than 5 hours. The condition skips the action if the chore is already due today.

```yaml
alias: "Vacuum: bin is full"
triggers:
  - trigger: numeric_state
    entity_id: sensor.vacuum_hours_since_emptied
    above: 5
conditions:
  - condition: template
    value_template: >
      {{ now().date() | string not in
         (state_attr('sensor.empty_the_vacuum', 'add_dates') or '') }}
actions:
  - action: chore_helper.add_date
    target:
      entity_id: sensor.empty_the_vacuum
    data:
      date: "{{ now().date() }}"
```

## The "Manual update" option

This option is separate from the frequency "Manual", and most chores do not need it. **Leave it off if you only want to add dates**, as in the example above.

Once a day, after a restart and after it was completed, each chore loads its due dates and fires the event `chore_helper_loaded`, with its `entity_id` and `due_dates`. (Completing a chore with the frequency "Manual" does not fire it.) What happens next depends on the option:

- **Off (default):** the chore updates its state right away.
- **On:** the chore keeps its old state after the daily event, so your automation can change the dates first. Finish the automation with `chore_helper.update_state`. The date actions and `complete` always update the state themselves.

With the option on, the number of days does not count down and the chore does not become overdue unless something updates the state each day.

### Example: calculate the date with "Manual update"

This chore is due on the last weekday (Monday to Friday) of each month. Create it with the frequency "Manual" and turn on "Manual update".

```yaml
alias: "Schedule the month-end chore"
triggers:
  - trigger: event
    event_type: chore_helper_loaded
    event_data:
      entity_id: sensor.pay_the_cleaner
actions:
  - variables:
      chore: sensor.pay_the_cleaner
      due: >
        {% set next_month = (now().replace(day=28) + timedelta(days=4)) %}
        {% set last_day = next_month - timedelta(days=next_month.day) %}
        {{ (last_day - timedelta(days=[last_day.weekday() - 4, 0] | max)).date() }}
  - if:
      - condition: template
        value_template: >
          {{ due >= now().date() | string
             and due not in (state_attr(chore, 'add_dates') or '')
             and due != (state_attr(chore, 'last_completed') | string)[:10] }}
    then:
      - action: chore_helper.add_date
        target:
          entity_id: "{{ chore }}"
        data:
          date: "{{ due }}"
  - action: chore_helper.update_state
    target:
      entity_id: "{{ chore }}"
```

The condition adds the date only if it is not in the past, not already added and not already completed. `update_state` must run every time, also when no date is added. If you remove the date yourself, the automation adds it again the next day.
