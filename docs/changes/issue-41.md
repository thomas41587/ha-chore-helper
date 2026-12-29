Changelog: Dates added with `chore_helper.add_date` now make chores with the "Manual" frequency due and show on the calendar; "Manual update" is documented. (#41)

Upgrade note: dates you added to such a chore earlier had no effect until now. If they are still listed in the `add_dates` attribute, the chore becomes due or overdue after the update. Complete the chore or remove the dates.

## README text

### Chores without a schedule (frequency "Manual")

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

#### Example: make a chore due today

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

### The "Manual update" option

This option is separate from the frequency "Manual", and most chores do not need it. **Leave it off if you only want to add dates**, as in the example above.

Once a day, and after a restart, each chore loads its due dates and fires the event `chore_helper_loaded`, with its `entity_id` and `due_dates`. What happens next depends on the option:

- **Off (default):** the chore updates its state right away.
- **On:** the chore keeps its old state, so your automation can change the dates first. The event is repeated about every 10 seconds until the state is updated. Finish the automation with `chore_helper.update_state`.

With the option on, the number of days does not count down and the chore does not become overdue unless something updates the state each day.

### chore_helper.update_state

Recalculates the state and the attributes from the due dates that are already loaded. It does not add dates. You only need it for chores with "Manual update" turned on.

#### Example: calculate the date with "Manual update"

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
