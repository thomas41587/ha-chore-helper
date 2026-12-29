Added the events `chore_helper_due`, `chore_helper_overdue` and `chore_helper_completed`, and a blueprint, so one automation can handle all chores (#82).

## Events

Chore Helper fires an event when something happens to a chore. One automation that listens to these events handles all chores, including chores you add later.

| Event                    | Fired when                                                                                        |
| ------------------------ | ------------------------------------------------------------------------------------------------- |
| `chore_helper_due`       | The chore becomes due: at the start of the due day, or at the due time if the chore has one.      |
| `chore_helper_overdue`   | The due date has passed: on the next day, also for a chore with a due time.                       |
| `chore_helper_completed` | The chore is completed with the `chore_helper.complete` action.                                   |

`chore_helper_due` and `chore_helper_overdue` are fired once per due date, within about 10 seconds. If Home Assistant was off at that moment, they are fired after it has started. Restarting or changing the options of a chore does not repeat them. An automation that you create later does not get the events of chores that were already due.

| Event data       | Description                                                                         |
| ---------------- | ----------------------------------------------------------------------------------- |
| `entity_id`      | The entity ID of the chore.                                                         |
| `name`           | The name of the chore.                                                              |
| `next_due_date`  | The due date, such as `2026-01-12`. For a completed chore, this is the new due date. |
| `due_time`       | The due time, such as `18:00:00`, or `null`.                                        |
| `overdue_days`   | The number of days the chore is overdue, or `0`.                                    |
| `notes`          | The notes of the chore. Only present if set.                                        |
| `owners`         | The owners of the chore. Only present if set.                                       |
| `last_completed` | When the chore was completed. Only for `chore_helper_completed`.                    |
| `last_completed_by` | The person who completed the chore, or `null`. Only for `chore_helper_completed`. |

### One automation for all chores

Replace `notify.mobile_app_my_phone` with the notify action of your phone:

```yaml
alias: Chore notifications
mode: queued
max: 100
triggers:
  - trigger: event
    event_type:
      - chore_helper_due
      - chore_helper_overdue
actions:
  - action: notify.mobile_app_my_phone
    data:
      title: Chores
      message: >-
        {{ trigger.event.data.name }} is
        {{ 'overdue' if trigger.event.event_type == 'chore_helper_overdue' else 'due' }}
        ({{ trigger.event.data.next_due_date }}).
```

Keep `mode: queued`: several chores can become due at the same moment, and the default mode would skip all but the first. To call your own script instead, use it as the action and pass `{{ trigger.event.data.entity_id }}` to it.

### Blueprint

The blueprint does the same without YAML. HACS does not install blueprints, so import it once:

1. Go to **Settings** > **Automations & scenes** > **Blueprints** and select **Import blueprint**.
2. Enter `https://github.com/thomas41587/ha-chore-helper/blob/main/blueprints/automation/chore_helper/chore_notification.yaml`.
3. Create an automation from **Chore notification**. Choose the events, optionally the chores, and the notification action. Without changes, it shows a notification in Home Assistant for every chore that becomes due or overdue.

In the notification action you can use the variables `title`, `message`, `chore_name`, `chore_entity`, `due_date`, `due_time`, `overdue_days`, `notes` and `owners`:

```yaml
action: notify.mobile_app_my_phone
data:
  title: "{{ title }}"
  message: "{{ message }}"
```
