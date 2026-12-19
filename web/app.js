/* Dhoop front end: no framework, no build step, no CDN. */

const state = {
  cities: [],
  city: null,
  detail: null,
  work: "rider",
  sensitivity: "none",
};

const $ = (id) => document.getElementById(id);

const IST_OFFSET = "+05:30";

function asDate(isoHour) {
  return new Date(isoHour + ":00" + IST_OFFSET);
}

function hhmm(isoHour) {
  return isoHour.slice(11, 16);
}

function dayName(isoHour) {
  return asDate(isoHour).toLocaleDateString("en-IN", { weekday: "short", timeZone: "Asia/Kolkata" });
}

function verdictClass(v) {
  return v === "safe" || v === "caution" || v === "avoid" ? v : "loading";
}

async function getJSON(url, options) {
  const res = await fetch(url, options);
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status} ${text.slice(0, 120)}`);
  }
  return res.json();
}

/* ------------------------------------------------------------------ cities */

async function loadCities() {
  const data = await getJSON("/api/cities");
  state.cities = data.cities;
  const grid = $("city-grid");
  grid.innerHTML = "";
  for (const city of data.cities) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "city";
    btn.setAttribute("aria-pressed", String(city.slug === state.city));
    const verdict = city.current ? city.current.verdict : "none";
    const temp = city.current && city.current.temperature != null ? `${Math.round(city.current.temperature)}\u00B0` : "--";
    btn.innerHTML = `
      <div class="cname"><i class="dot ${verdict}"></i>${city.name}</div>
      <div class="cmeta">${temp} now &middot; ${city.avoid_hours_48h || 0} avoid</div>`;
    btn.addEventListener("click", () => selectCity(city.slug));
    grid.appendChild(btn);
  }
  $("stamp").textContent = `forecast updated ${new Date(data.generated_at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", day: "numeric", month: "short" })} IST`;
}

async function selectCity(slug) {
  state.city = slug;
  for (const btn of document.querySelectorAll(".city")) btn.setAttribute("aria-pressed", "false");
  await loadDetail();
  await loadCities();
}

/* ------------------------------------------------------------------- detail */

async function loadDetail() {
  if (!state.city) return;
  const detail = await getJSON(`/api/city/${state.city}?work=${state.work}&sensitivity=${state.sensitivity}`);
  state.detail = detail;
  renderNow(detail);
  renderStrip(detail.hours);
  renderAdvisory(detail);
}

function currentHour(hours) {
  const now = Date.now();
  let best = hours[0];
  let bestGap = Infinity;
  for (const row of hours) {
    const gap = Math.abs(asDate(row.time).getTime() - now);
    if (gap < bestGap) {
      bestGap = gap;
      best = row;
    }
  }
  return best;
}

function renderNow(detail) {
  const city = detail.city;
  $("city-name").textContent = city.name;
  $("city-state").textContent = city.state;

  const row = currentHour(detail.hours);
  const pill = $("verdict-pill");
  pill.textContent = row.verdict;
  pill.className = `verdict-pill ${verdictClass(row.verdict)}`;
  $("verdict-note").textContent = `at ${hhmm(row.time)}`;

  $("now-temp").textContent = row.temperature == null ? "--" : `${Math.round(row.temperature)}\u00B0C`;
  $("now-feels").textContent = row.apparent == null ? "feels like --" : `feels like ${Math.round(row.apparent)}\u00B0C`;
  $("now-wind").textContent = row.wind == null ? "wind --" : `wind ${Math.round(row.wind)} km/h`;
  $("now-reason").textContent = row.reason;
}

function renderStrip(hours) {
  const strip = $("strip");
  strip.innerHTML = "";
  const nowRow = currentHour(hours);
  let marked = false;

  for (const row of hours) {
    const bar = document.createElement("div");
    bar.className = `bar ${verdictClass(row.verdict)}`;
    const height = Math.max(16, Math.round(row.risk * 100));
    bar.style.height = `${height}%`;
    if (!marked && row === nowRow) {
      bar.classList.add("now");
      marked = true;
    }
    bar.addEventListener("mouseenter", (event) => showTip(event, row));
    bar.addEventListener("mousemove", (event) => moveTip(event));
    bar.addEventListener("mouseleave", hideTip);
    strip.appendChild(bar);
  }

  const labels = $("strip-labels");
  labels.innerHTML = "";
  for (const index of [0, 12, 24, 36, hours.length - 1]) {
    const row = hours[index];
    if (!row) continue;
    const span = document.createElement("span");
    span.textContent = `${dayName(row.time)} ${hhmm(row.time)}`;
    labels.appendChild(span);
  }

  const far = hours.filter((r) => r.confidence === "low").length;
  $("confidence-note").textContent =
    far > 0
      ? `${far} of these hours are more than 30 hours out; treat those bars as planning hints, not promises.`
      : "All of these hours are inside the high-confidence window.";
}

let tip = null;
function showTip(event, row) {
  hideTip();
  tip = document.createElement("div");
  tip.className = "tooltip";
  const conf = row.confidence ? ` \u00B7 ${row.confidence} confidence` : "";
  tip.innerHTML = `<b>${dayName(row.time)} ${hhmm(row.time)}</b><br>${row.verdict.toUpperCase()} (${row.risk.toFixed(2)})${conf}<br>${row.reason}`;
  document.body.appendChild(tip);
  moveTip(event);
}
function moveTip(event) {
  if (!tip) return;
  tip.style.left = `${Math.min(event.clientX + 14, window.innerWidth - 280)}px`;
  tip.style.top = `${event.clientY - 10}px`;
}
function hideTip() {
  if (tip) tip.remove();
  tip = null;
}

function renderAdvisory(detail) {
  const advisory = detail.advisory;
  $("advisory-text").textContent = advisory ? advisory.message : "No advisory published for this city yet.";
}

/* ------------------------------------------------------------------ planner */

async function runPlan(event) {
  event.preventDefault();
  const button = $("plan-btn");
  button.disabled = true;
  button.textContent = "Scoring...";
  try {
    const body = {
      city: state.city,
      start: $("start").value,
      end: $("end").value,
      work: $("work").value,
      sensitivity: $("sensitivity").value,
    };
    const result = await getJSON("/api/plan", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    });
    renderPlan(result);
  } catch (err) {
    $("plan-result").hidden = false;
    $("plan-result").innerHTML = `<p class="muted">Could not plan that shift: ${err.message}</p>`;
  } finally {
    button.disabled = false;
    button.textContent = "Plan my shift";
  }
}

