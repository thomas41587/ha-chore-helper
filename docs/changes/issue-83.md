- The `calendar.chores` calendar is removed together with the last visible chore, and the new action `chore_helper.clear_dates` clears manually added, removed and moved dates (#83).

### Calendar

All chores that are not hidden share one calendar, `calendar.chores`. It is created with the first visible chore and stays while at least one visible chore is loaded. When the last visible chore is removed, disabled or hidden, the calendar disappears by itself.

### `chore_helper.clear_dates`

Clears dates that were changed with `add_date`, `remove_date` or `offset_date`, and updates the chore.

| Attribute   | Description                                                                                     |
| :---------- | :---------------------------------------------------------------------------------------------- |
| `entity_id` | The chore entity ID (e.g. `sensor.sweep_floor`), or a list of them                               |
| `type`      | Which dates to clear: `add`, `remove` and/or `offset`. **Optional**, clears all three by default |

```yaml
action: chore_helper.clear_dates
data:
  entity_id: sensor.sweep_floor
  type:
    - remove
```
