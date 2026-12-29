- Added a dashboard card that lists due chores with a button to complete each one (#35).

## Dashboard card

The integration comes with a card that lists your chores, soonest first, with a button to complete
each one. There is nothing to install or add as a resource: restart Home Assistant after the update,
reload the browser page, then edit a dashboard, select **Add card** and search for "Chore Helper".

The card finds all chores by itself. Select a chore to open its details.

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
