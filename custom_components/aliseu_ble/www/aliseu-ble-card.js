/**
 * Aliseu BLE Custom Lovelace Card
 * Bundled and auto-registered by the aliseu_ble Home Assistant integration.
 */

const CARD_VERSION = "1.2.0";
const REVERSE_COOLDOWN_SECONDS = 4;

const LABELS = {
  pt: {
    title: "Aliseu BLE",
    subtitle: "Controle Bluetooth Local",
    light: "Luz",
    fan: "Ventilador",
    speed: "Velocidade",
    reverse: "Reversão",
    timer: "Timer",
    sending: "Enviando comando...",
    sent: "Comando enviado",
    cooldown: (s) => `Aguarde ${s}s`,
    unconfigured: "Selecione um ventilador Aliseu BLE nas configurações do card.",
    editorDevice: "Ventilador Aliseu BLE",
    editorDeviceAuto: "Selecionar automaticamente",
    editorTitle: "Título (opcional)",
    editorLayout: "Layout",
    editorLayoutRemote: "Controle Remoto",
    editorLayoutCompact: "Compacto (1 linha)",
    editorShowHeader: "Mostrar cabeçalho",
  },
  en: {
    title: "Aliseu BLE",
    subtitle: "Local Bluetooth Control",
    light: "Light",
    fan: "Fan",
    speed: "Speed",
    reverse: "Reverse",
    timer: "Timer",
    sending: "Sending command...",
    sent: "Command sent",
    cooldown: (s) => `Wait ${s}s`,
    unconfigured: "Select an Aliseu BLE fan in the card settings.",
    editorDevice: "Aliseu BLE Fan",
    editorDeviceAuto: "Select automatically",
    editorTitle: "Title (optional)",
    editorLayout: "Layout",
    editorLayoutRemote: "Remote Control",
    editorLayoutCompact: "Compact (single row)",
    editorShowHeader: "Show header",
  },
};

function getLocale(hass) {
  const lang = hass?.locale?.language || hass?.language || "pt";
  return lang.toLowerCase().startsWith("pt") ? LABELS.pt : LABELS.en;
}

function getAliseuDevices(hass) {
  if (!hass?.devices || !hass?.entities) return [];
  const deviceIdsWithAliseu = new Set();

  for (const entity of Object.values(hass.entities)) {
    if (entity.platform === "aliseu_ble" && entity.device_id) {
      deviceIdsWithAliseu.add(entity.device_id);
    }
  }

  return Array.from(deviceIdsWithAliseu)
    .map((id) => {
      const dev = hass.devices[id];
      return {
        id,
        name: dev?.name_by_user || dev?.name || "Aliseu BLE",
      };
    })
    .sort((a, b) => a.name.localeCompare(b.name));
}

function resolveEntities(hass, config) {
  const resolved = {
    light: config.light_entity || null,
    fan: config.fan_entity || null,
    speed: config.speed_entity || null,
    reverse: config.reverse_entity || null,
    timer: config.timer_entity || null,
    deviceName: null,
  };

  if (!hass?.entities) return resolved;

  let targetDeviceId = config.device_id || null;
  if (!targetDeviceId && !resolved.light && !resolved.fan && !resolved.speed && !resolved.reverse && !resolved.timer) {
    const devices = getAliseuDevices(hass);
    if (devices.length > 0) {
      targetDeviceId = devices[0].id;
    }
  }

  if (targetDeviceId) {
    const dev = hass.devices?.[targetDeviceId];
    resolved.deviceName = dev?.name_by_user || dev?.name || null;

    for (const [entityId, entry] of Object.entries(hass.entities)) {
      if (entry.device_id !== targetDeviceId || entry.platform !== "aliseu_ble") continue;
      const key = entry.translation_key || "";
      if (key === "light" && !resolved.light) resolved.light = entityId;
      else if (key === "fan" && !resolved.fan) resolved.fan = entityId;
      else if (key === "speed" && !resolved.speed) resolved.speed = entityId;
      else if (key === "reverse" && !resolved.reverse) resolved.reverse = entityId;
      else if (key === "timer" && !resolved.timer) resolved.timer = entityId;
    }

    // Fallback matching by entity_id suffix if translation_key isn't populated
    for (const [entityId, entry] of Object.entries(hass.entities)) {
      if (entry.device_id !== targetDeviceId || entry.platform !== "aliseu_ble") continue;
      if (!resolved.light && /_(luz|light)$/.test(entityId)) resolved.light = entityId;
      else if (!resolved.fan && /_(ventilador|fan)$/.test(entityId)) resolved.fan = entityId;
      else if (!resolved.speed && /_(velocidade|speed)$/.test(entityId)) resolved.speed = entityId;
      else if (!resolved.reverse && /_(reversao|reverse)$/.test(entityId)) resolved.reverse = entityId;
      else if (!resolved.timer && /_timer$/.test(entityId)) resolved.timer = entityId;
    }
  }

  return resolved;
}

class AliseuBleCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._busyKey = null;
    this._feedback = null;
    this._feedbackTimer = null;
    this._reverseCooldown = 0;
    this._cooldownInterval = null;
  }

  static getConfigElement() {
    return document.createElement("aliseu-ble-card-editor");
  }

  static getStubConfig(hass) {
    const devices = getAliseuDevices(hass);
    return {
      device_id: devices[0]?.id || "",
      layout: "remote",
      show_header: true,
    };
  }

  setConfig(config) {
    this._config = {
      layout: "remote",
      show_header: true,
      ...config,
    };
    this._render();
  }

  set hass(hass) {
    const hadHass = Boolean(this._hass);
    this._hass = hass;
    if (!hadHass || !this.shadowRoot.innerHTML) {
      this._render();
    } else {
      this._updateAvailability();
    }
  }

  disconnectedCallback() {
    if (this._cooldownInterval) {
      clearInterval(this._cooldownInterval);
      this._cooldownInterval = null;
    }
    if (this._feedbackTimer) {
      clearTimeout(this._feedbackTimer);
      this._feedbackTimer = null;
    }
  }

  getCardSize() {
    return this._config.layout === "compact" ? 2 : 4;
  }

  getGridOptions() {
    if (this._config.layout === "compact") {
      return {
        columns: 12,
        min_columns: 6,
        rows: 2,
        min_rows: 1,
      };
    }
    return {
      columns: 12,
      min_columns: 6,
      rows: 4,
      min_rows: 3,
    };
  }

  _setFeedback(text, isError = false, duration = 2200) {
    this._feedback = { text, isError };
    if (this._feedbackTimer) clearTimeout(this._feedbackTimer);
    this._render();
    if (duration > 0) {
      this._feedbackTimer = setTimeout(() => {
        this._feedback = null;
        this._render();
      }, duration);
    }
  }

  _startReverseCooldown() {
    this._reverseCooldown = REVERSE_COOLDOWN_SECONDS;
    if (this._cooldownInterval) clearInterval(this._cooldownInterval);
    this._cooldownInterval = setInterval(() => {
      this._reverseCooldown -= 1;
      if (this._reverseCooldown <= 0) {
        this._reverseCooldown = 0;
        clearInterval(this._cooldownInterval);
        this._cooldownInterval = null;
      }
      this._render();
    }, 1000);
  }

  async _handlePress(key, entityId) {
    if (!this._hass || !entityId || this._busyKey) return;
    if (key === "reverse" && this._reverseCooldown > 0) return;

    const t = getLocale(this._hass);
    this._busyKey = key;
    this._render();

    try {
      await this._hass.callService("button", "press", { entity_id: entityId });
      if (key === "reverse") {
        this._startReverseCooldown();
      }
      this._setFeedback(`${t[key]}: ${t.sent}`, false, 1800);
    } catch (err) {
      const msg = err?.message || String(err);
      this._setFeedback(msg, true, 4000);
    } finally {
      this._busyKey = null;
      this._render();
    }
  }

  _updateAvailability() {
    if (!this._hass || !this.shadowRoot) return;
    const entities = resolveEntities(this._hass, this._config);
    for (const key of ["light", "fan", "speed", "reverse", "timer"]) {
      const btn = this.shadowRoot.querySelector(`button[data-key="${key}"]`);
      if (!btn) continue;
      const entityId = entities[key];
      const stateObj = entityId ? this._hass.states?.[entityId] : null;
      const unavailable = !entityId || stateObj?.state === "unavailable";
      btn.disabled = unavailable || Boolean(this._busyKey) || (key === "reverse" && this._reverseCooldown > 0);
    }
  }

  _render() {
    if (!this.shadowRoot) return;
    const t = getLocale(this._hass);
    const entities = resolveEntities(this._hass, this._config);
    const hasAnyEntity = Boolean(
      entities.light || entities.fan || entities.speed || entities.reverse || entities.timer
    );
    const title = this._config.title || entities.deviceName || t.title;
    const isCompact = this._config.layout === "compact";
    const showHeader = this._config.show_header !== false;

    const buttons = [
      { key: "light", label: t.light, icon: "mdi:ceiling-fan-light", accent: "light", entity: entities.light },
      { key: "fan", label: t.fan, icon: "mdi:ceiling-fan", accent: "fan", entity: entities.fan },
      { key: "speed", label: t.speed, icon: "mdi:fan-speed-2", accent: "secondary", entity: entities.speed },
      {
        key: "reverse",
        label: this._reverseCooldown > 0 ? t.cooldown(this._reverseCooldown) : t.reverse,
        icon: "mdi:rotate-3d-variant",
        accent: "secondary",
        entity: entities.reverse,
      },
      { key: "timer", label: t.timer, icon: "mdi:timer-outline", accent: "secondary", entity: entities.timer },
    ];

    const renderButton = (b, primary = false) => {
      const stateObj = b.entity ? this._hass?.states?.[b.entity] : null;
      const unavailable = !b.entity || stateObj?.state === "unavailable";
      const isBusy = this._busyKey === b.key;
      const isCooling = b.key === "reverse" && this._reverseCooldown > 0;
      const disabled = unavailable || Boolean(this._busyKey) || isCooling;

      return `
        <button
          class="ctrl-btn ${primary ? "primary" : "secondary"} accent-${b.accent} ${isBusy ? "busy" : ""} ${isCooling ? "cooling" : ""}"
          data-key="${b.key}"
          data-entity="${b.entity || ""}"
          ${disabled ? "disabled" : ""}
          title="${b.label}"
        >
          <span class="icon-wrap">
            <ha-icon icon="${b.icon}"></ha-icon>
          </span>
          <span class="btn-label">${b.label}</span>
        </button>
      `;
    };

    this.shadowRoot.innerHTML = `
      <style>
        :host {
          display: block;
          --aliseu-blue: #0284c7;
          --aliseu-cyan: #38bdf8;
          --aliseu-amber: #f59e0b;
          --aliseu-surface: var(--secondary-background-color, rgba(127, 127, 127, 0.1));
          --aliseu-border: var(--divider-color, rgba(127, 127, 127, 0.2));
        }

        ha-card {
          overflow: hidden;
          padding: ${isCompact ? "12px 14px" : "16px"};
          box-sizing: border-box;
        }

        .header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 12px;
          margin-bottom: ${isCompact ? "10px" : "14px"};
        }

        .header-left {
          display: flex;
          align-items: center;
          gap: 10px;
          min-width: 0;
        }

        .brand-badge {
          width: 38px;
          height: 38px;
          border-radius: 12px;
          background: linear-gradient(135deg, rgba(2, 132, 199, 0.2), rgba(56, 189, 248, 0.12));
          border: 1px solid rgba(56, 189, 248, 0.28);
          display: flex;
          align-items: center;
          justify-content: center;
          color: var(--aliseu-cyan);
          flex-shrink: 0;
        }

        .brand-badge ha-icon {
          --mdc-icon-size: 22px;
        }

        .brand-badge.spinning ha-icon {
          animation: spin 1s linear infinite;
        }

        @keyframes spin {
          from { transform: rotate(0deg); }
          to { transform: rotate(360deg); }
        }

        .titles {
          min-width: 0;
        }

        .title {
          font-size: 1rem;
          font-weight: 600;
          color: var(--primary-text-color);
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
          line-height: 1.25;
        }

        .subtitle {
          font-size: 0.76rem;
          color: var(--secondary-text-color);
          display: flex;
          align-items: center;
          gap: 4px;
          margin-top: 2px;
        }

        .ble-pill {
          display: inline-flex;
          align-items: center;
          gap: 4px;
          font-size: 0.72rem;
          font-weight: 600;
          padding: 4px 8px;
          border-radius: 999px;
          background: rgba(2, 132, 199, 0.14);
          color: var(--aliseu-blue);
          flex-shrink: 0;
        }

        .ble-pill ha-icon {
          --mdc-icon-size: 14px;
        }

        .primary-row {
          display: grid;
          grid-template-columns: repeat(2, minmax(0, 1fr));
          gap: 10px;
          margin-bottom: 10px;
        }

        .secondary-row {
          display: grid;
          grid-template-columns: repeat(3, minmax(0, 1fr));
          gap: 10px;
        }

        .compact-row {
          display: grid;
          grid-template-columns: repeat(5, minmax(0, 1fr));
          gap: 8px;
        }

        .ctrl-btn {
          appearance: none;
          border: 1px solid var(--aliseu-border);
          background: var(--aliseu-surface);
          color: var(--primary-text-color);
          border-radius: 14px;
          cursor: pointer;
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          gap: 6px;
          padding: 12px 8px;
          font-family: inherit;
          transition: transform 0.12s ease, background 0.18s ease, border-color 0.18s ease, opacity 0.18s ease;
          -webkit-tap-highlight-color: transparent;
        }

        .ctrl-btn.primary {
          flex-direction: row;
          gap: 10px;
          padding: 15px 14px;
        }

        .compact-row .ctrl-btn {
          padding: 10px 4px;
          border-radius: 12px;
          gap: 4px;
        }

        .ctrl-btn:hover:not(:disabled) {
          border-color: rgba(56, 189, 248, 0.55);
          background: rgba(56, 189, 248, 0.12);
        }

        .ctrl-btn.accent-light:hover:not(:disabled) {
          border-color: rgba(245, 158, 11, 0.55);
          background: rgba(245, 158, 11, 0.14);
        }

        .ctrl-btn:active:not(:disabled) {
          transform: scale(0.96);
        }

        .ctrl-btn:disabled {
          opacity: 0.45;
          cursor: not-allowed;
        }

        .ctrl-btn.busy {
          border-color: var(--aliseu-cyan);
          background: rgba(56, 189, 248, 0.18);
        }

        .ctrl-btn.cooling {
          border-color: rgba(245, 158, 11, 0.5);
        }

        .icon-wrap {
          width: 36px;
          height: 36px;
          border-radius: 10px;
          display: flex;
          align-items: center;
          justify-content: center;
          background: rgba(56, 189, 248, 0.14);
          color: var(--aliseu-blue);
          flex-shrink: 0;
        }

        .accent-light .icon-wrap {
          background: rgba(245, 158, 11, 0.16);
          color: var(--aliseu-amber);
        }

        .accent-fan .icon-wrap {
          background: rgba(2, 132, 199, 0.18);
          color: var(--aliseu-blue);
        }

        .compact-row .icon-wrap {
          width: 32px;
          height: 32px;
        }

        .icon-wrap ha-icon {
          --mdc-icon-size: 20px;
        }

        .btn-label {
          font-size: ${isCompact ? "0.72rem" : "0.84rem"};
          font-weight: 600;
          line-height: 1.15;
          text-align: center;
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
          max-width: 100%;
        }

        .ctrl-btn.primary .btn-label {
          font-size: 0.94rem;
        }

        .feedback {
          margin-top: 10px;
          padding: 7px 10px;
          border-radius: 10px;
          font-size: 0.78rem;
          font-weight: 500;
          background: rgba(16, 185, 129, 0.14);
          color: #10b981;
          text-align: center;
        }

        .feedback.error {
          background: rgba(239, 68, 68, 0.14);
          color: #ef4444;
        }

        .empty {
          padding: 14px 8px;
          text-align: center;
          color: var(--secondary-text-color);
          font-size: 0.86rem;
        }
      </style>

      <ha-card>
        ${
          showHeader
            ? `
          <div class="header">
            <div class="header-left">
              <div class="brand-badge ${this._busyKey ? "spinning" : ""}">
                <ha-icon icon="mdi:ceiling-fan"></ha-icon>
              </div>
              <div class="titles">
                <div class="title">${title}</div>
                ${!isCompact ? `<div class="subtitle">${t.subtitle}</div>` : ""}
              </div>
            </div>
            <div class="ble-pill">
              <ha-icon icon="mdi:bluetooth"></ha-icon>
              <span>BLE</span>
            </div>
          </div>
        `
            : ""
        }

        ${
          !hasAnyEntity
            ? `<div class="empty">${t.unconfigured}</div>`
            : isCompact
              ? `<div class="compact-row">${buttons.map((b) => renderButton(b, false)).join("")}</div>`
              : `
                <div class="primary-row">
                  ${renderButton(buttons[0], true)}
                  ${renderButton(buttons[1], true)}
                </div>
                <div class="secondary-row">
                  ${renderButton(buttons[2], false)}
                  ${renderButton(buttons[3], false)}
                  ${renderButton(buttons[4], false)}
                </div>
              `
        }

        ${
          this._feedback
            ? `<div class="feedback ${this._feedback.isError ? "error" : ""}">${this._feedback.text}</div>`
            : ""
        }
      </ha-card>
    `;

    this.shadowRoot.querySelectorAll("button.ctrl-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._handlePress(btn.dataset.key, btn.dataset.entity);
      });
    });
  }
}

class AliseuBleCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
  }

  setConfig(config) {
    this._config = {
      layout: "remote",
      show_header: true,
      ...config,
    };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  _emitConfig(patch) {
    this._config = { ...this._config, ...patch };
    this.dispatchEvent(
      new CustomEvent("config-changed", {
        detail: { config: this._config },
        bubbles: true,
        composed: true,
      })
    );
  }

  _render() {
    if (!this.shadowRoot) return;
    const t = getLocale(this._hass);
    const devices = getAliseuDevices(this._hass);

    this.shadowRoot.innerHTML = `
      <style>
        .form {
          display: flex;
          flex-direction: column;
          gap: 14px;
          padding: 4px 0;
        }
        .field {
          display: flex;
          flex-direction: column;
          gap: 6px;
        }
        label {
          font-size: 0.85rem;
          font-weight: 600;
          color: var(--primary-text-color);
        }
        select, input[type="text"] {
          width: 100%;
          box-sizing: border-box;
          padding: 9px 10px;
          border-radius: 8px;
          border: 1px solid var(--divider-color, #444);
          background: var(--card-background-color, transparent);
          color: var(--primary-text-color);
          font-family: inherit;
          font-size: 0.92rem;
        }
        .checkbox-row {
          display: flex;
          align-items: center;
          gap: 8px;
        }
        .checkbox-row label {
          font-weight: 500;
          cursor: pointer;
        }
      </style>
      <div class="form">
        <div class="field">
          <label for="device_id">${t.editorDevice}</label>
          <select id="device_id">
            <option value="">${t.editorDeviceAuto}</option>
            ${devices
              .map(
                (d) =>
                  `<option value="${d.id}" ${this._config.device_id === d.id ? "selected" : ""}>${d.name}</option>`
              )
              .join("")}
          </select>
        </div>

        <div class="field">
          <label for="title">${t.editorTitle}</label>
          <input id="title" type="text" value="${this._config.title || ""}" placeholder="${t.title}" />
        </div>

        <div class="field">
          <label for="layout">${t.editorLayout}</label>
          <select id="layout">
            <option value="remote" ${this._config.layout !== "compact" ? "selected" : ""}>${t.editorLayoutRemote}</option>
            <option value="compact" ${this._config.layout === "compact" ? "selected" : ""}>${t.editorLayoutCompact}</option>
          </select>
        </div>

        <div class="checkbox-row">
          <input id="show_header" type="checkbox" ${this._config.show_header !== false ? "checked" : ""} />
          <label for="show_header">${t.editorShowHeader}</label>
        </div>
      </div>
    `;

    this.shadowRoot.getElementById("device_id")?.addEventListener("change", (e) => {
      this._emitConfig({ device_id: e.target.value });
    });
    this.shadowRoot.getElementById("title")?.addEventListener("input", (e) => {
      this._emitConfig({ title: e.target.value });
    });
    this.shadowRoot.getElementById("layout")?.addEventListener("change", (e) => {
      this._emitConfig({ layout: e.target.value });
    });
    this.shadowRoot.getElementById("show_header")?.addEventListener("change", (e) => {
      this._emitConfig({ show_header: e.target.checked });
    });
  }
}

if (!customElements.get("aliseu-ble-card")) {
  customElements.define("aliseu-ble-card", AliseuBleCard);
}
if (!customElements.get("aliseu-ble-card-editor")) {
  customElements.define("aliseu-ble-card-editor", AliseuBleCardEditor);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((card) => card.type === "aliseu-ble-card")) {
  window.customCards.push({
    type: "aliseu-ble-card",
    name: "Aliseu BLE",
    description: "Controle local BLE para ventiladores de teto Aliseu (Luz, Ventilador, Velocidade, Reversão e Timer).",
    preview: true,
    documentationURL: "https://github.com/dmslabsbr/ha-aliseu-ble",
  });
}

console.info(
  `%c ALISEU-BLE-CARD %c v${CARD_VERSION} `,
  "color: white; background: #0284c7; font-weight: 700; padding: 2px 6px; border-radius: 4px 0 0 4px;",
  "color: #0284c7; background: #e0f2fe; font-weight: 700; padding: 2px 6px; border-radius: 0 4px 4px 0;"
);
