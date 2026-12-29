Fixed: chores every or after X weeks, months or years get correct due dates for every period; some future dates of existing chores can change (#61).

### How periods are counted

"Every" chores count from the month, week or year of the start date, also over new year.
For example, a chore every 5 months that starts on 15 January 2026 is due on 15 January,
15 June and 15 November 2026, and then on 15 April 2027.

"After" chores in months or years are due on the first matching day once the period is
over. For example, a chore after 6 months on day 1 that was completed on 5 March is due
on 1 October.

- If a month is too short for the chosen day, the chore is due on the last day of that
  month. Yearly chores on 29 February (`02/29`) are due on 28 February in other years.
- If you choose a first and last month, monthly chores skip due dates outside that range.
  If none of the due months is in the range, the period is counted from the first due
  date in the range instead.
