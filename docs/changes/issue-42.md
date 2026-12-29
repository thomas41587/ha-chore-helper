Chores can have owners, and the `complete` action records who completed a chore (#42).

### Owners

Choose one or more people in the optional **Owners** field when you create or edit a chore. Leave it empty if the chore belongs to nobody in particular.

| Attribute           | Description                                                                              |
| ------------------- | ---------------------------------------------------------------------------------------- |
| `owners`            | List of person entity IDs, for example `["person.anna", "person.ben"]`. Empty if none.   |
| `last_completed_by` | The person entity that last completed the chore, or `null` if that is not known.         |

The `chore_helper.complete` action has one more optional field:

| Service Data Attribute | Optional | Description                                                                                                 |
| ---------------------- | -------- | ----------------------------------------------------------------------------------------------------------- |
| `completed_by`         | Yes      | The person who completed the chore. If not specified, the person linked to the user who called the action. |

If you tap a button on a dashboard, the person is filled in from your login, provided that your person is linked to your user under "Settings" -> "People". An automation that runs by itself has no user, so set `completed_by` there if you want to record someone:

```yaml
action: chore_helper.complete
target:
  entity_id: sensor.vacuum
data:
  completed_by: person.anna
```

#### A dashboard for each person

This dashboard has one view per person. A shared chore appears in the view of each of its owners. Replace the names and the person entity IDs with your own.

```yaml
views:
  - title: Anna
    cards:
      - type: markdown
        title: Anna's chores
        content: |
          {% for chore in states.sensor
             if 'person.anna' in chore.attributes.get('owners', []) %}
          - {{ chore.name }}: {{ chore.attributes.next_due_date }}
          {%- endfor %}
  - title: Ben
    cards:
      - type: markdown
        title: Ben's chores
        content: |
          {% for chore in states.sensor
             if 'person.ben' in chore.attributes.get('owners', []) %}
          - {{ chore.name }}: {{ chore.attributes.next_due_date }}
          {%- endfor %}
```

#### Notify the owners of a due chore

Every morning, this automation sends each person one message with their own chores that are due today or overdue. List each person with the notify entity of their phone under `phones`.

```yaml
automation:
  - alias: Notify the owners of due chores
    triggers:
      - trigger: time
        at: "08:00:00"
    variables:
      phones:
        person.anna: notify.anna_phone
        person.ben: notify.ben_phone
    actions:
      - repeat:
          for_each: "{{ phones.keys() | list }}"
          sequence:
            - variables:
                due_chores: >-
                  {% set ns = namespace(names=[]) %}
                  {% for chore in states.sensor
                     if repeat.item in chore.attributes.get('owners', [])
                     and chore.state | int(1) <= 0 %}
                    {% set ns.names = ns.names + [chore.name] %}
                  {% endfor %}
                  {{ ns.names }}
            - if: "{{ due_chores | count > 0 }}"
              then:
                - action: notify.send_message
                  target:
                    entity_id: "{{ phones[repeat.item] }}"
                  data:
                    message: "Chores due: {{ due_chores | join(', ') }}"
```
