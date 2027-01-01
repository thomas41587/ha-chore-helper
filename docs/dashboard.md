# Dashboards

[Back to the overview](../README.md)

## Dashboard card

The integration comes with a card that lists your chores, soonest first, with a button to complete
each one. There is nothing to install or add as a resource: restart Home Assistant after the update,
reload the browser page, then edit a dashboard, select **Add card** and search for "Chore Helper".

The card finds all chores by itself. If a chore has a `last_completed_by` person, the card shows
who last completed it. Select a chore to open its details.

```yaml
type: custom:chore-helper-card
title: Chores
show: upcoming
owner: person.anna
show_notes: true
```

| Option | Default | Description |
| --- | --- | --- |
| `title` | none | Heading of the card. |
| `show` | `due` | `due`: due today or overdue. `upcoming`: also the chores whose `upcoming` attribute is true. `all`: every chore, also those without a due date. |
| `owner` | none | Person entity ID. Shows only the chores that have this person as an owner. |
| `show_notes` | `false` | Show the notes of each chore. |
| `confirm` | `true` | Ask before a chore is completed. |
| `entities` | all chores | List of chore entity IDs, to show only these. The other options still apply. |

Chores that are hidden in the entity settings are only shown if you list them in `entities`.
The card is available in English and German.

## Notes

Use the optional **Notes** field of a chore for instructions, such as mixing ratios or a checklist.
The field accepts several lines and Markdown. Clear the field to remove the notes.

The notes are available as:

- the `notes` attribute of the chore sensor (`None` without notes). The attribute is not stored in
  the recorder database, so it does not appear in the history.
- the description of the chore's events in the `Chores` calendar.

This Markdown card shows the notes of all chores that are due today or overdue:

```yaml
type: markdown
title: How to do today's chores
content: |
  {% for chore in states.sensor
     | selectattr('attributes.device_class', 'eq', 'chore_helper__schedule')
     | selectattr('attributes.notes')
     if chore.state | int(1) <= 0 %}
  ### {{ chore.name }}

  {{ chore.attributes.notes }}

  {% endfor %}
```

## Show chores on a dashboard only when they are almost due

Set **Upcoming this many days before the due date** (0-365) in the options of a chore. The `upcoming`
attribute of the chore sensor is then:

- `true` when the chore is overdue, due today, or due within that many days;
- `false` when it is due later than that.

With `0` a chore is upcoming from the due date itself. If you leave the option empty, the chore is upcoming
whenever it has a due date. A chore without a due date is never upcoming.

For example, use `5` for a chore that repeats every 14 days, and `30` for one that repeats every 180 days.
The option does not hide anything by itself: filter on the attribute in your dashboard.

### With the auto-entities card

This needs the custom card [auto-entities](https://github.com/thomasloven/lovelace-auto-entities).

```yaml
type: custom:auto-entities
card:
  type: entities
  title: Chores
filter:
  include:
    - integration: chore_helper
      domain: sensor
      attributes:
        upcoming: true
sort:
  method: state
  numeric: true
```

### Without a custom card

The built-in Markdown card can list the same chores with a template:

```yaml
type: markdown
title: Chores
content: |
  {%- set chores = integration_entities('chore_helper') | expand
       | selectattr('attributes.upcoming', 'defined')
       | selectattr('attributes.upcoming')
       | sort(attribute='attributes.next_due_date') %}
  {%- for chore in chores %}
  - **{{ chore.name }}**: {{ chore.attributes.next_due_date }}
    {%- if chore.attributes.overdue %} (overdue){% endif %}
  {%- else %}
  Nothing to do.
  {%- endfor %}
```
