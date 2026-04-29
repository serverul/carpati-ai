#!/usr/bin/env node
/**
 * 🏔️ Carpați AI — Terminal UI Dashboard
 *
 * Dashboard interactiv în terminal pentru monitorizarea engine-ului.
 * Folosește DOAR module built-in Node.js — fără dependențe externe.
 *
 * Comandă: node bin/tui.js
 * Sau:     carpati tui
 *
 * Controls:
 *   q — quit
 *   r — refresh manual
 *   s — start/stop engine
 */

"use strict";

const http = require("http");
const { spawn, execSync } = require("child_process");
const path = require("path");
const fs = require("fs");
const os = require("os");

// ═══════════════════════════════════════════════════════════════════════
// Configuration
// ═══════════════════════════════════════════════════════════════════════

const ENGINE_PORT = parseInt(process.env.CARPATI_PORT || "5001", 10);
const GATEWAY_PORT = parseInt(process.env.CARPATI_GATEWAY_PORT || "1989", 10);
const ENGINE_HOST = `http://localhost:${ENGINE_PORT}`;
const GATEWAY_HOST = `http://localhost:${GATEWAY_PORT}`;
const REFRESH_MS = 2000;
const PKG_DIR = path.resolve(__dirname, "..");

// Read version from package.json
let VERSION = "0.1.0";
try {
  const pkg = JSON.parse(fs.readFileSync(path.join(PKG_DIR, "package.json"), "utf8"));
  VERSION = pkg.version || VERSION;
} catch (_) { /* use default */ }

// ═══════════════════════════════════════════════════════════════════════
// ANSI Escape Codes & Colors
// ═══════════════════════════════════════════════════════════════════════

const ESC = "\x1b";
const CSI = `${ESC}[`;

// Cursor
const hideCursor = `${CSI}?25l`;
const showCursor = `${CSI}?25h`;
const cursorHome = `${CSI}H`;
const clearScreen = `${CSI}2J`;
const clearToEnd = `${CSI}0J`;
const clearLine = `${CSI}2K`;
const moveTo = (row, col) => `${CSI}${row};${col}H`;

// Colors (foreground)
const fg = (code) => `${CSI}${code}m`;
const RESET = fg(0);
const BOLD = `${CSI}1m`;
const DIM = `${CSI}2m`;
const CYAN = fg(36);
const GREEN = fg(32);
const RED = fg(31);
const YELLOW = fg(33);
const MAGENTA = fg(35);
const BLUE = fg(34);
const WHITE = fg(37);
const BRIGHT_BLACK = fg(90);

// Background colors
const bg = (code) => `${CSI}${code}m`;
const BG_GREEN = bg(42);
const BG_RED = bg(41);
const BG_BLUE = bg(44);

// ═══════════════════════════════════════════════════════════════════════
// Box Drawing Characters
// ═══════════════════════════════════════════════════════════════════════

const BOX = {
  tl: "┌", tr: "┐", bl: "└", br: "┘",
  h: "─", v: "│",
  lT: "├", rT: "┤", tT: "┬", bT: "┴",
  cross: "┼",
};

// ═══════════════════════════════════════════════════════════════════════
// State
// ═══════════════════════════════════════════════════════════════════════

const state = {
  engineRunning: false,
  engineVersion: "?",
  agentState: "unknown",
  skillsLoaded: 0,
  gatewayRunning: false,
  channels: [],
  gatewaySessions: 0,
  uptimeStart: null,   // Date when engine was first detected as running
  error: null,
  lastRefresh: null,
  dirty: true,
  termWidth: process.stdout.columns || 80,
  termHeight: process.stdout.rows || 24,
};

// ═══════════════════════════════════════════════════════════════════════
// HTTP Helpers (Node.js built-in http, promise-wrapped)
// ═══════════════════════════════════════════════════════════════════════

