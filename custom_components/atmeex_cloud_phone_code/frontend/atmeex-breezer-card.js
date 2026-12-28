class AtmeexBreezerCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._dragging = false;
    this._dragTemp = null;
    this._rendered = false;
  }

  setConfig(config) {
    this._config = {
      title: "Бризер",
      temp_entity: "number.brizer_temperatura",
      fan_speed_entity: "number.brizer_skorost",
      humidifier_entity: "number.brizer_moshchnost_uvlazhnitelia",
      power_entity: "switch.brizer_vkl_vykl",
      mode_select_entity: "select.brizer_rezhim_raboty",
      room_temp_entity: "sensor.brizer_temperatura_v_komnate",
      in_temp_entity: "sensor.brizer_temperatura_pritoka",
      humidity_entity: "sensor.brizer_vlazhnost",
      no_water_entity: "binary_sensor.brizer_net_vody",
      online_entity: "binary_sensor.brizer_v_seti",
      modes: [
        {
          key: "supply_mode",
          entity: "switch.brizer_pritochnaia_ventiliatsiia",
          label: "Приточная вентиляция",
          icon: "mdi:arrow-right",
        },
        {
          key: "recirculation",
          entity: "switch.brizer_retsirkuliatsiia",
          label: "Рециркуляция",
          icon: "mdi:autorenew",
        },
        {
          key: "mixed_mode",
          entity: "switch.brizer_smeshannyi_rezhim",
          label: "Смешанный режим",
          icon: "mdi:sync",
        },
        {
          key: "supply_valve",
          entity: "switch.brizer_pritochnyi_klapan",
          label: "Приточный клапан",
          icon: "mdi:weather-windy",
        },
      ],
      ...config,
    };
    this._rendered = false;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._rendered) {
      this._render();
    } else {
      this._update();
    }
  }

  static getStubConfig() {
    return { title: "Бризер" };
  }

  getCardSize() {
    return 8;
  }

  _st(entityId) {
    return this._hass?.states?.[entityId]?.state;
  }

  _num(entityId, fallback = 0) {
    const v = parseFloat(this._st(entityId));
    return Number.isFinite(v) ? v : fallback;
  }

  _formatTemp(val) {
    return val.toFixed(1).replace(".", ",");
  }

  _tempToAngle(temp) {
    const clamped = Math.max(10, Math.min(30, temp));
    return ((clamped - 10) / 20) * 360;
  }

  _polarToCartesian(cx, cy, r, angleDeg) {
    const rad = ((angleDeg - 90) * Math.PI) / 180;
    return { x: cx + r * Math.cos(rad), y: cy + r * Math.sin(rad) };
  }

  _arcPath(cx, cy, r, startDeg, endDeg) {
    if (endDeg - startDeg <= 0.1) return "";
    const sweep = Math.min(359.99, endDeg - startDeg);
    const start = this._polarToCartesian(cx, cy, r, startDeg);
    const end = this._polarToCartesian(cx, cy, r, startDeg + sweep);
    const largeArc = sweep > 180 ? 1 : 0;
    return `M ${start.x.toFixed(2)} ${start.y.toFixed(2)} A ${r} ${r} 0 ${largeArc} 1 ${end.x.toFixed(2)} ${end.y.toFixed(2)}`;
  }

  _callService(domain, service, data) {
    if (!this._hass) return;
    this._hass.callService(domain, service, data);
  }

  _setTemp(val) {
    const clamped = Math.max(10, Math.min(30, Math.round(val * 2) / 2));
    this._callService("number", "set_value", {
      entity_id: this._config.temp_entity,
      value: clamped,
    });
  }

  _pointerToTemp(clientX, clientY) {
    const svg = this.shadowRoot.getElementById("dial-svg");
    if (!svg) return 10;
    const rect = svg.getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    let deg = (Math.atan2(clientY - cy, clientX - cx) * 180) / Math.PI + 90;
    if (deg < 0) deg += 360;
    const raw = 10 + (deg / 360) * 20;
    return Math.max(10, Math.min(30, Math.round(raw * 2) / 2));
  }

  _render() {
    if (!this.shadowRoot) return;
    const modesHtml = this._config.modes
      .map(
        (m, idx) => `
        <button class="mode-btn" data-idx="${idx}" type="button">
          <ha-icon icon="${m.icon}"></ha-icon>
          <span class="mode-label">${m.label}</span>
        </button>`
      )
      .join("");

    this.shadowRoot.innerHTML = `
      <style>
        :host {
          display: block;
          font-family: var(--paper-font-body1_-_font-family, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif);
        }
        .wrap {
          max-width: 440px;
          margin: 0 auto;
          padding: 20px 18px 24px;
          background: var(--card-background-color, #fff);
          border-radius: 26px;
          box-shadow: var(--ha-card-box-shadow, 0 2px 12px rgba(0, 0, 0, 0.08));
          color: var(--primary-text-color, #222);
          box-sizing: border-box;
        }
        .header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 10px;
          margin-bottom: 12px;
        }
        .title-block {
          display: flex;
          flex-direction: column;
          gap: 2px;
        }
        .title {
          font-size: 20px;
          font-weight: 600;
          letter-spacing: -0.01em;
        }
        .meta {
          font-size: 12px;
          color: var(--secondary-text-color, #7a8592);
        }
        .status-pill {
          display: inline-flex;
          align-items: center;
          gap: 6px;
          padding: 5px 10px;
          border-radius: 999px;
          font-size: 12px;
          font-weight: 500;
          background: var(--secondary-background-color, #f1f4f7);
          color: var(--secondary-text-color, #66727f);
          white-space: nowrap;
        }
        .status-dot {
          width: 7px;
          height: 7px;
          border-radius: 50%;
          background: #9aa5b1;
        }
        .status-pill.online .status-dot {
          background: #38c99f;
        }
        .dial-wrap {
          position: relative;
          width: 248px;
          height: 248px;
          margin: 8px auto 20px;
          touch-action: none;
          user-select: none;
          -webkit-user-select: none;
        }
        #dial-svg {
          width: 248px;
          height: 248px;
          display: block;
          cursor: pointer;
        }
        .dial-track {
          fill: none;
          stroke: var(--divider-color, rgba(127, 140, 154, 0.2));
          stroke-width: 14;
        }
        .dial-arc {
          fill: none;
          stroke: #43d9ad;
          stroke-width: 14;
          stroke-linecap: round;
        }
        .dial-knob {
          fill: var(--card-background-color, #fff);
          stroke: var(--divider-color, rgba(127, 140, 154, 0.35));
          stroke-width: 2;
          filter: drop-shadow(0 2px 5px rgba(0, 0, 0, 0.2));
        }
        .dial-knob-dot {
          fill: #43d9ad;
        }
        .dial-center {
          position: absolute;
          inset: 0;
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          pointer-events: none;
        }
        .temp-row {
          display: flex;
          align-items: baseline;
          justify-content: center;
          gap: 1px;
        }
        .temp-val {
          font-size: 48px;
          font-weight: 700;
          line-height: 1;
          letter-spacing: -0.02em;
          color: var(--primary-text-color, #4c5a67);
          font-variant-numeric: tabular-nums;
        }
        .temp-val.off {
          color: var(--secondary-text-color, #7a8592);
        }
        .temp-unit {
          font-size: 18px;
          font-weight: 600;
          color: var(--secondary-text-color, #7a8592);
          margin-left: 1px;
        }
        .hum-row {
          margin-top: 8px;
          font-size: 15px;
          font-weight: 500;
          color: var(--secondary-text-color, #7a8592);
        }
        .step-row {
          display: flex;
          gap: 16px;
          margin-top: 10px;
          pointer-events: auto;
        }
        .step-btn {
          width: 30px;
          height: 30px;
          border-radius: 50%;
          border: 1px solid var(--divider-color, rgba(127, 140, 154, 0.25));
          background: var(--secondary-background-color, #f4f6f8);
          color: var(--primary-text-color, #333);
          font-size: 18px;
          line-height: 1;
          display: flex;
          align-items: center;
          justify-content: center;
          cursor: pointer;
          padding: 0;
        }
        .step-btn:active {
          transform: scale(0.94);
        }
        .section-title {
          font-size: 16px;
          font-weight: 600;
          margin: 4px 0 12px;
          color: var(--primary-text-color, #334150);
        }
        .modes-grid {
          display: grid;
          grid-template-columns: repeat(4, 1fr);
          gap: 9px;
          margin-bottom: 22px;
        }
        .mode-btn {
          height: 92px;
          box-sizing: border-box;
          border-radius: 16px;
          border: 2px solid transparent;
          background: var(--secondary-background-color, #f2f5f7);
          color: var(--secondary-text-color, #6f7c8a);
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          gap: 7px;
          padding: 10px 4px;
          cursor: pointer;
          transition: border-color 0.15s ease, background 0.15s ease, color 0.15s ease;
          font-family: inherit;
        }
        .mode-btn ha-icon {
          --mdc-icon-size: 26px;
          width: 26px;
          height: 26px;
          flex-shrink: 0;
        }
        .mode-label {
          font-size: 11px;
          line-height: 1.2;
          text-align: center;
          min-height: 26px;
          display: flex;
          align-items: center;
          justify-content: center;
        }
        .mode-btn.active {
          background: var(--card-background-color, #fff);
          border-color: var(--primary-text-color, #2b3540);
          color: var(--primary-text-color, #1e2730);
          font-weight: 600;
        }
        .mode-btn.standby-hint {
          background: var(--card-background-color, #fff);
          border-color: var(--divider-color, rgba(127, 140, 154, 0.55));
          color: var(--primary-text-color, #4a5662);
        }
        .slider-block {
          margin-bottom: 18px;
        }
        .slider-head {
          display: flex;
          align-items: center;
          justify-content: space-between;
          margin-bottom: 8px;
          font-size: 15px;
          font-weight: 600;
          color: var(--primary-text-color, #334150);
        }
        .slider-val {
          font-size: 15px;
          font-weight: 600;
          color: var(--secondary-text-color, #6f7c8a);
          display: inline-flex;
          align-items: center;
          gap: 4px;
        }
        .slider-val ha-icon {
          --mdc-icon-size: 18px;
          width: 18px;
          height: 18px;
        }
        input[type="range"] {
          -webkit-appearance: none;
          appearance: none;
          width: 100%;
          height: 6px;
          border-radius: 999px;
          background: var(--divider-color, rgba(127, 140, 154, 0.25));
          outline: none;
          cursor: pointer;
          margin: 8px 0;
        }
        input[type="range"]::-webkit-slider-thumb {
          -webkit-appearance: none;
          appearance: none;
          width: 24px;
          height: 24px;
          border-radius: 50%;
          background: var(--card-background-color, #fff);
          border: 2px solid #43d9ad;
          box-shadow: 0 2px 6px rgba(0, 0, 0, 0.18);
          cursor: pointer;
        }
        input[type="range"]::-moz-range-thumb {
          width: 24px;
          height: 24px;
          border-radius: 50%;
          background: var(--card-background-color, #fff);
          border: 2px solid #43d9ad;
          box-shadow: 0 2px 6px rgba(0, 0, 0, 0.18);
          cursor: pointer;
        }
        .no-water {
          text-align: center;
          color: #e53935;
          font-size: 15px;
          font-weight: 600;
          margin: 6px 0 0;
        }
        .no-water.hidden {
          display: none;
        }
        .power-card {
          margin-top: 18px;
          padding: 14px 18px;
          border-radius: 20px;
          background: var(--secondary-background-color, #f4f6f8);
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 12px;
          cursor: pointer;
        }
        .power-text {
          display: flex;
          flex-direction: column;
          gap: 2px;
        }
        .power-state {
          font-size: 15px;
          font-weight: 600;
          color: var(--primary-text-color, #222);
        }
        .power-sub {
          font-size: 12px;
          color: var(--secondary-text-color, #7a8592);
        }
        .toggle {
          position: relative;
          width: 60px;
          height: 34px;
          border-radius: 999px;
          background: rgba(127, 140, 154, 0.35);
          transition: background 0.2s ease;
          flex-shrink: 0;
        }
        .toggle.on {
          background: #5ce1b8;
        }
        .toggle-knob {
          position: absolute;
          top: 3px;
          left: 3px;
          width: 28px;
          height: 28px;
          border-radius: 50%;
          background: #fff;
          box-shadow: 0 2px 5px rgba(0, 0, 0, 0.2);
          transition: transform 0.2s ease;
        }
        .toggle.on .toggle-knob {
          transform: translateX(26px);
        }
      </style>

      <div class="wrap">
        <div class="header">
          <div class="title-block">
            <div class="title" id="card-title">${this._config.title}</div>
            <div class="meta" id="temps-meta"></div>
          </div>
          <div class="status-pill" id="status-pill">
            <span class="status-dot"></span>
            <span id="status-text">Оффлайн</span>
          </div>
        </div>

        <div class="dial-wrap">
          <svg id="dial-svg" viewBox="0 0 248 248">
            <circle class="dial-track" cx="124" cy="124" r="106"></circle>
            <path class="dial-arc" id="dial-arc" d=""></path>
            <circle class="dial-knob" id="dial-knob" cx="124" cy="18" r="12"></circle>
            <circle class="dial-knob-dot" id="dial-knob-dot" cx="124" cy="18" r="4"></circle>
          </svg>
          <div class="dial-center">
            <div class="temp-row">
              <span class="temp-val" id="temp-val">10,0</span>
              <span class="temp-unit">°C</span>
            </div>
            <div class="hum-row" id="hum-row">H% —</div>
            <div class="step-row">
              <button class="step-btn" id="btn-minus" type="button" aria-label="Меньше">−</button>
              <button class="step-btn" id="btn-plus" type="button" aria-label="Больше">+</button>
            </div>
          </div>
        </div>

        <div class="section-title">Режим работы</div>
        <div class="modes-grid">${modesHtml}</div>

        <div class="slider-block">
          <div class="slider-head">
            <span>Скорость вентилятора</span>
            <span class="slider-val" id="fan-val">1</span>
          </div>
          <input id="fan-slider" type="range" min="1" max="7" step="1" value="1" />
        </div>

        <div class="slider-block">
          <div class="slider-head">
            <span>Мощность увлажнителя</span>
            <span class="slider-val"><ha-icon icon="mdi:water-outline"></ha-icon><span id="hum-val">0</span></span>
          </div>
          <input id="hum-slider" type="range" min="0" max="3" step="1" value="0" />
          <div class="no-water hidden" id="no-water">Нет воды!</div>
        </div>

        <div class="power-card" id="power-card">
          <div class="power-text">
            <span class="power-state" id="power-state">Выключен</span>
            <span class="power-sub" id="power-sub">—</span>
          </div>
          <div class="toggle" id="power-toggle">
            <div class="toggle-knob"></div>
          </div>
        </div>
      </div>
    `;

    // Bind dial pointer drag
    const svg = this.shadowRoot.getElementById("dial-svg");
    const onMove = (e) => {
      if (!this._dragging) return;
      this._dragTemp = this._pointerToTemp(e.clientX, e.clientY);
      this._updateDial(this._dragTemp, this._st(this._config.power_entity) === "on");
    };
    const onUp = () => {
      if (!this._dragging) return;
      this._dragging = false;
      const t = this._dragTemp;
      this._dragTemp = null;
      if (t !== null) this._setTemp(t);
    };
    svg.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      svg.setPointerCapture?.(e.pointerId);
      this._dragging = true;
      this._dragTemp = this._pointerToTemp(e.clientX, e.clientY);
      this._updateDial(this._dragTemp, this._st(this._config.power_entity) === "on");
    });
    svg.addEventListener("pointermove", onMove);
    svg.addEventListener("pointerup", onUp);
    svg.addEventListener("pointercancel", onUp);

    // Step buttons
    this.shadowRoot.getElementById("btn-minus").addEventListener("click", () => {
      const cur = this._num(this._config.temp_entity, 10);
      this._setTemp(Math.max(10, cur - 0.5));
    });
    this.shadowRoot.getElementById("btn-plus").addEventListener("click", () => {
      const cur = this._num(this._config.temp_entity, 10);
      this._setTemp(Math.min(30, cur + 0.5));
    });

    // Mode buttons
    this.shadowRoot.querySelectorAll(".mode-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.dataset.idx);
        const mode = this._config.modes[idx];
        const isOn = this._st(mode.entity) === "on";
        if (mode.key === "supply_valve" && isOn) {
          this._callService("switch", "turn_off", { entity_id: mode.entity });
        } else {
          this._callService("switch", "turn_on", { entity_id: mode.entity });
        }
      });
    });

    // Sliders
    const fanSlider = this.shadowRoot.getElementById("fan-slider");
    const fanVal = this.shadowRoot.getElementById("fan-val");
    fanSlider.addEventListener("input", () => {
      fanVal.textContent = fanSlider.value;
    });
    fanSlider.addEventListener("change", () => {
      this._callService("number", "set_value", {
        entity_id: this._config.fan_speed_entity,
        value: Number(fanSlider.value),
      });
    });

    const humSlider = this.shadowRoot.getElementById("hum-slider");
    const humVal = this.shadowRoot.getElementById("hum-val");
    humSlider.addEventListener("input", () => {
      humVal.textContent = humSlider.value;
    });
    humSlider.addEventListener("change", () => {
      this._callService("number", "set_value", {
        entity_id: this._config.humidifier_entity,
        value: Number(humSlider.value),
      });
    });

    // Bottom power toggle
    this.shadowRoot.getElementById("power-card").addEventListener("click", () => {
      this._callService("switch", "toggle", {
        entity_id: this._config.power_entity,
      });
    });

    this._rendered = true;
    this._update();
  }

  _updateDial(temp, isOn) {
    const clamped = Math.max(10, Math.min(30, temp));
    const angle = this._tempToAngle(clamped);
    const knobPos = this._polarToCartesian(124, 124, 106, angle);
    const knob = this.shadowRoot.getElementById("dial-knob");
    const dot = this.shadowRoot.getElementById("dial-knob-dot");
    const arc = this.shadowRoot.getElementById("dial-arc");
    const valEl = this.shadowRoot.getElementById("temp-val");

    knob.setAttribute("cx", knobPos.x.toFixed(2));
    knob.setAttribute("cy", knobPos.y.toFixed(2));
    dot.setAttribute("cx", knobPos.x.toFixed(2));
    dot.setAttribute("cy", knobPos.y.toFixed(2));
    arc.setAttribute("d", angle > 0.5 ? this._arcPath(124, 124, 106, 0, angle) : "");
    arc.style.opacity = isOn ? "1" : "0.4";
    dot.style.opacity = isOn ? "1" : "0.45";
    valEl.textContent = this._formatTemp(clamped);
    valEl.classList.toggle("off", !isOn);
  }

  _update() {
    if (!this._hass || !this._rendered) return;

    const powerOn = this._st(this._config.power_entity) === "on";
    const modeLabel = this._st(this._config.mode_select_entity) || "—";
    const online = this._st(this._config.online_entity) === "on";
    const noWater = this._st(this._config.no_water_entity) === "on";
    const roomTemp = this._st(this._config.room_temp_entity);
    const inTemp = this._st(this._config.in_temp_entity);
    const hum = this._st(this._config.humidity_entity);

    // Header
    const pill = this.shadowRoot.getElementById("status-pill");
    const stText = this.shadowRoot.getElementById("status-text");
    pill.classList.toggle("online", online);
    stText.textContent = online ? "В сети" : "Оффлайн";

    const metaParts = [];
    if (roomTemp && roomTemp !== "unknown" && roomTemp !== "unavailable") {
      metaParts.push(`Комната ${roomTemp.replace(".", ",")}°`);
    }
    if (inTemp && inTemp !== "unknown" && inTemp !== "unavailable") {
      metaParts.push(`Приток ${inTemp.replace(".", ",")}°`);
    }
    this.shadowRoot.getElementById("temps-meta").textContent = metaParts.join(" · ");

    // Dial (if target temp is unknown/-1000, show 10,0°C just like the mobile app)
    if (!this._dragging) {
      const targetTemp = this._num(this._config.temp_entity, 10);
      this._updateDial(targetTemp, powerOn);
    }

    const humDisplay = hum && hum !== "unknown" && hum !== "unavailable"
      ? Math.round(parseFloat(hum))
      : "—";
    this.shadowRoot.getElementById("hum-row").textContent = `H% ${humDisplay}`;

    // Mode buttons
    this.shadowRoot.querySelectorAll(".mode-btn").forEach((btn) => {
      const idx = Number(btn.dataset.idx);
      const m = this._config.modes[idx];
      const active = this._st(m.entity) === "on";
      const standbyRecirc = !powerOn && modeLabel === "Выкл" && m.key === "recirculation";
      btn.classList.toggle("active", active);
      btn.classList.toggle("standby-hint", standbyRecirc && !active);
    });

    // Sliders
    const fanSlider = this.shadowRoot.getElementById("fan-slider");
    const fanSpeed = Math.round(this._num(this._config.fan_speed_entity, 1));
    if (this.shadowRoot.activeElement !== fanSlider) {
      fanSlider.value = String(fanSpeed);
      this.shadowRoot.getElementById("fan-val").textContent = String(fanSpeed);
    }

    const humSlider = this.shadowRoot.getElementById("hum-slider");
    const humLevel = Math.round(this._num(this._config.humidifier_entity, 0));
    if (this.shadowRoot.activeElement !== humSlider) {
      humSlider.value = String(humLevel);
      this.shadowRoot.getElementById("hum-val").textContent = String(humLevel);
    }

    this.shadowRoot.getElementById("no-water").classList.toggle("hidden", !noWater);

    // Bottom power toggle
    this.shadowRoot.getElementById("power-toggle").classList.toggle("on", powerOn);
    this.shadowRoot.getElementById("power-state").textContent = powerOn ? "Включён" : "Выключен";
    this.shadowRoot.getElementById("power-sub").textContent = modeLabel;
  }
}

if (!customElements.get("atmeex-breezer-card")) {
  customElements.define("atmeex-breezer-card", AtmeexBreezerCard);
}

window.customCards = window.customCards || [];
window.customCards.push({
  type: "atmeex-breezer-card",
  name: "Atmeex Breezer Card",
  description: "Кастомная карточка бризера Atmeex в стиле мобильного приложения.",
});
