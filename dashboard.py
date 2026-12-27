"""
Interactive Real-Time Black-Scholes Options & Portfolio Dashboard (Frontend)
- Separate Call Strike (default +5% above S0) and Put Strike (default -5% below S0)
- Lazy Option Greeks: Greeks charts & stats are ONLY calculated/rendered when you open the Option Greeks tab!
- 60 FPS browser-side HTML5 Canvas rendering -> zero flicker, instant Play/Pause/Scrub.

Run from your project folder:
    streamlit run dashboard.py
"""

import json
import math
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from main import run_simulation


# ---------------------------------------------------------------------------
# Page Setup
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Black-Scholes Live Simulator",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
        .block-container {
            padding-top: 1.0rem;
            padding-bottom: 0.5rem;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Strategy Presets (Scales Automatically with S0, Call K & Put K)
# ---------------------------------------------------------------------------
def get_preset_legs(preset_name, S0, call_k, put_k):
    if preset_name == "Long Strangle (OTM)":
        return [
            {"Type": "Call", "Strike": float(call_k), "Quantity": 10},
            {"Type": "Put", "Strike": float(put_k), "Quantity": 10},
        ]
    if preset_name == "Long Straddle (ATM)":
        return [
            {"Type": "Call", "Strike": float(S0), "Quantity": 10},
            {"Type": "Put", "Strike": float(S0), "Quantity": 10},
        ]
    if preset_name == "Bull Call Spread":
        return [
            {"Type": "Call", "Strike": float(S0), "Quantity": 10},
            {"Type": "Call", "Strike": float(call_k), "Quantity": -10},
        ]
    if preset_name == "Protective Put":
        return [
            {"Type": "Call", "Strike": float(S0), "Quantity": 10},
            {"Type": "Put", "Strike": float(put_k), "Quantity": 10},
        ]
    if preset_name == "Short Strangle":
        return [
            {"Type": "Call", "Strike": float(call_k), "Quantity": -10},
            {"Type": "Put", "Strike": float(put_k), "Quantity": -10},
        ]
    return [
        {"Type": "Call", "Strike": float(call_k), "Quantity": 10},
        {"Type": "Put", "Strike": float(put_k), "Quantity": 10},
    ]


def clean_num(val):
    if val is None:
        return None
    try:
        f = float(val)
        return None if (math.isnan(f) or math.isinf(f)) else round(f, 5)
    except (TypeError, ValueError):
        return val


def build_payload(history_df, snapshots, S0, call_k, put_k, N, leg_strikes):
    history_records = [
        {k: clean_num(v) for k, v in row.items()}
        for row in history_df.to_dict(orient="records")
    ]
    snapshot_records = []
    for snap_df in snapshots:
        if snap_df is None or snap_df.empty:
            snapshot_records.append([])
        else:
            snapshot_records.append([
                {k: clean_num(v) for k, v in row.items()}
                for row in snap_df.to_dict(orient="records")
            ])

    return {
        "S0": float(S0),
        "callStrike": float(call_k),
        "putStrike": float(put_k),
        "N": int(N),
        "legStrikes": sorted(set(float(k) for k in leg_strikes)),
        "history": history_records,
        "snapshots": snapshot_records,
    }


# ---------------------------------------------------------------------------
# Sidebar Controls
# ---------------------------------------------------------------------------
st.title("📈 Black–Scholes Live Options Simulator")
st.caption("Real-time synthetic market (GBM) with separate Call/Put strikes, lazy-loaded Greeks, and live portfolio P&L.")

st.sidebar.header("1. Market & GBM Parameters")
S0 = st.sidebar.number_input("Initial Stock Price (S₀)", min_value=1.0, value=1000.0, step=50.0)

# Auto-scale default Call Strike (+5%) and Put Strike (-5%) whenever S0 changes
if st.session_state.get("last_S0") != S0:
    st.session_state.call_k_input = round(S0 * 1.05, 2)
    st.session_state.put_k_input = round(max(S0 * 0.95, 1.0), 2)
    st.session_state.last_S0 = S0

c_k1, c_k2 = st.sidebar.columns(2)
call_strike = c_k1.number_input("Call Strike (K_C)", min_value=1.0, step=10.0, key="call_k_input")
put_strike = c_k2.number_input("Put Strike (K_P)", min_value=1.0, step=10.0, key="put_k_input")

mu = st.sidebar.slider("Annual Drift (μ)", -0.30, 0.50, 0.08, 0.01)
sigma = st.sidebar.slider("Annual Volatility (σ)", 0.05, 1.00, 0.25, 0.01)
r = st.sidebar.slider("Risk-Free Rate (r)", 0.00, 0.15, 0.05, 0.005)
T = st.sidebar.slider("Time to Maturity (T, years)", 0.10, 2.00, 1.00, 0.05)
N = st.sidebar.slider("Simulation Steps (N days)", 30, 500, 252, 10)

use_seed = st.sidebar.checkbox("Lock Random Seed", value=False)
seed_val = int(st.sidebar.number_input("Seed", min_value=0, value=42, step=1)) if use_seed else None

st.sidebar.header("2. Option Portfolio")
preset = st.sidebar.selectbox(
    "Strategy Preset",
    ["Long Strangle (OTM)", "Long Straddle (ATM)", "Bull Call Spread", "Protective Put", "Short Strangle"],
)
st.sidebar.caption("Edit rows below (+Qty = Long, −Qty = Short).")

preset_key = (preset, S0, call_strike, put_strike)
if st.session_state.get("last_preset_key") != preset_key:
    st.session_state.base_legs_df = pd.DataFrame(get_preset_legs(preset, S0, call_strike, put_strike))
    st.session_state.last_preset_key = preset_key

edited_legs_df = st.sidebar.data_editor(
    st.session_state.base_legs_df,
    num_rows="dynamic",
    use_container_width=True,
    column_config={
        "Type": st.column_config.SelectboxColumn("Type", options=["Call", "Put"], required=True),
        "Strike": st.column_config.NumberColumn("Strike", min_value=1.0, step=10.0, required=True),
        "Quantity": st.column_config.NumberColumn("Qty", step=1, required=True),
    },
    key="legs_editor",
)
legs = edited_legs_df.dropna().to_dict(orient="records")

st.sidebar.header("3. Path & Export")
if st.sidebar.button("🎲 Generate New GBM Path", use_container_width=True, type="primary"):
    st.session_state.path_nonce = st.session_state.get("path_nonce", 0) + 1


# ---------------------------------------------------------------------------
# Run Backend (`main.py`) Only When Inputs Change
# ---------------------------------------------------------------------------
path_nonce = st.session_state.get("path_nonce", 0)
param_signature = (
    S0, mu, sigma, r, T, N, call_strike, put_strike, seed_val, path_nonce,
    tuple((leg["Type"], float(leg["Strike"]), float(leg["Quantity"])) for leg in legs),
)

if st.session_state.get("sim_signature") != param_signature:
    eff_seed = seed_val if (use_seed and path_nonce == 0) else None
    history_df, snapshots = run_simulation(
        S0, mu, sigma, r, T, N,
        call_strike=call_strike,
        put_strike=put_strike,
        legs=legs,
        seed=eff_seed,
    )
    st.session_state.sim_signature = param_signature
    st.session_state.history_df = history_df
    st.session_state.snapshots = snapshots

history_df = st.session_state.history_df
snapshots = st.session_state.snapshots

st.sidebar.download_button(
    label="⬇ Download Full CSV",
    data=history_df.to_csv(index=False).encode("utf-8"),
    file_name="simulation_results.csv",
    mime="text/csv",
    use_container_width=True,
)


# ---------------------------------------------------------------------------
# Ultra-Fast 60 FPS Client-Side Simulation Player (Lazy Tabs = Zero Lag)
# ---------------------------------------------------------------------------
leg_strikes = [float(leg["Strike"]) for leg in legs]
payload_json = json.dumps(build_payload(history_df, snapshots, S0, call_strike, put_strike, N, leg_strikes))

html_template = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  :root {
    --card: #161b26;
    --border: rgba(255, 255, 255, 0.10);
    --text: #f3f4f6;
    --muted: #9ca3af;
    --blue: #3b82f6;
    --green: #10b981;
    --red: #ef4444;
    --orange: #f97316;
    --purple: #8b5cf6;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: transparent;
    color: var(--text);
    overflow-x: hidden;
  }
  .controls {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 10px 14px;
    margin-bottom: 14px;
  }
  button {
    background: #232a3b;
    color: var(--text);
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 8px;
    padding: 7px 14px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    transition: background 0.12s ease;
  }
  button:hover { background: #2d364d; }
  button.primary { background: #e11d48; border-color: #f43f5e; min-width: 112px; }
  button.primary:hover { background: #be123c; }
  button.primary.playing { background: #2563eb; border-color: #3b82f6; }
  select.speed-select {
    background: #232a3b;
    color: var(--text);
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 8px;
    padding: 7px 10px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }
  .scrubber-wrap { display: flex; align-items: center; gap: 10px; flex: 1; min-width: 200px; }
  input[type="range"] { flex: 1; accent-color: #3b82f6; cursor: pointer; height: 6px; }
  .day-badge { font-size: 13px; font-weight: 700; color: #93c5fd; min-width: 92px; text-align: right; font-variant-numeric: tabular-nums; }

  .kpi-grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; margin-bottom: 14px; }
  .kpi-card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 12px 14px; }
  .kpi-label { font-size: 12px; color: var(--muted); font-weight: 600; margin-bottom: 4px; }
  .kpi-value { font-size: 24px; font-weight: 700; font-variant-numeric: tabular-nums; line-height: 1.2; }
  .kpi-delta { font-size: 12px; font-weight: 600; margin-top: 4px; font-variant-numeric: tabular-nums; }
  .pos { color: var(--green); }
  .neg { color: var(--red); }
  .neu { color: var(--muted); }

  .charts-row { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-bottom: 14px; }
  .chart-card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 12px 14px 10px; }
  .chart-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
  .chart-title { font-size: 14px; font-weight: 700; color: var(--text); }
  .legend { display: flex; gap: 12px; font-size: 11.5px; color: var(--muted); font-weight: 600; }
  .legend span { display: inline-flex; align-items: center; gap: 5px; }
  .dot { width: 9px; height: 9px; border-radius: 50%; display: inline-block; }

  canvas { width: 100%; height: 255px; display: block; }
  canvas.tall { height: 215px; }
  canvas.mini { height: 155px; }

  .tabs { display: flex; gap: 8px; margin-bottom: 12px; border-bottom: 1px solid var(--border); padding-bottom: 8px; }
  .tab-btn { background: transparent; border: none; color: var(--muted); padding: 6px 14px; border-radius: 8px; font-size: 13.5px; font-weight: 600; }
  .tab-btn.active { background: rgba(59, 130, 246, 0.16); color: #93c5fd; }
  .tab-panel { display: none; }
  .tab-panel.active { display: block; }

  .greeks-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin-top: 12px; }
  .mode-bar { display: flex; align-items: center; gap: 8px; margin: 10px 0 4px; }
  .mode-btn.active { background: #2563eb; border-color: #3b82f6; }

  table { width: 100%; border-collapse: collapse; font-size: 13px; margin-top: 8px; font-variant-numeric: tabular-nums; }
  th, td { text-align: right; padding: 9px 12px; border-bottom: 1px solid rgba(255,255,255,0.07); }
  th:first-child, td:first-child { text-align: left; }
  th { color: var(--muted); font-size: 12px; font-weight: 600; background: rgba(255,255,255,0.03); }
  .table-card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 12px 14px; margin-top: 14px; }
</style>
</head>
<body>
  <div class="controls">
    <button id="playBtn" class="primary">▶ Play Live</button>
    <button id="step1Btn">⏭ +1d</button>
    <button id="step10Btn">⏩ +10d</button>
    <button id="resetBtn">🔄 Reset</button>
    <select id="speedSelect" class="speed-select" title="Simulation Speed">
      <option value="6">Speed: 0.5x</option>
      <option value="15" selected>Speed: 1x</option>
      <option value="32">Speed: 2x</option>
      <option value="65">Speed: 4x</option>
    </select>
    <div class="scrubber-wrap">
      <input id="scrubber" type="range" min="0" max="100" value="0" />
      <div id="dayBadge" class="day-badge">Day 0 / 0</div>
    </div>
  </div>

  <div class="kpi-grid">
    <div class="kpi-card">
      <div class="kpi-label">Day / Time Left</div>
      <div id="kpiDay" class="kpi-value">Day 0</div>
      <div id="kpiTime" class="kpi-delta neu">1.000 yrs left</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Spot Stock (S)</div>
      <div id="kpiSpot" class="kpi-value">0.00</div>
      <div id="kpiSpotChg" class="kpi-delta neu">+0.00% vs S₀</div>
    </div>
    <div class="kpi-card">
      <div id="kpiCallLabel" class="kpi-label">Call</div>
      <div id="kpiCall" class="kpi-value">0.00</div>
      <div class="kpi-delta neu">European Call</div>
    </div>
    <div class="kpi-card">
      <div id="kpiPutLabel" class="kpi-label">Put</div>
      <div id="kpiPut" class="kpi-value">0.00</div>
      <div class="kpi-delta neu">European Put</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Portfolio Value</div>
      <div id="kpiPortVal" class="kpi-value">0.00</div>
      <div id="kpiPortPnl" class="kpi-delta neu">+0.00 (0.0%)</div>
    </div>
  </div>

  <div class="charts-row">
    <div class="chart-card">
      <div class="chart-header">
        <div class="chart-title">Synthetic Stock Price (GBM)</div>
        <div class="legend">
          <span><i class="dot" style="background:#3b82f6"></i>Spot (S)</span>
          <span><i class="dot" style="background:#10b981"></i>Call K</span>
          <span><i class="dot" style="background:#f97316"></i>Put K</span>
        </div>
      </div>
      <canvas id="stockCanvas"></canvas>
    </div>
    <div class="chart-card">
      <div class="chart-header">
        <div id="optChartTitle" class="chart-title">European Option Prices</div>
        <div class="legend">
          <span><i class="dot" style="background:#10b981"></i>Call</span>
          <span><i class="dot" style="background:#f97316"></i>Put</span>
        </div>
      </div>
      <canvas id="optCanvas"></canvas>
    </div>
  </div>

  <div class="tabs">
    <button class="tab-btn active" data-tab="portTab">💼 Portfolio &amp; Positions</button>
    <button class="tab-btn" data-tab="greeksTab">📐 Option Greeks (On-Demand)</button>
  </div>

  <div id="portTab" class="tab-panel active">
    <div class="charts-row">
      <div class="chart-card">
        <div class="chart-header">
          <div class="chart-title">Portfolio Value vs. Initial Cost</div>
          <div class="legend">
            <span><i class="dot" style="background:#8b5cf6"></i>Market Value</span>
            <span><i class="dot" style="background:#9ca3af"></i>Initial Cost</span>
          </div>
        </div>
        <canvas id="portValCanvas" class="tall"></canvas>
      </div>
      <div class="chart-card">
        <div class="chart-header">
          <div class="chart-title">Cumulative Portfolio P&amp;L</div>
          <div class="legend">
            <span><i class="dot" style="background:#10b981"></i>Profit</span>
            <span><i class="dot" style="background:#ef4444"></i>Loss</span>
          </div>
        </div>
        <canvas id="pnlCanvas" class="tall"></canvas>
      </div>
    </div>

    <div class="table-card">
      <div id="posTableTitle" class="chart-title">Active Positions — Day 0</div>
      <table>
        <thead>
          <tr>
            <th>Type</th><th>Strike</th><th>Quantity</th>
            <th>Purchase Price</th><th>Current Price</th>
            <th>Investment</th><th>Current Value</th><th>P&amp;L</th>
          </tr>
        </thead>
        <tbody id="posTableBody"></tbody>
      </table>
    </div>
  </div>

  <div id="greeksTab" class="tab-panel">
    <div class="kpi-grid">
      <div class="kpi-card"><div class="kpi-label">Net Portfolio Delta</div><div id="gDelta" class="kpi-value">0.0000</div></div>
      <div class="kpi-card"><div class="kpi-label">Net Portfolio Gamma</div><div id="gGamma" class="kpi-value">0.0000</div></div>
      <div class="kpi-card"><div class="kpi-label">Net Portfolio Theta</div><div id="gTheta" class="kpi-value">0.0000</div></div>
      <div class="kpi-card"><div class="kpi-label">Net Portfolio Vega</div><div id="gVega" class="kpi-value">0.0000</div></div>
      <div class="kpi-card"><div class="kpi-label">Net Portfolio Rho</div><div id="gRho" class="kpi-value">0.0000</div></div>
    </div>
    <div class="mode-bar">
      <button id="modeNetBtn" class="mode-btn active">Portfolio Net Greeks</button>
      <button id="modeRefBtn" class="mode-btn">Reference Option Greeks (Call vs Put)</button>
    </div>
    <div class="greeks-grid">
      <div class="chart-card"><div class="chart-title">Delta</div><canvas id="cDelta" class="mini"></canvas></div>
      <div class="chart-card"><div class="chart-title">Gamma</div><canvas id="cGamma" class="mini"></canvas></div>
      <div class="chart-card"><div class="chart-title">Theta</div><canvas id="cTheta" class="mini"></canvas></div>
      <div class="chart-card"><div class="chart-title">Vega</div><canvas id="cVega" class="mini"></canvas></div>
      <div class="chart-card"><div class="chart-title">Rho</div><canvas id="cRho" class="mini"></canvas></div>
    </div>
  </div>

<script>
const DATA = __PAYLOAD_JSON__;
const H = DATA.history;
const N = DATA.N;
const S0 = DATA.S0;
const KC = DATA.callStrike;
const KP = DATA.putStrike;

let currentStep = 0;
let exactStep = 0;
let isPlaying = false;
let lastTs = null;
let activeTab = "portTab";
let greekMode = "net";
let greekBounds = null;

const scrubber = document.getElementById("scrubber");
scrubber.max = N;
document.getElementById("kpiCallLabel").textContent = `Call (K=${KC})`;
document.getElementById("kpiPutLabel").textContent = `Put (K=${KP})`;
document.getElementById("optChartTitle").textContent = `Option Prices (Call K=${KC} | Put K=${KP})`;

function bounds(arr, extra = [], pad = 0.08) {
  let lo = Infinity, hi = -Infinity;
  for (const v of arr) { if (v !== null && v !== undefined) { if (v < lo) lo = v; if (v > hi) hi = v; } }
  for (const v of extra) { if (v !== null && v !== undefined) { if (v < lo) lo = v; if (v > hi) hi = v; } }
  if (!isFinite(lo) || !isFinite(hi)) return [-1, 1];
  const span = hi - lo;
  const p = span > 1e-6 ? span * pad : Math.max(Math.abs(hi) * 0.15, 0.5);
  return [lo - p, hi + p];
}

const B = {
  stock: bounds(H.map(d => d["Stock Price"]), [KC, KP, ...DATA.legStrikes]),
  opt: [0, Math.max(1, ...H.map(d => Math.max(d["Call Price"] || 0, d["Put Price"] || 0))) * 1.10],
  portVal: bounds([...H.map(d => d["Portfolio Value"]), ...H.map(d => d["Total Investment"])]),
  pnl: bounds(H.map(d => d["Portfolio P&L"]), [0]),
};

function ensureGreekBounds() {
  if (greekBounds !== null) return greekBounds;
  greekBounds = {
    netDelta: bounds(H.map(d => d["Net Delta"]), [0]),
    netGamma: bounds(H.map(d => d["Net Gamma"]), [0]),
    netTheta: bounds(H.map(d => d["Net Theta"]), [0]),
    netVega: bounds(H.map(d => d["Net Vega"]), [0]),
    netRho: bounds(H.map(d => d["Net Rho"]), [0]),
    refDelta: [-1.05, 1.05],
    refGamma: bounds([...H.map(d => d["Gamma Call"]), ...H.map(d => d["Gamma Put"])], [0]),
    refTheta: bounds([...H.map(d => d["Theta Call"]), ...H.map(d => d["Theta Put"])], [0]),
    refVega: bounds([...H.map(d => d["Vega Call"]), ...H.map(d => d["Vega Put"])], [0]),
    refRho: bounds([...H.map(d => d["Rho Call"]), ...H.map(d => d["Rho Put"])], [0]),
  };
  return greekBounds;
}

function drawLineChart(canvasId, seriesList, yRange, hLines = [], fillZero = false) {
  const canvas = document.getElementById(canvasId);
  if (!canvas || canvas.offsetWidth === 0) return;
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth;
  const h = canvas.clientHeight;
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);

  const padL = 52, padR = 12, padT = 10, padB = 24;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const [yMin, yMax] = yRange;

  const xPos = (step) => padL + (step / Math.max(N, 1)) * plotW;
  const yPos = (val) => padT + (1 - (val - yMin) / Math.max(yMax - yMin, 1e-9)) * plotH;

  ctx.strokeStyle = "rgba(255,255,255,0.08)";
  ctx.lineWidth = 1;
  ctx.fillStyle = "#9ca3af";
  ctx.font = "11px -apple-system, sans-serif";
  ctx.textAlign = "right";
  ctx.textBaseline = "middle";
  for (let i = 0; i <= 4; i++) {
    const v = yMin + (i / 4) * (yMax - yMin);
    const y = yPos(v);
    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(w - padR, y); ctx.stroke();
    ctx.fillText(Math.abs(v) >= 100 ? v.toFixed(0) : v.toFixed(2), padL - 6, y);
  }

  ctx.textAlign = "center";
  ctx.textBaseline = "top";
  for (let i = 0; i <= 5; i++) {
    const s = Math.round((i / 5) * N);
    ctx.fillText(String(s), xPos(s), h - padB + 6);
  }

  for (const hl of hLines) {
    if (hl.y < yMin || hl.y > yMax) continue;
    const y = yPos(hl.y);
    ctx.save();
    ctx.strokeStyle = hl.color;
    ctx.lineWidth = hl.width || 1.2;
    ctx.setLineDash(hl.dash || [5, 5]);
    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(w - padR, y); ctx.stroke();
    if (hl.label) {
      ctx.fillStyle = hl.color;
      ctx.textAlign = "left";
      ctx.textBaseline = "bottom";
      ctx.fillText(hl.label, padL + 6, y - 3);
    }
    ctx.restore();
  }

  for (const s of seriesList) {
    ctx.save();
    ctx.strokeStyle = s.color;
    ctx.lineWidth = s.width || 2.2;
    if (s.dash) ctx.setLineDash(s.dash);

    ctx.beginPath();
    let started = false, firstX = padL, lastX = padL, lastY = padT;
    for (let i = 0; i <= currentStep; i++) {
      const val = H[i][s.key];
      if (val === null || val === undefined) continue;
      const x = xPos(i);
      const y = yPos(val);
      if (!started) { ctx.moveTo(x, y); firstX = x; started = true; }
      else { ctx.lineTo(x, y); }
      lastX = x; lastY = y;
    }
    ctx.stroke();

    if (started && (s.fill || fillZero)) {
      const baseY = fillZero ? Math.min(Math.max(yPos(0), padT), padT + plotH) : (padT + plotH);
      ctx.lineTo(lastX, baseY);
      ctx.lineTo(firstX, baseY);
      ctx.closePath();
      ctx.fillStyle = s.fill || "rgba(59,130,246,0.10)";
      ctx.fill();
    }

    if (started && s.dot) {
      ctx.setLineDash([]);
      ctx.beginPath();
      ctx.arc(lastX, lastY, 4.5, 0, Math.PI * 2);
      ctx.fillStyle = s.color;
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = "#ffffff";
      ctx.stroke();
    }
    ctx.restore();
  }
}

function fmtSigned(v, dec = 2) { return (v >= 0 ? "+" : "") + v.toFixed(dec); }

function renderFrame() {
  const row = H[currentStep];
  scrubber.value = currentStep;
  document.getElementById("dayBadge").textContent = `Day ${currentStep} / ${N}`;

  document.getElementById("kpiDay").textContent = `Day ${currentStep}/${N}`;
  document.getElementById("kpiTime").textContent = `${row["Time Remaining (yrs)"].toFixed(3)} yrs left`;

  const spot = row["Stock Price"];
  const spotChg = ((spot - S0) / S0) * 100;
  document.getElementById("kpiSpot").textContent = spot.toFixed(2);
  const spotEl = document.getElementById("kpiSpotChg");
  spotEl.textContent = `${fmtSigned(spotChg, 2)}% vs S₀`;
  spotEl.className = "kpi-delta " + (spotChg >= 0 ? "pos" : "neg");

  document.getElementById("kpiCall").textContent = row["Call Price"].toFixed(2);
  document.getElementById("kpiPut").textContent = row["Put Price"].toFixed(2);

  const pVal = row["Portfolio Value"];
  const pInv = row["Total Investment"];
  const pPnl = row["Portfolio P&L"];
  const pnlPct = Math.abs(pInv) > 1e-9 ? (pPnl / Math.abs(pInv)) * 100 : 0;
  document.getElementById("kpiPortVal").textContent = pVal.toFixed(2);
  const pnlEl = document.getElementById("kpiPortPnl");
  pnlEl.textContent = `${fmtSigned(pPnl, 2)} (${fmtSigned(pnlPct, 1)}%)`;
  pnlEl.className = "kpi-delta " + (pPnl >= 0 ? "pos" : "neg");

  const strikeLines = [
    { y: KC, color: "#10b981", dash: [6, 4], label: `Call K=${KC}` },
    { y: KP, color: "#f97316", dash: [6, 4], label: `Put K=${KP}` },
  ];
  drawLineChart("stockCanvas", [{ key: "Stock Price", color: "#3b82f6", width: 2.5, fill: "rgba(59,130,246,0.12)", dot: true }], B.stock, strikeLines);
  drawLineChart("optCanvas", [
    { key: "Call Price", color: "#10b981", width: 2.3, dot: true },
    { key: "Put Price", color: "#f97316", width: 2.3, dot: true },
  ], B.opt);

  if (activeTab === "portTab") {
    const pnlColor = pPnl >= 0 ? "#10b981" : "#ef4444";
    const pnlFill = pPnl >= 0 ? "rgba(16,185,129,0.16)" : "rgba(239,68,68,0.16)";
    drawLineChart("portValCanvas", [
      { key: "Total Investment", color: "#9ca3af", width: 1.6, dash: [5, 4] },
      { key: "Portfolio Value", color: "#8b5cf6", width: 2.5, dot: true },
    ], B.portVal);
    drawLineChart("pnlCanvas", [
      { key: "Portfolio P&L", color: pnlColor, width: 2.5, fill: pnlFill, dot: true },
    ], B.pnl, [{ y: 0, color: "#9ca3af", dash: [4, 4] }], true);

    document.getElementById("posTableTitle").textContent = `Active Positions — Day ${currentStep}`;
    const snap = DATA.snapshots[currentStep] || [];
    const tbody = document.getElementById("posTableBody");
    if (snap.length === 0) {
      tbody.innerHTML = `<tr><td colspan="8" style="text-align:center;color:#9ca3af;">No positions in portfolio</td></tr>`;
    } else {
      tbody.innerHTML = snap.map(r => {
        const cls = r["P&L"] > 0 ? "pos" : (r["P&L"] < 0 ? "neg" : "neu");
        return `<tr>
          <td>${r["Type"]}</td>
          <td>${Number(r["Strike"]).toFixed(2)}</td>
          <td>${Number(r["Quantity"]).toFixed(0)}</td>
          <td>${Number(r["Purchase Price"]).toFixed(2)}</td>
          <td>${Number(r["Current Price"]).toFixed(2)}</td>
          <td>${Number(r["Investment"]).toFixed(2)}</td>
          <td>${Number(r["Current Value"]).toFixed(2)}</td>
          <td class="${cls}">${fmtSigned(Number(r["P&L"]), 2)}</td>
        </tr>`;
      }).join("");
    }
  } else if (activeTab === "greeksTab") {
    const GB = ensureGreekBounds();
    document.getElementById("gDelta").textContent = fmtSigned(row["Net Delta"], 4);
    document.getElementById("gGamma").textContent = fmtSigned(row["Net Gamma"], 4);
    document.getElementById("gTheta").textContent = fmtSigned(row["Net Theta"], 4);
    document.getElementById("gVega").textContent = fmtSigned(row["Net Vega"], 4);
    document.getElementById("gRho").textContent = fmtSigned(row["Net Rho"], 4);

    if (greekMode === "net") {
      drawLineChart("cDelta", [{ key: "Net Delta", color: "#3b82f6", width: 2.2 }], GB.netDelta, [{ y: 0, color: "#6b7280", dash: [3, 3] }]);
      drawLineChart("cGamma", [{ key: "Net Gamma", color: "#a855f7", width: 2.2 }], GB.netGamma, [{ y: 0, color: "#6b7280", dash: [3, 3] }]);
      drawLineChart("cTheta", [{ key: "Net Theta", color: "#ef4444", width: 2.2 }], GB.netTheta, [{ y: 0, color: "#6b7280", dash: [3, 3] }]);
      drawLineChart("cVega",  [{ key: "Net Vega",  color: "#14b8a6", width: 2.2 }], GB.netVega,  [{ y: 0, color: "#6b7280", dash: [3, 3] }]);
      drawLineChart("cRho",   [{ key: "Net Rho",   color: "#f59e0b", width: 2.2 }], GB.netRho,   [{ y: 0, color: "#6b7280", dash: [3, 3] }]);
    } else {
      drawLineChart("cDelta", [{ key: "Delta Call", color: "#10b981" }, { key: "Delta Put", color: "#f97316" }], GB.refDelta, [{ y: 0, color: "#6b7280", dash: [3, 3] }]);
      drawLineChart("cGamma", [{ key: "Gamma Call", color: "#10b981" }, { key: "Gamma Put", color: "#f97316" }], GB.refGamma);
      drawLineChart("cTheta", [{ key: "Theta Call", color: "#10b981" }, { key: "Theta Put", color: "#f97316" }], GB.refTheta, [{ y: 0, color: "#6b7280", dash: [3, 3] }]);
      drawLineChart("cVega",  [{ key: "Vega Call", color: "#10b981" }, { key: "Vega Put", color: "#f97316" }], GB.refVega);
      drawLineChart("cRho",   [{ key: "Rho Call", color: "#10b981" }, { key: "Rho Put", color: "#f97316" }], GB.refRho, [{ y: 0, color: "#6b7280", dash: [3, 3] }]);
    }
  }
}

const playBtn = document.getElementById("playBtn");
const speedSelect = document.getElementById("speedSelect");

function updatePlayButton() {
  if (isPlaying) {
    playBtn.textContent = "⏸ Pause";
    playBtn.classList.add("playing");
  } else {
    playBtn.textContent = currentStep >= N ? "▶ Replay" : "▶ Play Live";
    playBtn.classList.remove("playing");
  }
}

function tick(ts) {
  if (!isPlaying) return;
  if (lastTs === null) lastTs = ts;
  const dtSec = (ts - lastTs) / 1000;
  lastTs = ts;

  const daysPerSec = Number(speedSelect.value);
  exactStep = Math.min(exactStep + dtSec * daysPerSec, N);
  const nextStep = Math.floor(exactStep);

  if (nextStep !== currentStep) {
    currentStep = nextStep;
    renderFrame();
  }
  if (currentStep >= N) {
    isPlaying = false;
    updatePlayButton();
    return;
  }
  requestAnimationFrame(tick);
}

playBtn.addEventListener("click", () => {
  if (isPlaying) {
    isPlaying = false;
  } else {
    if (currentStep >= N) { currentStep = 0; exactStep = 0; renderFrame(); }
    isPlaying = true;
    lastTs = null;
    requestAnimationFrame(tick);
  }
  updatePlayButton();
});

document.getElementById("step1Btn").addEventListener("click", () => {
  isPlaying = false; updatePlayButton();
  currentStep = Math.min(currentStep + 1, N);
  exactStep = currentStep;
  renderFrame();
});

document.getElementById("step10Btn").addEventListener("click", () => {
  isPlaying = false; updatePlayButton();
  currentStep = Math.min(currentStep + 10, N);
  exactStep = currentStep;
  renderFrame();
});

document.getElementById("resetBtn").addEventListener("click", () => {
  isPlaying = false; updatePlayButton();
  currentStep = 0; exactStep = 0;
  renderFrame();
});

scrubber.addEventListener("input", (e) => {
  isPlaying = false; updatePlayButton();
  currentStep = Number(e.target.value);
  exactStep = currentStep;
  renderFrame();
});

document.querySelectorAll(".tab-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach(p => p.classList.remove("active"));
    btn.classList.add("active");
    activeTab = btn.dataset.tab;
    document.getElementById(activeTab).classList.add("active");
    renderFrame();
  });
});

document.getElementById("modeNetBtn").addEventListener("click", () => {
  greekMode = "net";
  document.getElementById("modeNetBtn").classList.add("active");
  document.getElementById("modeRefBtn").classList.remove("active");
  renderFrame();
});

document.getElementById("modeRefBtn").addEventListener("click", () => {
  greekMode = "ref";
  document.getElementById("modeRefBtn").classList.add("active");
  document.getElementById("modeNetBtn").classList.remove("active");
  renderFrame();
});

window.addEventListener("resize", renderFrame);
renderFrame();
updatePlayButton();
</script>
</body>
</html>
"""

html_content = html_template.replace("__PAYLOAD_JSON__", payload_json)
components.html(html_content, height=1080, scrolling=True)