function httpGet(url, timeoutMs = 1500) {
  return new Promise((resolve) => {
    const req = http.get(url, { timeout: timeoutMs }, (res) => {
      let data = "";
      res.on("data", (chunk) => (data += chunk));
      res.on("end", () => {
        try {
          resolve({ ok: res.statusCode === 200, status: res.statusCode, body: JSON.parse(data) });
        } catch (_) {
          resolve({ ok: false, status: res.statusCode, body: null, error: "Invalid JSON" });
        }
      });
    });
    req.on("error", (e) => resolve({ ok: false, error: e.message }));
    req.on("timeout", () => {
      req.destroy();
      resolve({ ok: false, error: "Timeout" });
    });
  });
}

// ═══════════════════════════════════════════════════════════════════════
// Data Fetching
// ═══════════════════════════════════════════════════════════════════════

async function fetchEngineHealth() {
  const res = await httpGet(`${ENGINE_HOST}/health`);
  if (res.ok && res.body && res.body.status === "ok") {
    state.engineRunning = true;
    state.engineVersion = res.body.version || VERSION;
    if (!state.uptimeStart) state.uptimeStart = new Date();
    return true;
  } else {
    state.engineRunning = false;
    state.uptimeStart = null;
    state.error = res.error || (res.body ? res.body.status : "Engine offline");
    return false;
  }
}

async function fetchEngineStatus() {
  if (!state.engineRunning) return;
  const res = await httpGet(`${ENGINE_HOST}/status`);
  if (res.ok && res.body) {
    state.agentState = res.body.agent_state || "unknown";
    state.skillsLoaded = res.body.skills_loaded || 0;
  }
}

async function fetchGatewayHealth() {
  const res = await httpGet(`${GATEWAY_HOST}/health`);
  if (res.ok && res.body) {
    state.gatewayRunning = true;
    state.channels = res.body.channels || [];
    state.gatewaySessions = res.body.sessions || 0;
    return true;
  } else {
    state.gatewayRunning = false;
    state.channels = [];
    state.gatewaySessions = 0;
    return false;
  }
}

async function refreshData() {
  state.error = null;
  await Promise.allSettled([
    fetchEngineHealth(),
    fetchEngineStatus(),
    fetchGatewayHealth(),
  ]);
  state.lastRefresh = new Date();
  state.dirty = false;
}

// ═══════════════════════════════════════════════════════════════════════
// Engine start/stop
// ═══════════════════════════════════════════════════════════════════════

function startEngine() {
  const carpatiScript = path.join(PKG_DIR, "bin", "carpati.js");
  try {
    const proc = spawn("node", [carpatiScript, "start"], {
      detached: true,
      stdio: "ignore",
      env: { ...process.env, CARPATI_PORT: String(ENGINE_PORT) },
    });
    proc.unref();
    return true;
  } catch (e) {
    state.error = `Failed to start: ${e.message}`;
    return false;
  }
}

function stopEngine() {
  // Try to kill the process listening on the engine port
  try {
    if (process.platform === "linux") {
      execSync(`fuser -k ${ENGINE_PORT}/tcp 2>/dev/null || true`, { timeout: 3000 });
    } else if (process.platform === "darwin") {
      execSync(`lsof -ti tcp:${ENGINE_PORT} | xargs kill -9 2>/dev/null || true`, { timeout: 3000 });
    } else {
      // Windows
      try {
        execSync(`for /f "tokens=5" %a in ('netstat -ano ^| findstr :${ENGINE_PORT}') do taskkill /F /PID %a 2>nul`, { timeout: 3000 });
      } catch (_) { /* ignore */ }
    }
    return true;
  } catch (_) {
    return false;
  }
}

function toggleEngine() {
  if (state.engineRunning) {
    stopEngine();
    state.engineRunning = false;
    state.uptimeStart = null;
  } else {
    startEngine();
  }
}

// ═══════════════════════════════════════════════════════════════════════
// Formatting helpers
// ═══════════════════════════════════════════════════════════════════════

function padRight(str, len) {
  const plain = stripAnsi(str);
  return str + " ".repeat(Math.max(0, len - plain.length));
}

function padLeft(str, len) {
  const plain = stripAnsi(str);
  return " ".repeat(Math.max(0, len - plain.length)) + str;
}

