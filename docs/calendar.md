# Calendars

[Back to the overview](../README.md)

## The chore calendar

All chores that are not hidden share one calendar, `calendar.chores`. It is created with the first visible chore and stays while at least one visible chore is loaded. When the last visible chore is removed, disabled or hidden, the calendar disappears by itself.

The calendar also shows forecast dates after the next one. They are exact for "every" chores. For "after" chores they are an estimate, because they depend on when you complete the chore.

## Use an existing calendar

By default, chores only appear in the built-in `calendar.chores`. To also add a chore to a
calendar you already use, open the chore's options and select it under **Also add the next
due date to this calendar**. Clear the field to stop.

Example: the chore "Vacuum" is next due on 12 January and uses `calendar.family`.
The family calendar gets one all-day event "Vacuum" on 12 January. When you complete the
chore, that event is replaced by one for the next due date.

- Only the next due date is written, not the forecast.
- If the chore has a due time, the event starts at that time and lasts 30 minutes.
- The chore's notes become the description of the event.
- The built-in calendar does not change. "Hide in calendar" only applies to the built-in
  calendar.
- Changes appear after a few seconds, so that several changes in a row write one event.
- The event is not a two-way link: editing or deleting it does not change the chore, and a
  deleted event is not created again for the same date.

### Which calendars work

Home Assistant decides per calendar what is possible:

| Calendar | New event | Old event when the date changes |
| --- | --- | --- |
| Can create and delete events (for example Local Calendar, Google Calendar) | Created | Deleted |
| Can only create events (for example CalDAV) | Created | **Stays, delete it yourself** |
| Read-only | Not possible, not offered | - |

In a calendar that can only create events, old events add up: one for each due date.

### When an old event is not deleted

Chore Helper only deletes an event if it is certain that it created it. The old event also
stays if:

- somebody changed its title, time or description,
- the calendar did not show the new event right after creating it, so that it could not be
  identified,
- an identical event already existed. Chore Helper then uses that event instead of adding a
  second one, and never deletes it.
- the calendar could not be reached for 30 days,
- you removed your last chore and restarted Home Assistant before the event was deleted.

### If the calendar is unavailable

Chore Helper writes one warning to the log and tries again every 5 minutes. If you rename
the entity ID of the calendar, select the calendar again in the options of the chore.
