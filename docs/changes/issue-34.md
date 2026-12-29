Add optional notes to a chore, e.g. cleaning instructions, shown as an attribute and in the calendar (#34).

### Notes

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
