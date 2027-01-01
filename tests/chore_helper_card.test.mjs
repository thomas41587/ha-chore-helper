// Tests of the card's logic. Run with: node --test tests/chore_helper_card.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  daysUntil,
  dueText,
  findChoreIds,
  formatTime,
  normalizeConfig,
  selectChores,
  todayIn,
  translate,
} from "../custom_components/chore_helper/frontend/chore-helper-card.js";

const TODAY = "2026-01-10";

function chore(name, date, attributes = {}) {
  return {
    state: "0",
    attributes: { friendly_name: name, next_due_date: date, ...attributes },
  };
}

function select(states, config = {}, entities = {}) {
  const normalized = normalizeConfig(config);
  return selectChores(
    { states, entities },
    normalized,
    Object.keys(states),
    TODAY,
  );
}

const names = (chores) => chores.map(({ name }) => name);

test("configuration defaults and errors", () => {
  assert.deepEqual(normalizeConfig({}), {
    title: "",
    show: "due",
    owner: null,
    showNotes: false,
    confirm: true,
    entities: [],
  });
  assert.equal(normalizeConfig({ confirm: false }).confirm, false);
  assert.deepEqual(
    normalizeConfig({ entities: ["sensor.a", { entity: "sensor.b" }] }).entities,
    ["sensor.a", "sensor.b"],
  );
  assert.throws(() => normalizeConfig({ show: "later" }), /show/);
  assert.throws(() => normalizeConfig({ entities: "sensor.a" }), /entities/);
  assert.throws(() => normalizeConfig(undefined));
});

test("chores are found by platform, without the calendar", () => {
  const entities = {
    "sensor.mop": { platform: "chore_helper" },
    "sensor.hidden": { platform: "chore_helper", hidden: true },
    "sensor.other": { platform: "template" },
    "calendar.chores": { platform: "chore_helper" },
  };
  assert.deepEqual(findChoreIds(entities, normalizeConfig({})), ["sensor.mop"]);
  assert.deepEqual(
    findChoreIds(entities, normalizeConfig({ entities: ["sensor.hidden"] })),
    ["sensor.hidden"],
  );
  assert.deepEqual(findChoreIds(undefined, normalizeConfig({})), []);
});

test("show filters and sorting", () => {
  const states = {
    "sensor.none": chore("None", null),
    "sensor.far": chore("Far", "2026-03-01", { upcoming: false }),
    "sensor.soon": chore("Soon", "2026-01-12", { upcoming: true }),
    "sensor.unknown": chore("Attribute missing", "2026-01-13"),
    "sensor.today": chore("Today", "2026-01-10"),
    "sensor.today_early": chore("Today early", "2026-01-10", {
      due_time: "08:00:00",
    }),
    "sensor.overdue": chore("Overdue", "2026-01-07"),
  };
  const due = ["Overdue", "Today early", "Today"];
  const upcoming = [...due, "Soon", "Attribute missing"];
  assert.deepEqual(names(select(states)), due);
  assert.deepEqual(names(select(states, { show: "upcoming" })), upcoming);
  assert.deepEqual(names(select(states, { show: "all" })), [
    ...upcoming,
    "Far",
    "None",
  ]);
});

test("owner filter", () => {
  const states = {
    "sensor.a": chore("A", TODAY, { owners: ["person.anna", "person.ben"] }),
    "sensor.b": chore("B", TODAY, { owners: ["person.ben"] }),
    "sensor.c": chore("C", TODAY),
  };
  assert.deepEqual(names(select(states, { owner: "person.anna" })), ["A"]);
  assert.deepEqual(names(select(states)), ["A", "B", "C"]);
});

test("notes, icon and missing entities", () => {
  const states = {
    "sensor.a": chore("A", TODAY, { notes: " <b>1:1</b> ", icon: "mdi:bell" }),
    "sensor.gone": undefined,
  };
  const [hidden] = select(states);
  assert.equal(hidden.notes, "");
  assert.equal(hidden.icon, "mdi:bell");
  const entities = { "sensor.a": { icon: "mdi:mop" } };
  const [shown] = select(states, { show_notes: true }, entities);
  assert.equal(shown.notes, "<b>1:1</b>");
  assert.equal(shown.icon, "mdi:mop");
});

test("days are counted by calendar day in the server's time zone", () => {
  assert.equal(daysUntil("2026-03-30", "2026-03-28"), 2); // Clock change
  assert.equal(daysUntil("2025-12-31", "2026-01-01"), -1);
  assert.equal(daysUntil(null, TODAY), null);
  assert.equal(daysUntil("None", TODAY), null);
  const now = new Date("2026-01-09T23:30:00Z");
  assert.equal(todayIn("Europe/Berlin", now), "2026-01-10");
  assert.equal(todayIn("America/New_York", now), "2026-01-09");
});

test("due texts in English and German", () => {
  const cases = [
    [{ days: -3 }, "Overdue by 3 days", "Seit 3 Tagen überfällig"],
    [{ days: -1 }, "Overdue by 1 day", "Seit 1 Tag überfällig"],
    [{ days: 0 }, "Due today", "Heute fällig"],
    [{ days: 0, overdue: true }, "Overdue since today", "Seit heute überfällig"],
    [{ days: 1 }, "Due tomorrow", "Morgen fällig"],
    [{ days: 5 }, "Due in 5 days", "In 5 Tagen fällig"],
    [{ days: null }, "No due date", "Kein Fälligkeitsdatum"],
    [{ days: 0, unavailable: true }, "Unavailable", "Nicht verfügbar"],
  ];
  for (const [item, english, german] of cases) {
    assert.equal(dueText(item, "en"), english);
    assert.equal(dueText(item, "de-CH"), german);
  }
  assert.equal(translate("fr", "complete"), "Done");
  assert.equal(translate("constructor", "complete"), "Done");
});

test("due time follows the user's time format", () => {
  assert.equal(formatTime("18:05:00", { language: "de" }), "18:05");
  assert.match(formatTime("18:05", { language: "de", time_format: "12" }), /^6:05/);
  assert.equal(formatTime("18:05", { language: "en", time_format: "24" }), "18:05");
  assert.equal(formatTime(null), "");
  assert.equal(
    dueText({ days: 0, dueTime: "18:05:00" }, "de", { language: "de" }),
    "Heute fällig, 18:05",
  );
});

test("names cannot inject placeholders or special replacement patterns", () => {
  assert.equal(
    translate("en", "complete_label", { name: "$& {name} <i>" }),
    "Done: $& {name} <i>",
  );
});

test("last_completed_by resolves the person's friendly name", () => {
  const states = {
    "person.anna": { state: "home", attributes: { friendly_name: "Anna" } },
    "sensor.a": chore("A", TODAY, { last_completed_by: "person.anna" }),
    "sensor.b": chore("B", TODAY, { last_completed_by: "person.ben" }),
    "sensor.c": chore("C", TODAY),
  };
  const items = selectChores(
    { states, entities: {} },
    normalizeConfig({}),
    ["sensor.a", "sensor.b", "sensor.c"],
    TODAY,
  );
  assert.deepEqual(
    items.map(({ name, completedBy }) => [name, completedBy]),
    [
      ["A", "Anna"],
      ["B", "person.ben"],
      ["C", null],
    ],
  );
  assert.equal(
    translate("en", "last_done_by", { name: "Anna" }),
    "Last done by Anna",
  );
  assert.equal(
    translate("de", "last_done_by", { name: "Anna" }),
    "Zuletzt erledigt von Anna",
  );
});
