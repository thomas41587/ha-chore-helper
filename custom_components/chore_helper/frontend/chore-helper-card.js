/**
 * Chore Helper card: lists chores with a button to complete each one.
 *
 * Loaded by the integration itself (see frontend_card.py). No dependencies.
 * The exported functions are pure so that they can be tested with Node.js.
 */

const CARD_TYPE = "chore-helper-card";
const PLATFORM = "chore_helper";
const DEFAULT_ICON = "mdi:broom";
const SHOW_OPTIONS = ["due", "upcoming", "all"];
const DAY_MS = 86400000;

const TEXTS = {
  en: {
    card_name: "Chores",
    card_description: "Lists due chores with a button to complete each one.",
    complete: "Done",
    complete_label: "Done: {name}",
    confirm_text: "Mark “{name}” as completed?",
    cancel: "Cancel",
    overdue_one: "Overdue by 1 day",
    overdue_many: "Overdue by {days} days",
    overdue_today: "Overdue since today",
    today: "Due today",
    tomorrow: "Due tomorrow",
    in_days: "Due in {days} days",
    at_time: "{due}, {time}",
    no_date: "No due date",
    last_done_by: "Last done by {name}",
    unavailable: "Unavailable",
    empty_due: "No chores are due.",
    empty_upcoming: "No upcoming chores.",
    empty_all: "No chores found.",
    form_title: "Title",
    form_show: "Chores to show",
    form_owner: "Only chores of this person",
    form_show_notes: "Show notes",
    form_confirm: "Ask before completing",
    form_entities: "Only these chores (empty: all chores)",
    show_due: "Due today or overdue",
    show_upcoming: "Upcoming",
    show_all: "All",
  },
  de: {
    card_name: "Aufgaben",
    card_description:
      "Listet fällige Aufgaben mit einer Schaltfläche zum Erledigen auf.",
    complete: "Erledigt",
    complete_label: "Erledigt: {name}",
    confirm_text: "„{name}“ als erledigt markieren?",
    cancel: "Abbrechen",
    overdue_one: "Seit 1 Tag überfällig",
    overdue_many: "Seit {days} Tagen überfällig",
    overdue_today: "Seit heute überfällig",
    today: "Heute fällig",
    tomorrow: "Morgen fällig",
    in_days: "In {days} Tagen fällig",
    at_time: "{due}, {time}",
    no_date: "Kein Fälligkeitsdatum",
    last_done_by: "Zuletzt erledigt von {name}",
    unavailable: "Nicht verfügbar",
    empty_due: "Keine Aufgaben fällig.",
    empty_upcoming: "Keine anstehenden Aufgaben.",
    empty_all: "Keine Aufgaben gefunden.",
    form_title: "Titel",
    form_show: "Angezeigte Aufgaben",
    form_owner: "Nur Aufgaben dieser Person",
    form_show_notes: "Notizen anzeigen",
    form_confirm: "Vor dem Erledigen nachfragen",
    form_entities: "Nur diese Aufgaben (leer: alle Aufgaben)",
    show_due: "Heute fällig oder überfällig",
    show_upcoming: "Anstehend",
    show_all: "Alle",
  },
};

/** Return a text in the user's language, English if it is not translated. */
export function translate(language, key, values = {}) {
  const base = String(language || "en").toLowerCase().split("-")[0];
  const text = (Object.hasOwn(TEXTS, base) ? TEXTS[base] : TEXTS.en)[key];
  return text.replace(/\{(\w+)\}/g, (_, name) => String(values[name] ?? ""));
}