function renderPlan(result) {
  const box = $("plan-result");
  box.hidden = false;

  const best = result.best_window
    ? `<div class="fact"><b>Best window</b>${result.best_window.label} &middot; ${result.best_window.verdict}</div>`
    : "";
  const worst = `<div class="fact"><b>Worst hour</b>${hhmm(result.worst.time)} &middot; ${result.worst.risk.toFixed(2)}</div>`;
  const avg = `<div class="fact"><b>Shift average</b>${result.average_risk.toFixed(2)}</div>`;
  const hours = `<div class="fact"><b>Hours flagged</b>${result.avoid_hours} avoid &middot; ${result.caution_hours} caution</div>`;

  const rows = result.hours
    .map(
      (row) => `
      <div class="shift-hour ${verdictClass(row.verdict)}">
        <span class="hr">${dayName(row.time)} ${hhmm(row.time)}</span>
        <span class="why">${row.reason}</span>
        <span class="conf">${row.verdict} &middot; ${row.confidence}</span>
      </div>`
    )
    .join("");

  box.innerHTML = `
    <p class="plan-summary">${result.summary}</p>
    <div class="plan-facts">${best}${worst}${avg}${hours}</div>
    <div class="shift-hours">${rows}</div>`;
}

/* ------------------------------------------------------------------ sandbox */

function relativeHumidity(tempC, dewC) {
  // Magnus formula: keeps the dew-point slider and the humidity the model sees
  // consistent with each other.
  const a = 17.625, b = 243.04;
  const rh = 100 * Math.exp((a * dewC) / (b + dewC) - (a * tempC) / (b + tempC));
  return Math.max(1, Math.min(100, rh));
}

function simPayload() {
  const temperature = Number($("s-temp").value);
  const dew_point = Number($("s-dew").value);
  const visibility = Number($("s-vis").value);
  return {
    temperature,
    dew_point,
    humidity: relativeHumidity(temperature, dew_point),
    wind: Number($("s-wind").value),
    visibility: visibility >= 10000 ? null : visibility,
    hour: Number($("s-hour").value),
    work: $("work").value,
    sensitivity: $("sensitivity").value,
  };
}

let simTimer = null;
function scheduleSim() {
  $("o-temp").textContent = $("s-temp").value;
  $("o-dew").textContent = $("s-dew").value;
  $("o-wind").textContent = $("s-wind").value;
  $("o-vis").textContent = Number($("s-vis").value) >= 10000 ? "10k+" : $("s-vis").value;
  $("o-hour").textContent = String($("s-hour").value).padStart(2, "0");
  clearTimeout(simTimer);
  simTimer = setTimeout(runSim, 120);
}

async function runSim() {
  try {
    const result = await getJSON("/api/simulate", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(simPayload()),
    });
    const pill = $("sim-pill");
    pill.textContent = result.verdict;
    pill.className = `verdict-pill ${verdictClass(result.verdict)}`;
    $("sim-score").textContent = `score ${result.risk.toFixed(2)}`;
    $("sim-reason").textContent = result.reason;
  } catch (err) {
    $("sim-reason").textContent = `Could not score that: ${err.message}`;
  }
}

function initSandbox() {
  for (const id of ["s-temp", "s-dew", "s-wind", "s-vis", "s-hour"]) {
    $(id).addEventListener("input", scheduleSim);
  }
  scheduleSim();
}

/* --------------------------------------------------------------------- init */

async function loadMeta() {
  const meta = await getJSON("/api/meta");
  const work = $("work");
  work.innerHTML = meta.work_types.map((w) => `<option value="${w.key}">${w.label}</option>`).join("");
  work.value = state.work;
  const sens = $("sensitivity");
  sens.innerHTML = meta.sensitivity.map((s) => `<option value="${s.key}">${s.label}</option>`).join("");
  sens.value = state.sensitivity;
}

async function init() {
  try {
    await loadMeta();
    const params = new URLSearchParams(window.location.search);
    state.city = params.get("city") || "delhi";
    await loadCities();
    await loadDetail();
    $("plan-form").addEventListener("submit", runPlan);
    initSandbox();
  } catch (err) {
    $("now-reason").textContent = `Could not load the forecast: ${err.message}`;
  }
}

init();
