Fixed chores that stopped updating after their last added, removed or offset date expired, chores that became unavailable after editing, and the diagnostics download. (#63, #67)

### Editing, reloading and disabling chores

A chore is reloaded when you change its options or rename it. It keeps its entity ID, its last
completed date and its added, removed and offset dates. You can also reload, disable, enable and
delete a chore from its menu under **Settings > Devices & services** without restarting Home
Assistant.

The attributes `add_dates`, `remove_dates` and `offset_dates` are `None` when there are no such
dates. Earlier versions could also leave an empty text. A template that works with both:

```yaml
{{ (state_attr('sensor.water_plants', 'add_dates') or '').split() }}
```

### Diagnostics

To attach diagnostics to a bug report, open the menu of the chore under **Settings > Devices &
services** and select **Download diagnostics**. This also works for a disabled chore; the file then
contains only its configuration.
