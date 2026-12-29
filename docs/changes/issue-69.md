- New option to set, per chore, how many days before the due date it counts as upcoming, and a new `upcoming` attribute to filter dashboards on (#69).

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