function stripAnsi(str) {
  return str.replace(/\x1b\[[0-9;]*m/g, "");
}

function center(str, width) {
  const plain = stripAnsi(str);
  const pad = Math.floor((width - plain.length) / 2);
  return " ".repeat(Math.max(0, pad)) + str;
}

function truncate(str, maxLen) {
  const plain = stripAnsi(str);
  if (plain.length <= maxLen) return str;
  return plain.slice(0, maxLen - 1) + "…";
}

function formatUptime() {
  if (!state.uptimeStart) return "—";
  const diff = Math.floor((Date.now() - state.uptimeStart.getTime()) / 1000);
  const h = Math.floor(diff / 3600);
  const m = Math.floor((diff % 3600) / 60);
  const s = diff % 60;
  if (h > 0) return `${h}h ${m}m ${s}s`;
  if (m > 0) return `${m}m ${s}s`;
  return `${s}s`;
}

function formatTime(date) {
  if (!date) return "--:--:--";
  return date.toTimeString().slice(0, 8);
}

function statusBadge(running) {
  if (running) return `${BG_GREEN}${BOLD} RUNNING ${RESET}`;
  return `${BG_RED}${BOLD} STOPPED ${RESET}`;
}

function statusDot(running) {
  return running ? `${GREEN}●${RESET}` : `${RED}●${RESET}`;
}

// ═══════════════════════════════════════════════════════════════════════
// Box drawing helpers
// ═══════════════════════════════════════════════════════════════════════

function drawHLine(ch, width) {
  return ch.repeat(Math.max(0, width));
}

function drawBox(x, y, w, h, title) {
  const lines = [];
  // Top border
  let top = BOX.tl + drawHLine(BOX.h, w - 2) + BOX.tr;
  if (title) {
    const titleStr = ` ${title} `;
    const inset = 2;
    const before = top.slice(0, inset);
    const after = top.slice(inset + titleStr.length);
    top = before + titleStr + after;
    // Trim or pad to exact width
    const plain = stripAnsi(top);
    if (plain.length > w) top = top.slice(0, w - (plain.length - w));
  }
  lines.push(top);

  // Middle
  for (let i = 0; i < h - 2; i++) {
    lines.push(BOX.v + " ".repeat(w - 2) + BOX.v);
  }

  // Bottom
  lines.push(BOX.bl + drawHLine(BOX.h, w - 2) + BOX.br);

  return lines;
}

// ═══════════════════════════════════════════════════════════════════════
// Rendering
// ═══════════════════════════════════════════════════════════════════════

function render() {
  const W = state.termWidth;
  const H = state.termHeight;

  // Pre-calculate panel dimensions
  const PANEL_MARGIN = 1;
  const HEADER_H = 3;       // header box height
  const MAIN_TOP = HEADER_H + PANEL_MARGIN;
  const LEFT_W = Math.floor(W * 0.38);
  const RIGHT_W = W - LEFT_W - PANEL_MARGIN * 2;
  const MAIN_H = Math.max(6, Math.floor((H - HEADER_H - 8) * 0.55));
  const BOTTOM_TOP = MAIN_TOP + MAIN_H + PANEL_MARGIN;
  // Bottom panel ends at H-3, leaving H-2 (spacer), H-1 (divider), H (status)
  const BOTTOM_H = Math.max(3, H - BOTTOM_TOP - 2);

  const output = [];

  // ── Clear screen, hide cursor ──
  output.push(hideCursor);
  output.push(cursorHome);

  // ═══════════════════════════════════════════════════════════
  // HEADER
  // ═══════════════════════════════════════════════════════════
  const headerBox = drawBox(0, 0, W, HEADER_H, null);
  const title = `${BOLD}🏔️  Carpați AI${RESET}`;
  const versionStr = `${DIM}v${VERSION}${RESET}`;

  output.push(moveTo(1, 1));
  output.push(`${CYAN}${headerBox[0]}${RESET}`);

  output.push(moveTo(2, 1));
  const hInnerW = W - 2;
  const leftPart = `  ${title}  ${versionStr}`;
  const refreshStr = `${DIM}Refresh: ${formatTime(state.lastRefresh)}${RESET}`;
  const rightPart = padRight(refreshStr, 0);
  const space = hInnerW - stripAnsi(leftPart).length - stripAnsi(refreshStr).length;
  output.push(BOX.v + leftPart + " ".repeat(Math.max(0, space)) + refreshStr + BOX.v);

  output.push(moveTo(3, 1));
  output.push(`${CYAN}${headerBox[2]}${RESET}`);

  // ═══════════════════════════════════════════════════════════
  // LEFT PANEL — Engine Status
  // ═══════════════════════════════════════════════════════════
  const leftBox = drawBox(1, MAIN_TOP, LEFT_W, MAIN_H, " Engine ");
  const lw = LEFT_W - 2; // inner width

  for (let i = 0; i < leftBox.length; i++) {
    output.push(moveTo(MAIN_TOP + i, 1));
    output.push(CYAN + leftBox[i] + RESET);
  }

  const leftLines = [];
  leftLines.push(""); // spacer
  leftLines.push(`  ${BOLD}Status:${RESET}    ${statusBadge(state.engineRunning)}`);
  leftLines.push(`  ${BOLD}Port:${RESET}      ${state.engineRunning ? GREEN : RED}${ENGINE_PORT}${RESET}`);
  leftLines.push(`  ${BOLD}Uptime:${RESET}    ${GREEN}${formatUptime()}${RESET}`);
  leftLines.push("");
  leftLines.push(`  ${BOLD}Agent:${RESET}     ${MAGENTA}${state.agentState}${RESET}`);
  leftLines.push(`  ${BOLD}Skills:${RESET}    ${YELLOW}${state.skillsLoaded}${RESET}`);
  leftLines.push(`  ${BOLD}Version:${RESET}   ${DIM}${state.engineVersion}${RESET}`);
  leftLines.push("");
  leftLines.push(`  ${BOLD}Gateway:${RESET}   ${statusDot(state.gatewayRunning)} ${state.gatewayRunning ? `${GREEN}port ${GATEWAY_PORT}${RESET}` : `${RED}offline${RESET}`}`);

  if (state.error) {
    leftLines.push("");
    leftLines.push(`  ${RED}⚠ ${truncate(state.error, lw - 5)}${RESET}`);
  }

  for (let i = 0; i < Math.min(leftLines.length, MAIN_H - 2); i++) {
    output.push(moveTo(MAIN_TOP + 1 + i, 2));
    output.push(padRight(leftLines[i], lw));
  }

  // ═══════════════════════════════════════════════════════════
  // RIGHT PANEL — Active Channels
  // ═══════════════════════════════════════════════════════════
  const rightX = LEFT_W + PANEL_MARGIN + 1;
  const rightBox = drawBox(rightX, MAIN_TOP, RIGHT_W, MAIN_H, " Channels ");
  const rw = RIGHT_W - 2;

  for (let i = 0; i < rightBox.length; i++) {
    output.push(moveTo(MAIN_TOP + i, rightX));
    output.push(CYAN + rightBox[i] + RESET);
  }

  const channelLines = [];
  channelLines.push("");

  if (state.gatewayRunning && state.channels.length > 0) {
    for (const ch of state.channels) {
      const icon = channelIcon(ch);
      channelLines.push(`  ${GREEN}${icon}${RESET} ${ch}${DIM}  (connected)${RESET}`);
    }
  } else if (state.engineRunning) {
    // Web channel is always implied when engine runs
    channelLines.push(`  ${GREEN}🌐${RESET} web${DIM}  (engine direct)${RESET}`);
    channelLines.push("");
    channelLines.push(`  ${DIM}Gateway offline${RESET}`);
    channelLines.push(`  ${DIM}WhatsApp/Telegram/Discord${RESET}`);
    channelLines.push(`  ${DIM}need gateway running${RESET}`);
  } else {
    channelLines.push(`  ${RED}No channels active${RESET}`);
    channelLines.push(`  ${DIM}Start engine first${RESET}`);
  }

  channelLines.push("");
  channelLines.push(`  ${DIM}Sessions: ${state.gatewaySessions}${RESET}`);

  for (let i = 0; i < Math.min(channelLines.length, MAIN_H - 2); i++) {
    output.push(moveTo(MAIN_TOP + 1 + i, rightX + 1));
    output.push(padRight(channelLines[i], rw));
  }

  // ═══════════════════════════════════════════════════════════
  // BOTTOM PANEL — Conversation Preview
  // ═══════════════════════════════════════════════════════════
  const bottomBox = drawBox(1, BOTTOM_TOP, W, BOTTOM_H, " Activity ");
  const bw = W - 2;

  for (let i = 0; i < bottomBox.length; i++) {
    output.push(moveTo(BOTTOM_TOP + i, 1));
    output.push(CYAN + bottomBox[i] + RESET);
  }

  const activityLines = [];

  if (state.engineRunning) {
    activityLines.push("");
    activityLines.push(`  ${BOLD}Engine${RESET}   ${GREEN}● online${RESET}  |  Agent: ${MAGENTA}${state.agentState}${RESET}  |  Skills: ${YELLOW}${state.skillsLoaded}${RESET}  |  Uptime: ${GREEN}${formatUptime()}${RESET}`);
    activityLines.push(`  ${BOLD}Gateway${RESET}  ${state.gatewayRunning ? `${GREEN}● online${RESET}  |  Channels: ${state.channels.join(", ") || "—"}  |  Sessions: ${state.gatewaySessions}` : `${RED}● offline${RESET}`}`);
    activityLines.push("");

    // Show informational previews
    activityLines.push(`  ${DIM}━━━ Conversation Preview ━━━${RESET}`);
    activityLines.push("");

    if (state.gatewaySessions > 0) {
      activityLines.push(`  ${DIM}Active sessions: ${state.gatewaySessions}${RESET}`);
      activityLines.push(`  ${DIM}Messages stored in gateway memory${RESET}`);
    } else {
      activityLines.push(`  ${DIM}No active conversations${RESET}`);
      activityLines.push(`  ${DIM}Open WebChat at ${ENGINE_HOST} to start chatting${RESET}`);
    }

    activityLines.push("");
    activityLines.push(`  ${DIM}Providers: deepseek${process.env.DEEPSEEK_API_KEY ? " (configured)" : " (not configured)"}${RESET}`);
    activityLines.push(`  ${DIM}Config dir: ~/.carpati${RESET}`);
  } else {
    activityLines.push("");
    activityLines.push(`  ${RED}Engine is not running.${RESET}`);
    activityLines.push(`  ${DIM}Press ${BOLD}s${RESET}${DIM} to start the engine, or run: ${BOLD}carpati start${RESET}`);
    activityLines.push("");
    activityLines.push(`  ${DIM}Endpoints:${RESET}`);
    activityLines.push(`  ${DIM}  Engine:  http://localhost:${ENGINE_PORT}${RESET}`);
    activityLines.push(`  ${DIM}  Gateway: ws://localhost:${GATEWAY_PORT}${RESET}`);
    activityLines.push(`  ${DIM}  WebChat: http://localhost:${ENGINE_PORT}${RESET}`);
  }

  for (let i = 0; i < Math.min(activityLines.length, BOTTOM_H - 2); i++) {
    output.push(moveTo(BOTTOM_TOP + 1 + i, 2));
    output.push(padRight(activityLines[i], bw));
  }

  // ═══════════════════════════════════════════════════════════
  // STATUS BAR at the very bottom
  // ═══════════════════════════════════════════════════════════
  const statusDividerY = H - 1;
  const statusTextY = H;
  const statusLeft = `${DIM} q${RESET} quit  ${DIM}r${RESET} refresh  ${DIM}s${RESET} start/stop engine`;
  const statusRight = `${DIM}Carpați AI TUI v${VERSION}  |  ${state.engineRunning ? GREEN + "ENGINE ONLINE" + RESET : RED + "ENGINE OFFLINE" + RESET}${DIM}  |  ${formatTime(state.lastRefresh)}${RESET}`;
  const statusSpace = W - stripAnsi(statusLeft).length - stripAnsi(statusRight).length;

  output.push(moveTo(statusDividerY, 1));
  output.push(BRIGHT_BLACK + drawHLine(BOX.h, W) + RESET);
  output.push(moveTo(statusTextY, 1));
  output.push(statusLeft + " ".repeat(Math.max(0, statusSpace)) + statusRight);

  // Flush
  process.stdout.write(output.join(""));
}

function channelIcon(ch) {
  const icons = {
    web: "🌐",
    whatsapp: "💬",
    telegram: "✈️",
    discord: "🎮",
    sms: "📱",
    email: "📧",
  };
  return icons[ch] || "📡";
}

// ═══════════════════════════════════════════════════════════════════════
// Terminal Setup & Cleanup
// ═══════════════════════════════════════════════════════════════════════

let originalRawMode = false;
let refreshTimer = null;
let running = true;

function setupTerminal() {
  // Save original settings
  if (process.stdin.isTTY) {
    originalRawMode = true;
    process.stdin.setRawMode(true);
    process.stdin.resume();
    process.stdin.setEncoding("utf8");
  }

  // Hide cursor, clear screen
  process.stdout.write(clearScreen);
  process.stdout.write(hideCursor);

  // Save cursor on exit
  process.on("exit", cleanupTerminal);
  process.on("SIGINT", () => { running = false; cleanupTerminal(); process.exit(0); });
  process.on("SIGTERM", () => { running = false; cleanupTerminal(); process.exit(0); });
}

function cleanupTerminal() {
  // Stop refresh timer
  if (refreshTimer) {
    clearInterval(refreshTimer);
    refreshTimer = null;
  }

  // Restore terminal
  process.stdout.write(showCursor);
  process.stdout.write(RESET);
  process.stdout.write(moveTo(state.termHeight, 1));
  process.stdout.write("\n");

  if (originalRawMode && process.stdin.isTTY) {
    try {
      process.stdin.setRawMode(false);
    } catch (_) { /* ignore */ }
  }
}

// ═══════════════════════════════════════════════════════════════════════
// Input Handling
// ═══════════════════════════════════════════════════════════════════════

function handleKey(key) {
  switch (key) {
    case "q":
    case "\x03": // Ctrl+C
      running = false;
      cleanupTerminal();
      process.exit(0);
      break;
    case "r":
      state.dirty = true;
      // Trigger immediate refresh
      refreshData().then(() => {
        if (running) render();
      });
      break;
    case "s":
      toggleEngine();
      state.dirty = true;
      refreshData().then(() => {
        if (running) render();
      });
      break;
    default:
      break;
  }
}

// ═══════════════════════════════════════════════════════════════════════
// Resize Handling
// ═══════════════════════════════════════════════════════════════════════

function handleResize() {
  state.termWidth = process.stdout.columns || 80;
  state.termHeight = process.stdout.rows || 24;
  state.dirty = true;
  // Clear and re-render
  process.stdout.write(clearScreen);
  render();
}

// ═══════════════════════════════════════════════════════════════════════
// Main Loop
// ═══════════════════════════════════════════════════════════════════════

async function main() {
  setupTerminal();

  // Listen for keys
  process.stdin.on("data", (data) => {
    handleKey(data.toString());
  });

  // Listen for resize
  process.stdout.on("resize", handleResize);

  // Initial render
  render();

  // Initial data fetch
  await refreshData();
  render();

  // Auto-refresh loop
  refreshTimer = setInterval(async () => {
    if (!running) return;
    await refreshData();
    if (running) render();
  }, REFRESH_MS);
}

// ═══════════════════════════════════════════════════════════════════════
// Entry
// ═══════════════════════════════════════════════════════════════════════

main().catch((e) => {
  cleanupTerminal();
  console.error(`${RED}Fatal error:${RESET}`, e.message);
  process.exit(1);
});