/** Return the date of `now` in a time zone as YYYY-MM-DD. */
export function todayIn(timeZone, now = new Date()) {
  const parts = {};
  for (const { type, value } of new Intl.DateTimeFormat("en-US", {
    timeZone: timeZone || undefined,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(now)) {
    parts[type] = value;
  }
  return `${parts.year}-${parts.month}-${parts.day}`;
}

/** Return the days from `today` until `date`, or null without a valid date. */
export function daysUntil(date, today) {
  const pattern = /^\d{4}-\d{2}-\d{2}/;
  const due = pattern.exec(date ?? "");
  const start = pattern.exec(today ?? "");
  if (!due || !start) return null;
  const days = (Date.parse(due[0]) - Date.parse(start[0])) / DAY_MS;
  return Number.isNaN(days) ? null : Math.round(days);
}

/** Format an HH:MM[:SS] time for the user, or return "" if there is none. */
export function formatTime(value, locale = {}) {
  const match = /^(\d{1,2}):(\d{2})/.exec(value ?? "");
  if (!match) return "";
  const options = { hour: "numeric", minute: "2-digit", timeZone: "UTC" };
  if (locale.time_format === "12") options.hour12 = true;
  if (locale.time_format === "24") options.hourCycle = "h23";
  return new Intl.DateTimeFormat(locale.language || "en", options).format(
    new Date(Date.UTC(2000, 0, 1, Number(match[1]), Number(match[2]))),
  );
}

/** Return when a chore is due, in words. */
export function dueText(chore, language, locale) {
  if (chore.unavailable) return translate(language, "unavailable");
  const { days } = chore;
  if (days === null) return translate(language, "no_date");
  if (days === -1) return translate(language, "overdue_one");
  if (days < 0) return translate(language, "overdue_many", { days: -days });
  let key = "in_days";
  if (days === 0) key = chore.overdue ? "overdue_today" : "today";
  if (days === 1) key = "tomorrow";
  const due = translate(language, key, { days });
  const time = formatTime(chore.dueTime, { language, ...locale });
  return time ? translate(language, "at_time", { due, time }) : due;
}

/** Check the card configuration and fill in the defaults. */
export function normalizeConfig(config) {
  if (!config || typeof config !== "object") {
    throw new Error("Invalid configuration");
  }
  const show = config.show ?? "due";
  if (!SHOW_OPTIONS.includes(show)) {
    throw new Error(`"show" must be one of: ${SHOW_OPTIONS.join(", ")}`);
  }
  const entities = config.entities ?? [];
  if (!Array.isArray(entities)) {
    throw new Error('"entities" must be a list of entity IDs');
  }
  return {
    title: config.title ?? "",
    show,
    owner: config.owner || null,
    showNotes: config.show_notes === true,
    confirm: config.confirm !== false,
    entities: entities
      .map((item) => (typeof item === "string" ? item : item?.entity))
      .filter(Boolean),
  };
}

/** Return the entity IDs of the chores the card may show. */
export function findChoreIds(entities, config) {
  if (config.entities.length) return [...new Set(config.entities)];
  // The integration also has a calendar entity, which is not a chore.
  return Object.keys(entities ?? {}).filter(
    (id) =>
      id.startsWith("sensor.") &&
      entities[id].platform === PLATFORM &&
      !entities[id].hidden,
  );
}

/** Return the chores to show, soonest first and those without a date last. */
export function selectChores(hass, config, ids, today) {
  const chores = [];
  for (const id of ids) {
    const state = hass.states[id];
    if (!state) continue;
    const attributes = state.attributes ?? {};
    const owners = [attributes.owners ?? []].flat();
    if (config.owner && !owners.includes(config.owner)) continue;

    const days = daysUntil(attributes.next_due_date, today);
    const isDue = days !== null && days <= 0;
    if (config.show === "due" && !isDue) continue;
    if (config.show === "upcoming" && !isDue) {
      if (days === null || attributes.upcoming === false) continue;
    }

    const completedById = attributes.last_completed_by;
    const completedBy = completedById
      ? String(
          hass.states[completedById]?.attributes?.friendly_name ??
            completedById,
        )
      : null;

    chores.push({
      id,
      name: String(attributes.friendly_name ?? id),
      icon: hass.entities?.[id]?.icon || attributes.icon || DEFAULT_ICON,
      days,
      dueTime: attributes.due_time ?? null,
      overdue: days !== null && (days < 0 || attributes.overdue === true),
      unavailable: state.state === "unavailable",
      completedBy,
      notes: config.showNotes ? String(attributes.notes ?? "").trim() : "",
    });
  }
  // A chore without a time is due by the end of the day.
  const time = (chore) => chore.dueTime ?? "24";
  return chores.sort(
    (a, b) =>
      (a.days ?? Infinity) - (b.days ?? Infinity) ||
      time(a).localeCompare(time(b)) ||
      a.name.localeCompare(b.name),
  );
}

const STYLES = `
  .title {
    margin: 0;
    padding: 16px 16px 0;
    color: var(--ha-card-header-color, var(--primary-text-color));
    font-size: var(--ha-card-header-font-size, 24px);
    font-weight: normal;
    line-height: 1.3;
  }
  ul { list-style: none; margin: 0; padding: 8px 0; }
  li { display: flex; align-items: center; gap: 8px; padding-right: 16px; }
  button { font: inherit; cursor: pointer; }
  button:focus-visible {
    outline: 2px solid var(--primary-color);
    outline-offset: 2px;
  }
  .info {
    flex: 1;
    min-width: 0;
    display: flex;
    align-items: center;
    gap: 16px;
    padding: 8px 0 8px 16px;
    border: 0;
    background: none;
    color: var(--primary-text-color);
    text-align: start;
  }
  .info:focus-visible { outline-offset: -2px; }
  ha-icon { flex: none; color: var(--state-icon-color, var(--primary-color)); }
  .overdue ha-icon, .overdue .due { color: var(--error-color); }
  .text { min-width: 0; overflow-wrap: anywhere; }
  .name, .due, .completed-by, .notes { display: block; }
  .due, .completed-by, .notes { color: var(--secondary-text-color); font-size: 0.875em; }
  .notes { white-space: pre-line; }
  .action {
    flex: none;
    min-height: 40px;
    padding: 0 16px;
    border: 1px solid var(--primary-color);
    border-radius: 20px;
    background: none;
    color: var(--primary-color);
  }
  .action.primary {
    background: var(--primary-color);
    color: var(--text-primary-color, #fff);
  }
  .action:disabled { opacity: 0.5; cursor: default; }
  .empty { margin: 0; padding: 16px; color: var(--secondary-text-color); }
  dialog {
    max-width: min(400px, 80vw);
    padding: 24px;
    border: 0;
    border-radius: var(--ha-card-border-radius, 12px);
    background: var(--card-background-color, #fff);
    color: var(--primary-text-color);
  }
  dialog::backdrop { background: rgba(0, 0, 0, 0.5); }
  dialog p { margin: 0 0 24px; overflow-wrap: anywhere; }
  .actions { display: flex; justify-content: flex-end; gap: 8px; }
`;

/** Create an element. Text is always set as text, never as HTML. */
function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function button(className, text, onClick) {
  const node = element("button", className, text);
  node.type = "button";
  node.addEventListener("click", onClick);
  return node;
}

/** Return the user's language where Home Assistant does not pass `hass`. */
function pageLanguage() {
  return (
    document.querySelector("home-assistant")?.hass?.language ||
    document.documentElement.lang ||
    navigator.language
  );
}

// Node.js has no HTMLElement; the tests only import the functions above.
class ChoreHelperCard extends (globalThis.HTMLElement ?? Object) {
  static getStubConfig() {
    return { show: "due" };
  }

  static getConfigForm() {
    const language = pageLanguage();
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        {
          name: "show",
          default: "due",
          selector: {
            select: {
              mode: "dropdown",
              options: SHOW_OPTIONS.map((value) => ({
                value,
                label: translate(language, `show_${value}`),
              })),
            },
          },
        },
        { name: "owner", selector: { entity: { filter: { domain: "person" } } } },
        { name: "show_notes", default: false, selector: { boolean: {} } },
        { name: "confirm", default: true, selector: { boolean: {} } },
        {
          name: "entities",
          selector: {
            entity: {
              multiple: true,
              filter: { integration: PLATFORM, domain: "sensor" },
            },
          },
        },
      ],
      computeLabel: (schema) => translate(language, `form_${schema.name}`),
    };
  }

  constructor() {
    super();
    this._busy = new Set();
    this._chores = [];
    this.attachShadow({ mode: "open" });
    this._card = element("ha-card");
    this.shadowRoot.append(element("style", "", STYLES), this._card);
  }

  setConfig(config) {
    this._config = normalizeConfig(config);
    this._ids = undefined;
    this._update();
  }

  set hass(hass) {
    const previous = this._hass;
    this._hass = hass;
    if (previous?.entities !== hass.entities) this._ids = undefined;
    const today = todayIn(hass.config?.time_zone);
    const unchanged =
      this._ids &&
      today === this._today &&
      previous.language === hass.language &&
      previous.locale === hass.locale &&
      this._ids.every((id) => previous.states[id] === hass.states[id]);
    this._today = today;
    if (!unchanged) this._update();
  }

  get hass() {
    return this._hass;
  }

  getCardSize() {
    return Math.max(1, this._chores.length) + (this._config?.title ? 1 : 0);
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  _t(key, values) {
    return translate(this._hass.language, key, values);
  }

  /** Work out what to show and draw it only if that has changed. */
  _update() {
    if (!this._config || !this._hass) return;
    this._ids ??= findChoreIds(this._hass.entities, this._config);
    this._chores = selectChores(
      this._hass,
      this._config,
      this._ids,
      this._today,
    ).map((chore) => ({
      ...chore,
      due: dueText(chore, this._hass.language, this._hass.locale),
      lastDoneBy: chore.completedBy
        ? this._t("last_done_by", { name: chore.completedBy })
        : "",
      busy: this._busy.has(chore.id),
    }));
    const drawn = JSON.stringify([
      this._hass.language,
      this._config,
      this._chores,
    ]);
    if (drawn === this._drawn) return;
    this._drawn = drawn;
    this._draw();
  }

  _draw() {
    const focused = this.shadowRoot.activeElement?.dataset;
    const focusKey = focused?.key;
    const content = [];
    if (this._config.title) {
      content.push(element("h1", "title", this._config.title));
    }
    if (this._chores.length) {
      const list = element("ul");
      list.append(...this._chores.map((chore) => this._row(chore)));
      content.push(list);
    } else {
      content.push(
        element("p", "empty", this._t(`empty_${this._config.show}`)),
      );
    }
    this._card.replaceChildren(...content);
    if (focusKey) {
      [...this._card.querySelectorAll("button")]
        .find((node) => node.dataset.key === focusKey)
        ?.focus();
    }
  }

  _row(chore) {
    const row = element("li", chore.overdue ? "overdue" : "");

    const info = button("info", undefined, () => this._showMoreInfo(chore.id));
    info.dataset.key = `info ${chore.id}`;
    const icon = element("ha-icon");
    icon.icon = chore.icon;
    icon.setAttribute("aria-hidden", "true");
    const text = element("span", "text");
    text.append(
      element("span", "name", chore.name),
      element("span", "due", chore.due),
    );
    if (chore.lastDoneBy) {
      text.append(element("span", "completed-by", chore.lastDoneBy));
    }
    if (chore.notes) text.append(element("span", "notes", chore.notes));
    info.append(icon, text);

    const complete = button("action", this._t("complete"), () =>
      this._config.confirm ? this._askToComplete(chore) : this._complete(chore),
    );
    complete.dataset.key = `complete ${chore.id}`;
    complete.setAttribute(
      "aria-label",
      this._t("complete_label", { name: chore.name }),
    );
    complete.disabled = chore.busy || chore.unavailable;

    row.append(info, complete);
    return row;
  }

  _showMoreInfo(entityId) {
    this.dispatchEvent(
      new CustomEvent("hass-more-info", {
        bubbles: true,
        composed: true,
        detail: { entityId },
      }),
    );
  }

  _askToComplete(chore) {
    // Outside the list, so that a state change does not close the question.
    const dialog = element("dialog");
    const question = this._t("confirm_text", { name: chore.name });
    dialog.setAttribute("aria-label", question);
    const actions = element("div", "actions");
    actions.append(
      button("action", this._t("cancel"), () => dialog.close()),
      button("action primary", this._t("complete"), () => {
        dialog.close();
        this._complete(chore);
      }),
    );
    dialog.append(element("p", "", question), actions);
    dialog.addEventListener("close", () => dialog.remove());
    this.shadowRoot.append(dialog);
    dialog.showModal();
  }

  async _complete({ id }) {
    if (this._busy.has(id)) return;
    this._busy.add(id);
    this._update();
    try {
      await this._hass.callService(PLATFORM, "complete", { entity_id: id });
      // Show the new due date now instead of at the next poll of the sensor.
      await this._hass.callService("homeassistant", "update_entity", {
        entity_id: id,
      });
    } catch (err) {
      // Home Assistant already shows the user a message.
      console.error(`${CARD_TYPE}: could not complete ${id}`, err);
    } finally {
      this._busy.delete(id);
      this._update();
    }
  }
}

if (globalThis.customElements && !customElements.get(CARD_TYPE)) {
  customElements.define(CARD_TYPE, ChoreHelperCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: CARD_TYPE,
    name: `Chore Helper: ${translate(pageLanguage(), "card_name")}`,
    description: translate(pageLanguage(), "card_description"),
    preview: true,
    documentationURL: "https://github.com/thomas41587/ha-chore-helper",
  });
}
