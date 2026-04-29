#!/usr/bin/env node
/**
 * 🏔️ Carpați AI — CLI Principal
 *
 * Agent inteligent pentru România cu suport pentru canale multiple
 * (WhatsApp, Telegram, Discord, Web) și provideri LLM configurabili.
 *
 * Instalare:
 *   npm install -g carpati-ai
 *
 * Utilizare:
 *   carpati <comandă> [subcomandă] [opțiuni...]
 *   carpati help                   # Ajutor general
 *   carpati <comandă> --help       # Ajutor pentru o comandă
 *
 * Funcționează atât ca entry-point CLI cât și ca modul require()-abil.
 */

"use strict";

// ═══════════════════════════════════════════════════════════════════════════
// Imports — DOAR module built-in Node.js (fără dependențe externe)
// ═══════════════════════════════════════════════════════════════════════════

const fs = require("fs");
const path = require("path");
const http = require("http");
const https = require("https");
const os = require("os");
const { execSync, spawn, exec } = require("child_process");
const readline = require("readline");

// ═══════════════════════════════════════════════════════════════════════════
// Constante
// ═══════════════════════════════════════════════════════════════════════════

const PKG_DIR = path.resolve(__dirname, "..");
const CARPATI_DIR = path.join(os.homedir(), ".carpati");
const CONFIG_PATH = path.join(CARPATI_DIR, "config.json");
const ENGINE_PORT = process.env.CARPATI_PORT || 5001;
const VERSION = (() => {
  try {
    return require(path.join(PKG_DIR, "package.json")).version;
  } catch {
    return "0.1.0";
  }
})();

const DEFAULT_CONFIG = {
  version: VERSION,
  provider: "deepseek",
  model: "deepseek-chat",
  port: 5001,
  language: "ro",
  channels: ["web"],
  providers: {
    deepseek:     { url: "https://api.deepseek.com/v1", key: "" },
    openai:       { url: "https://api.openai.com/v1", key: "" },
    anthropic:    { url: "https://api.anthropic.com/v1", key: "" },
    openrouter:   { url: "https://openrouter.ai/api/v1", key: "" },
    google:       { url: "https://generativelanguage.googleapis.com/v1beta/openai", key: "" },
    groq:         { url: "https://api.groq.com/openai/v1", key: "" },
    xai:          { url: "https://api.x.ai/v1", key: "" },
    together:     { url: "https://api.together.xyz/v1", key: "" },
    mistral:      { url: "https://api.mistral.ai/v1", key: "" },
    perplexity:   { url: "https://api.perplexity.ai", key: "" },
    cohere:       { url: "https://api.cohere.ai/v1", key: "" },
    minimax:      { url: "https://api.minimax.chat/v1", key: "" },
    ollama:       { url: "http://localhost:11434/v1", key: "" },
    vllm:         { url: "http://localhost:8000/v1", key: "" },
    lmstudio:     { url: "http://localhost:1234/v1", key: "" },
    replicate:    { url: "https://api.replicate.com/v1", key: "" },
    fireworks:    { url: "https://api.fireworks.ai/inference/v1", key: "" },
    custom:       { url: "http://localhost:11434/v1", key: "" },
  },
};

// Canale suportate
const SUPPORTED_CHANNELS = ["whatsapp", "telegram", "discord", "web"];

// ═══════════════════════════════════════════════════════════════════════════
// Helpers
// ═══════════════════════════════════════════════════════════════════════════

/** Afișează un mesaj informativ */
function log(msg) {
  console.log(`🏔️  ${msg}`);
}

/** Afișează un avertisment */
function warn(msg) {
  console.warn(`⚠️  ${msg}`);
}

/** Afișează o eroare și iese */
function error(msg) {
  console.error(`❌  ${msg}`);
  process.exit(1);
}

/** Asigură că un director există */
function ensureDir(dir) {
  if (!fs.existsSync(dir)) {
    fs.mkdirSync(dir, { recursive: true });
  }
}

/**
 * Încarcă configurația din ~/.carpati/config.json
 * Returnează null dacă nu există.
 */
function loadConfig() {
  if (!fs.existsSync(CONFIG_PATH)) return null;
  try {
    const raw = fs.readFileSync(CONFIG_PATH, "utf-8");
    const cfg = JSON.parse(raw);
    // Asigură că toate câmpurile implicite există
    return { ...DEFAULT_CONFIG, ...cfg, providers: { ...DEFAULT_CONFIG.providers, ...(cfg.providers || {}) } };
  } catch (e) {
    warn(`Fișierul de configurare e corupt: ${e.message}`);
    return null;
  }
}

/**
 * Salvează configurația în ~/.carpati/config.json
 */
function saveConfig(cfg) {
  ensureDir(CARPATI_DIR);
  fs.writeFileSync(CONFIG_PATH, JSON.stringify(cfg, null, 2), "utf-8");
}

/**
 * Obține configurația; dacă nu există, rulează vrăjitorul de setup.
 */
function getConfig() {
  let cfg = loadConfig();
  if (!cfg) {
    warn("Configurația nu există. Se pornește vrăjitorul de setup...");
    console.log("Rulează: carpati setup");
    console.log("");
    process.exit(1);
  }
  return cfg;
}

/**
 * Verifică dacă engine-ul rulează (health check HTTP).
 */
function isEngineRunning(port) {
  const p = port || ENGINE_PORT;
  return new Promise((resolve) => {
    const req = http.get(`http://localhost:${p}/health`, (res) => {
      resolve(res.statusCode === 200);
    });
    req.on("error", () => resolve(false));
    req.setTimeout(2000, () => {
      req.destroy();
      resolve(false);
    });
  });
}

/**
 * Găsește executabilul Python disponibil
 */
function findPython() {
  const venvPython = path.join(os.homedir(), ".hermes", "hermes-agent", "venv", "bin", "python3");
  if (fs.existsSync(venvPython)) return venvPython;
  try {
    execSync("python3 --version", { stdio: "ignore" });
    return "python3";
  } catch {
    try {
      execSync("python --version", { stdio: "ignore" });
      return "python";
    } catch {
      return null;
    }
  }
}

/**
 * Construiește env vars pentru procesul engine din config.
 */
function buildEngineEnv(cfg, port) {
  const env = { ...process.env };
  env.CARPATI_ENGINE_PORT = String(port || cfg.port || ENGINE_PORT);

  // Inject API keys for providers
  if (cfg.providers) {
    for (const [name, p] of Object.entries(cfg.providers)) {
      if (p.key) {
        const envMap = {
          deepseek: "DEEPSEEK_API_KEY",
          openai: "OPENAI_API_KEY",
          anthropic: "ANTHROPIC_API_KEY",
          google: "GOOGLE_API_KEY",
          groq: "GROQ_API_KEY",
          openrouter: "OPENROUTER_API_KEY",
          xai: "XAI_API_KEY",
          together: "TOGETHER_API_KEY",
          mistral: "MISTRAL_API_KEY",
          perplexity: "PERPLEXITY_API_KEY",
          cohere: "COHERE_API_KEY",
          minimax: "MINIMAX_API_KEY",
          replicate: "REPLICATE_API_KEY",
          fireworks: "FIREWORKS_API_KEY",
        };
        const varName = envMap[name];
        if (varName) env[varName] = p.key;
        // Generic fallback
        env[`${name.toUpperCase()}_API_KEY`] = p.key;
        env[`${name.toUpperCase()}_BASE_URL`] = p.url;
      }
    }
  }

  // Channel tokens
  const channels = cfg.channels;
  if (channels && typeof channels === "object" && !Array.isArray(channels)) {
    for (const [ch, chData] of Object.entries(channels)) {
      if (chData.token) {
        env[`${ch.toUpperCase()}_BOT_TOKEN`] = chData.token;
      }
    }
  }

  env.CARPATI_PROVIDER = cfg.provider || "deepseek";
  env.CARPATI_MODEL = cfg.model || "deepseek-chat";

  return env;
}

/**
 * Deschide o adresă URL în browser-ul implicit
 */
function openBrowser(url) {
  const platform = process.platform;
  if (platform === "darwin") {
    exec(`open "${url}"`);
  } else if (platform === "linux") {
    exec(`xdg-open "${url}" 2>/dev/null || sensible-browser "${url}" 2>/dev/null || printf "Deschide: ${url}\\n"`);
  } else if (platform === "win32") {
    exec(`start "" "${url}"`);
  } else {
    console.log(`Deschide în browser: ${url}`);
  }
}

/**
 * Testează conexiunea la un provider LLM
 */
async function testProviderConnection(name, providerUrl, apiKey) {
  const url = providerUrl.replace(/\/+$/, "") + "/chat/completions";
  const body = JSON.stringify({
    model: "test",
    messages: [{ role: "user", content: "ping" }],
    max_tokens: 5,
  });

  const parsedUrl = new URL(url);
  const transport = parsedUrl.protocol === "https:" ? https : http;

  return new Promise((resolve) => {
    const options = {
      method: "POST",
      hostname: parsedUrl.hostname,
      port: parsedUrl.port || (parsedUrl.protocol === "https:" ? 443 : 80),
      path: parsedUrl.pathname + parsedUrl.search,
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${apiKey}`,
      },
      timeout: 10000,
    };

    const req = transport.request(options, (res) => {
      let data = "";
      res.on("data", (chunk) => (data += chunk));
      res.on("end", () => {
        if (res.statusCode === 200 || res.statusCode === 401) {
          // 401 = credentiale invalide dar endpoint-ul există
          resolve({ ok: true, status: res.statusCode });
        } else {
          resolve({ ok: false, status: res.statusCode, body: data.substring(0, 200) });
        }
      });
    });

    req.on("error", (e) => resolve({ ok: false, error: e.message }));
    req.on("timeout", () => {
      req.destroy();
      resolve({ ok: false, error: "Timeout (10s)" });
    });
    req.write(body);
    req.end();
  });
}

// ═══════════════════════════════════════════════════════════════════════════
// Comanda: start
// ═══════════════════════════════════════════════════════════════════════════

async function cmdStart(args) {
  const cfg = getConfig();
  const port = cfg.port || ENGINE_PORT;
  const running = await isEngineRunning(port);

  if (running) {
    log(`Engine-ul rulează deja pe portul ${port}`);
    log(`WebChat: http://localhost:${port}`);
    return { ok: true, running: true, port };
  }

  const python = findPython();
  if (!python) {
    error("Python nu este instalat. Instalează Python 3.11+ pentru a continua.");
  }

  log("Verific dependențe Python...");
  ensureDir(CARPATI_DIR);
  try {
    execSync(`${python} -c "import yaml, aiohttp"`, { stdio: "ignore" });
  } catch {
    log("Instalez pyyaml, aiohttp...");
    execSync(`${python} -m pip install --user -q pyyaml aiohttp`, { stdio: "inherit" });
  }

  const engineScript = path.join(PKG_DIR, "engine", "main.py");
  if (!fs.existsSync(engineScript)) {
    error(`Script-ul engine nu a fost găsit: ${engineScript}`);
  }

  log("Pornesc engine-ul...");

  const proc = spawn(python, [engineScript], {
    detached: true,
    stdio: "ignore",
    env: buildEngineEnv(cfg, port),
  });
  proc.unref();

  for (let i = 0; i < 15; i++) {
    await new Promise((r) => setTimeout(r, 1000));
    if (await isEngineRunning(port)) {
      log(`✅ Engine pornit pe http://localhost:${port}`);
      log(`🌐 WebChat: http://localhost:${port}`);
      return { ok: true, running: true, port };
    }
    process.stdout.write(".");
  }
  console.log("");
  error("Engine-ul nu a pornit. Verifică log-urile din ~/.carpati/");
}

// ═══════════════════════════════════════════════════════════════════════════
// Comanda: stop
// ═══════════════════════════════════════════════════════════════════════════

async function cmdStop(args) {
  const cfg = loadConfig();
  const port = (cfg && cfg.port) || ENGINE_PORT;
  const running = await isEngineRunning(port);

  if (!running) {
    log("Engine-ul nu rulează.");
    return { ok: true, wasRunning: false };
  }

  // Încearcă un shutdown grațios prin endpoint
  try {
    await new Promise((resolve, reject) => {
      const req = http.request(
        `http://localhost:${port}/shutdown`,
        { method: "POST", timeout: 3000 },
        (res) => resolve(res)
      );
      req.on("error", reject);
      req.end();
    });
    log("✅ Semnal de oprire trimis către engine.");
    await new Promise((r) => setTimeout(r, 2000));
  } catch {
    // Engine-ul poate să nu aibă endpoint de shutdown — e ok
  }

  // Verifică dacă engine-ul s-a oprit
  const stillRunning = await isEngineRunning(port);
  if (!stillRunning) {
    log("✅ Engine oprit.");
    return { ok: true, wasRunning: true, stopped: true };
  }

  // Forțează oprirea procesului
  warn("Engine-ul nu a răspuns la shutdown. Încearcă oprirea forțată...");
  try {
    // Găsește procesul engine-ului pe port
    const out = execSync(`lsof -ti:${port} 2>/dev/null || ss -tlnp 'sport = :${port}' 2>/dev/null`, {
      encoding: "utf-8",
    }).trim();
    if (out) {
      const pids = out.split("\n").filter(Boolean);
      for (const pid of pids) {
        try { process.kill(parseInt(pid), "SIGTERM"); } catch {}
      }
    }
  } catch {}

  const final = await isEngineRunning(port);
  if (!final) {
    log("✅ Engine oprit forțat.");
    return { ok: true, wasRunning: true, stopped: true };
  }

  warn("Nu s-a putut opri engine-ul. Încearcă manual: kill $(lsof -ti:" + port + ")");
  return { ok: false, wasRunning: true, stopped: false };
}

// ═══════════════════════════════════════════════════════════════════════════
// Comanda: status
// ═══════════════════════════════════════════════════════════════════════════

async function cmdStatus(args) {
  const cfg = loadConfig();
  const port = (cfg && cfg.port) || ENGINE_PORT;
  const running = await isEngineRunning(port);

  console.log("");
  console.log("🏔️  Carpați AI — Status");
  console.log("═══════════════════════");
  console.log(`  Versiune:  ${cfg ? cfg.version : "—"}`);
  console.log(`  Port:      ${port}`);
  console.log(`  Engine:    ${running ? "✅ rulează" : "❌ nu rulează"}`);
  console.log(`  Provider:  ${cfg ? cfg.provider : "—"}`);
  console.log(`  Model:     ${cfg ? cfg.model : "—"}`);
  console.log(`  Canale:    ${cfg ? (cfg.channels || []).join(", ") : "—"}`);
  console.log(`  Limbă:     ${cfg ? cfg.language : "—"}`);
  console.log(`  Config:    ${CONFIG_PATH}`);

  if (running) {
    // Încearcă să obțină status detaliat
    try {
      const detail = await new Promise((resolve, reject) => {
        const req = http.get(`http://localhost:${port}/status`, (res) => {
          let data = "";
          res.on("data", (chunk) => (data += chunk));
          res.on("end", () => {
            try {
              resolve(JSON.parse(data));
            } catch {
              resolve(null);
            }
          });
        });
        req.on("error", reject);
        req.setTimeout(3000, () => {
          req.destroy();
          resolve(null);
        });
      });

      if (detail) {
        console.log("");
        console.log("  Detalii engine:");
        if (detail.skills_loaded !== undefined) console.log(`    Skills:   ${detail.skills_loaded} încărcate`);
        if (detail.agent_state) console.log(`    Agent:    ${detail.agent_state}`);
        if (detail.uptime) console.log(`    Uptime:   ${Math.round(detail.uptime)}s`);
        if (detail.memory_usage) console.log(`    Memorie:  ${detail.memory_usage}`);
      }
    } catch {}
  } else {
    console.log("");
    console.log("  Pornește cu: carpati start");
  }
  console.log("");

  return { ok: true, running, port, config: cfg };
}

// ═══════════════════════════════════════════════════════════════════════════
// Comanda: chat
// ═══════════════════════════════════════════════════════════════════════════

async function cmdChat(args) {
  const cfg = loadConfig();
  const port = (cfg && cfg.port) || ENGINE_PORT;
  const running = await isEngineRunning(port);

  if (!running) {
    warn("Engine-ul nu rulează. Pornește-l mai întâi: carpati start");
    return { ok: false, running: false };
  }

  log("Deschid WebChat în browser...");
  openBrowser(`http://localhost:${port}`);
  return { ok: true, url: `http://localhost:${port}` };
}

// ═══════════════════════════════════════════════════════════════════════════
// Comanda: config
// ═══════════════════════════════════════════════════════════════════════════

function cmdConfig(args) {
  const sub = args[0];

  if (!sub || sub === "--help" || sub === "-h") {
    console.log(`
🏔️  Carpați AI — Config

Utilizare:
  carpati config get <cheie>         Citește o valoare din config
  carpati config set <cheie> <val>   Setează o valoare în config
  carpati config list                Listează toate setările
  carpati config path                Arată calea fișierului de config

Exemple:
  carpati config get provider        → deepseek
  carpati config set language en     → Setează limba pe engleză
  carpati config list                → Afișează toată configurația
  carpati config path                → ~/.carpati/config.json

Fișier config: ${CONFIG_PATH}
`);
    return { ok: true };
  }

  switch (sub) {
    case "get": {
      const key = args[1];
      if (!key) error("Specifică o cheie: carpati config get <cheie>");

      const cfg = getConfig();
      if (key in cfg) {
        console.log(cfg[key]);
        return { ok: true, key, value: cfg[key] };
      } else if (key in (cfg.providers || {})) {
        console.log(JSON.stringify(cfg.providers[key], null, 2));
        return { ok: true, key, value: cfg.providers[key] };
      } else {
        error(`Cheia '${key}' nu există în configurație.`);
      }
      break;
    }

    case "set": {
      const key = args[1];
      const val = args.slice(2).join(" ");
      if (!key) error("Specifică o cheie: carpati config set <cheie> <valoare>");
      if (!val && val !== "") error("Specifică o valoare: carpati config set <cheie> <valoare>");

      const cfg = loadConfig() || { ...DEFAULT_CONFIG };
      // Încearcă conversia la număr/boolean
      if (val === "true") cfg[key] = true;
      else if (val === "false") cfg[key] = false;
      else if (/^\d+$/.test(val)) cfg[key] = parseInt(val);
      else cfg[key] = val;

      saveConfig(cfg);
      log(`✅ ${key} = ${cfg[key]}`);
      return { ok: true, key, value: cfg[key] };
    }

    case "list": {
      const cfg = loadConfig();
      if (!cfg) error("Configurația nu există. Rulează: carpati setup");

      console.log("");
      console.log("🏔️  Configurație Carpați AI");
      console.log("═══════════════════════════");
      console.log("");
      console.log(`  Fișier:   ${CONFIG_PATH}`);
      console.log(`  Versiune: ${cfg.version}`);
      console.log(`  Provider: ${cfg.provider}`);
      console.log(`  Model:    ${cfg.model}`);
      console.log(`  Port:     ${cfg.port}`);
      console.log(`  Limbă:    ${cfg.language}`);
      let channelsDisplay = "";
      if (cfg.channels) {
        if (Array.isArray(cfg.channels)) {
          channelsDisplay = cfg.channels.join(", ");
        } else {
          channelsDisplay = Object.keys(cfg.channels).join(", ");
        }
      }
      console.log(`  Canale:   ${channelsDisplay}`);
      console.log("");
      console.log("  Provideri configurați:");
      if (cfg.providers) {
        for (const [name, p] of Object.entries(cfg.providers)) {
          const hasKey = p.key && p.key.length > 0;
          console.log(`    ${name.padEnd(15)} ${p.url}  ${hasKey ? "🔑" : "⚠️ fără cheie"}`);
        }
      }
      console.log("");
      return { ok: true, config: cfg };
    }

    case "path": {
      console.log(CONFIG_PATH);
      return { ok: true, path: CONFIG_PATH };
    }

    default:
      error(`Subcomandă necunoscută: config ${sub}. Folosește: get, set, list, path`);
  }
}

// ═══════════════════════════════════════════════════════════════════════════
// Comanda: provider
// ═══════════════════════════════════════════════════════════════════════════

async function cmdProvider(args) {
  const sub = args[0];

  if (!sub || sub === "--help" || sub === "-h") {
    console.log(`
🏔️  Carpați AI — Provideri LLM

Utilizare:
  carpati provider add <nume> <url> <cheie>   Adaugă un provider nou
  carpati provider remove <nume>               Elimină un provider
  carpati provider list                        Listează providerii
  carpati provider use <nume>                  Setează provider-ul implicit
  carpati provider test <nume>                 Testează conexiunea la provider

Exemple:
  carpati provider add openai https://api.openai.com/v1 sk-xxx
  carpati provider use deepseek
  carpati provider test ollama
`);
    return { ok: true };
  }

  const cfg = loadConfig() || { ...DEFAULT_CONFIG };

  switch (sub) {
    case "add": {
      const name = args[1];
      const url = args[2];
      const key = args[3] || "";
      if (!name || !url) error("Utilizare: carpati provider add <nume> <url> [cheie]");

      if (!cfg.providers) cfg.providers = {};
      cfg.providers[name] = { url, key };
      saveConfig(cfg);
      log(`✅ Provider '${name}' adăugat.`);
      return { ok: true, name, url };
    }

    case "remove": {
      const name = args[1];
      if (!name) error("Utilizare: carpati provider remove <nume>");

      if (!cfg.providers || !cfg.providers[name]) {
        error(`Provider-ul '${name}' nu există.`);
      }
      delete cfg.providers[name];

      // Dacă era provider-ul implicit, resetează
      if (cfg.provider === name) {
        const remaining = Object.keys(cfg.providers);
        cfg.provider = remaining.length > 0 ? remaining[0] : "deepseek";
        if (!cfg.providers.deepseek) {
          cfg.providers.deepseek = { url: "https://api.deepseek.com/v1", key: "" };
        }
      }

      saveConfig(cfg);
      log(`✅ Provider '${name}' eliminat.`);
      return { ok: true, name };
    }

    case "list": {
      if (!cfg.providers || Object.keys(cfg.providers).length === 0) {
        console.log("Niciun provider configurat.");
        return { ok: true, providers: {} };
      }

      console.log("");
      console.log("🏔️  Provideri LLM configurați");
      console.log("═════════════════════════════");
      console.log("");
      for (const [name, p] of Object.entries(cfg.providers)) {
        const isDefault = name === cfg.provider;
        const hasKey = p.key && p.key.length > 0;
        const marker = isDefault ? " ⭐ (implicit)" : "";
        console.log(`  ${name.padEnd(15)} ${p.url.padEnd(40)} ${hasKey ? "🔑" : "⚠️ fără cheie"}${marker}`);
      }
      console.log("");
      return { ok: true, providers: cfg.providers, default: cfg.provider };
    }

    case "use": {
      const name = args[1];
      if (!name) error("Utilizare: carpati provider use <nume>");

      if (!cfg.providers || !cfg.providers[name]) {
        error(`Provider-ul '${name}' nu există. Adaugă-l mai întâi: carpati provider add ${name} <url> <cheie>`);
      }

      cfg.provider = name;
      saveConfig(cfg);
      log(`✅ Provider implicit setat la '${name}'.`);
      return { ok: true, provider: name };
    }

    case "test": {
      const name = args[1];
      if (!name) error("Utilizare: carpati provider test <nume>");

      if (!cfg.providers || !cfg.providers[name]) {
        error(`Provider-ul '${name}' nu există.`);
      }

      const p = cfg.providers[name];
      log(`Testez conexiunea la '${name}' (${p.url})...`);
      const result = await testProviderConnection(name, p.url, p.key);

      if (result.ok) {
        if (result.status === 401) {
          warn(`Endpoint-ul răspunde dar cheia API pare invalidă (HTTP ${result.status}).`);
        } else {
          log(`✅ Conexiune OK — '${name}' răspunde.`);
        }
      } else {
        error(`❌ Conexiune eșuată: ${result.error || `HTTP ${result.status}`}`);
      }
      return { ok: result.ok, name, result };
    }

    default:
      error(`Subcomandă necunoscută: provider ${sub}. Folosește: add, remove, list, use, test`);
  }
}

// ═══════════════════════════════════════════════════════════════════════════
// Comanda: channels
// ═══════════════════════════════════════════════════════════════════════════

function cmdChannels(args) {
  const sub = args[0];

  if (!sub || sub === "--help" || sub === "-h") {
    console.log(`
🏔️  Carpați AI — Canale

Utilizare:
  carpati channels list              Listează canalele configurate
  carpati channels add <canal>       Adaugă un canal
  carpati channels remove <canal>    Elimină un canal
  carpati channels status            Status conectivitate canale

Canale disponibile: ${SUPPORTED_CHANNELS.join(", ")}

Exemple:
  carpati channels add telegram
  carpati channels list
  carpati channels status
`);
    return { ok: true };
  }

  const cfg = loadConfig() || { ...DEFAULT_CONFIG };

  switch (sub) {
    case "list": {
      const channelsData = cfg.channels || {};
      // Support both old array format and new object format
      const channelEntries = Array.isArray(channelsData)
        ? channelsData.map((ch) => [ch, { enabled: true }])
        : Object.entries(channelsData);

      console.log("");
      console.log("🏔️  Canale configurate");
      console.log("══════════════════════");
      console.log("");
      if (channelEntries.length === 0) {
        console.log("  Niciun canal configurat momentan.");
        console.log("  Adaugă un canal: carpati channels add web");
      } else {
        for (const [ch, chData] of channelEntries) {
          const icon = { whatsapp: "💬", telegram: "✈️", discord: "🎮", web: "🌐" }[ch] || "📡";
          const hasToken = chData && chData.token ? " 🔑" : "";
          console.log(`  ${icon}  ${ch}${hasToken}`);
        }
      }
      console.log("");
      console.log(`  Canale disponibile: ${SUPPORTED_CHANNELS.join(", ")}`);
      console.log("");
      return { ok: true, channels: channelsData };
    }

    case "add": {
      const channel = args[1];
      if (!channel) error(`Utilizare: carpati channels add <canal> (${SUPPORTED_CHANNELS.join("|")})`);

      if (!SUPPORTED_CHANNELS.includes(channel)) {
        error(`Canalul '${channel}' nu este suportat. Canale disponibile: ${SUPPORTED_CHANNELS.join(", ")}`);
      }

      // Convert to object format if needed
      let channelsData = cfg.channels || {};
      if (Array.isArray(channelsData)) {
        const old = channelsData;
        channelsData = {};
        for (const c of old) channelsData[c] = { enabled: true };
      }

      if (channelsData[channel]) {
        warn(`Canalul '${channel}' este deja configurat.`);
        return { ok: true, channel, alreadyExists: true };
      }

      channelsData[channel] = { enabled: true };
      cfg.channels = channelsData;
      saveConfig(cfg);
      log(`✅ Canal '${channel}' adăugat.`);
      return { ok: true, channel };
    }

    case "remove": {
      const channel = args[1];
      if (!channel) error("Utilizare: carpati channels remove <canal>");

      let channelsData = cfg.channels || {};
      if (Array.isArray(channelsData)) {
        const arr = channelsData;
        const idx = arr.indexOf(channel);
        if (idx === -1) error(`Canalul '${channel}' nu este configurat.`);
        arr.splice(idx, 1);
        cfg.channels = arr;
      } else {
        if (!channelsData[channel]) error(`Canalul '${channel}' nu este configurat.`);
        delete channelsData[channel];
        cfg.channels = channelsData;
      }

      saveConfig(cfg);
      log(`✅ Canal '${channel}' eliminat.`);
      return { ok: true, channel };
    }

    case "status": {
      const channels = cfg.channels || [];
      const port = cfg.port || ENGINE_PORT;
      console.log("");
      console.log("🏔️  Status canale");
      console.log("══════════════════");
      console.log("");

      if (channels.length === 0) {
        console.log("  Niciun canal configurat.");
        console.log("");
        return { ok: true, channels: [] };
      }

      for (const ch of channels) {
        const icon = { whatsapp: "💬", telegram: "✈️", discord: "🎮", web: "🌐" }[ch] || "📡";
        // Verifică conectivitatea de bază
        let statusLine = `${icon}  ${ch.padEnd(12)}`;
        if (ch === "web") {
          statusLine += "  ✅ disponibil (web)";
        } else {
          // Pentru canale externe, verificăm dacă există variabilele de mediu necesare
          const envVar = {
            whatsapp: "WHATSAPP_ENABLED",
            telegram: "TELEGRAM_BOT_TOKEN",
            discord: "DISCORD_BOT_TOKEN",
          }[ch];
          if (envVar && process.env[envVar]) {
            statusLine += "  ✅ configurat";
          } else {
            statusLine += "  ⚠️  necesită configurare";
          }
        }
        console.log(`  ${statusLine}`);
      }
      console.log("");
      return { ok: true, channels };
    }

    default:
      error(`Subcomandă necunoscută: channels ${sub}. Folosește: list, add, remove, status`);
  }
}

// ═══════════════════════════════════════════════════════════════════════════
// Comanda: models
// ═══════════════════════════════════════════════════════════════════════════

async function cmdModels(args) {
  const sub = args[0];

  if (!sub || sub === "--help" || sub === "-h") {
    console.log(`
🏔️  Carpați AI — Modele

Utilizare:
  carpati models list              Listează modelele disponibile
  carpati models scan              Scanează pentru modele locale (Ollama)
  carpati models use <model>       Setează modelul implicit

Exemple:
  carpati models list
  carpati models scan
  carpati models use deepseek-chat
`);
    return { ok: true };
  }

  const cfg = loadConfig() || { ...DEFAULT_CONFIG };

  switch (sub) {
    case "list": {
      console.log("");
      console.log("🏔️  Modele disponibile");
      console.log("═══════════════════════");
      console.log(`  Provider curent: ${cfg.provider}`);
      console.log(`  Model curent:    ${cfg.model}`);
      console.log("");

      // Modele cunoscute per provider
      const knownModels = {
        deepseek: ["deepseek-chat", "deepseek-reasoner"],
        ollama: [], // se populează la scan
        openai: ["gpt-4o", "gpt-4o-mini", "gpt-3.5-turbo"],
        groq: ["llama-3.3-70b", "mixtral-8x7b", "gemma2-9b-it"],
      };

      const providerModels = knownModels[cfg.provider] || [];

      // Dacă e ollama, încearcă să facă scan automat
      if (cfg.provider === "ollama") {
        const scanned = await scanOllamaModels();
        if (scanned.length > 0) {
          console.log("  Modele Ollama locale:");
          for (const m of scanned) {
            const marker = m === cfg.model ? " ⭐ (curent)" : "";
            console.log(`    🤖 ${m}${marker}`);
          }
        } else {
          console.log("  ⚠️  Niciun model Ollama găsit local.");
          console.log("  Rulează 'carpati models scan' sau instalează un model cu 'ollama pull <model>'");
        }
      } else if (providerModels.length > 0) {
        console.log(`  Modele ${cfg.provider}:`);
        for (const m of providerModels) {
          const marker = m === cfg.model ? " ⭐ (curent)" : "";
          console.log(`    🤖 ${m}${marker}`);
        }
      } else {
        console.log("  Niciun model predefinit pentru acest provider.");
        console.log("  Specifică manual: carpati models use <model>");
      }

      console.log("");
      return { ok: true, provider: cfg.provider, model: cfg.model };
    }

    case "scan": {
      log("Scanez pentru modele locale...");
      const models = await scanOllamaModels();

      if (models.length === 0) {
        console.log("");
        console.log("  ⚠️  Niciun model Ollama găsit.");
        console.log("  Asigură-te că Ollama rulează: ollama serve");
        console.log("  Instalează un model: ollama pull llama3.2");
        console.log("");
        return { ok: true, models: [] };
      }

      console.log("");
      console.log("🏔️  Modele Ollama descoperite");
      console.log("══════════════════════════════");
      for (const m of models) {
        console.log(`  🤖 ${m}`);
      }
      console.log("");
      console.log(`  Total: ${models.length} modele`);
      console.log(`  Pentru a folosi un model: carpati models use <model>`);
      console.log("");
      return { ok: true, models };
    }

    case "use": {
      const model = args[1];
      if (!model) error("Utilizare: carpati models use <model>");

      cfg.model = model;
      saveConfig(cfg);
      log(`✅ Model implicit setat la '${model}'.`);
      return { ok: true, model };
    }

    default:
      error(`Subcomandă necunoscută: models ${sub}. Folosește: list, scan, use`);
  }
}

/**
 * Scanează modele Ollama locale prin HTTP API
 */
async function scanOllamaModels() {
  return new Promise((resolve) => {
    const req = http.get("http://localhost:11434/api/tags", (res) => {
      let data = "";
      res.on("data", (chunk) => (data += chunk));
      res.on("end", () => {
        try {
          const json = JSON.parse(data);
          const models = (json.models || []).map((m) => m.name);
          resolve(models);
        } catch {
          resolve([]);
        }
      });
    });
    req.on("error", () => resolve([]));
    req.setTimeout(3000, () => {
      req.destroy();
      resolve([]);
    });
  });
}

// ═══════════════════════════════════════════════════════════════════════════
// Comanda: setup (vrăjitor interactiv)
// ═══════════════════════════════════════════════════════════════════════════

async function cmdSetup(args) {
  const existingCfg = loadConfig();
  const rl = readline.createInterface({
    input: process.stdin,
    output: process.stdout,
  });

  const ask = (q) => new Promise((resolve) => rl.question(q, resolve));

  console.log("");
  console.log("╔══════════════════════════════════════════╗");
  console.log("║    🏔️  Carpați AI — Configurare         ║");
  console.log("╚══════════════════════════════════════════╝");
  console.log("");

  if (existingCfg) {
    console.log("⚠️  Există deja o configurație. Noile setări o vor suprascrie.");
    console.log("");
  }

  // Provider
  console.log("📡 Provider LLM");
  console.log("───────────────");
  console.log("  1. DeepSeek (recomandat)");
  console.log("  2. OpenRouter");
  console.log("  3. Anthropic");
  console.log("  4. OpenAI");
  console.log("  5. Google Gemini");
  console.log("  6. Groq");
  console.log("  7. Ollama (local)");
  console.log("  8. Personalizat");
  const providerChoice = await ask("\n  Alege provider-ul [1-8] (implicit: 1): ");
  const choice = parseInt(providerChoice) || 1;

  let provider, model, providerUrl, providerKey;

  switch (choice) {
    case 1:
      provider = "deepseek";
      model = "deepseek-chat";
      providerUrl = "https://api.deepseek.com/v1";
      providerKey = await ask("  Cheie API DeepSeek: ") || "";
      break;
    case 2:
      provider = "openrouter";
      model = "anthropic/claude-sonnet-4";
      providerUrl = "https://openrouter.ai/api/v1";
      providerKey = await ask("  Cheie API OpenRouter: ") || "";
      break;
    case 3:
      provider = "anthropic";
      model = "claude-sonnet-4-20250514";
      providerUrl = "https://api.anthropic.com/v1";
      providerKey = await ask("  Cheie API Anthropic: ") || "";
      break;
    case 4:
      provider = "openai";
      model = "gpt-4o";
      providerUrl = "https://api.openai.com/v1";
      providerKey = await ask("  Cheie API OpenAI: ") || "";
      break;
    case 5:
      provider = "google";
      model = "gemini-2.5-pro";
      providerUrl = "https://generativelanguage.googleapis.com/v1beta/openai";
      providerKey = await ask("  Cheie API Google: ") || "";
      break;
    case 6:
      provider = "groq";
      model = "llama-3.3-70b-versatile";
      providerUrl = "https://api.groq.com/openai/v1";
      providerKey = await ask("  Cheie API Groq: ") || "";
      break;
    case 7:
      provider = "ollama";
      model = "gemma2:9b";
      providerUrl = await ask("  URL Ollama (implicit: http://localhost:11434/v1): ") || "http://localhost:11434/v1";
      providerKey = "";
      break;
    case 8:
      provider = await ask("  Nume provider: ") || "custom";
      model = await ask("  Model implicit: ") || "default";
      providerUrl = await ask("  URL API: ") || "http://localhost:11434/v1";
      providerKey = await ask("  Cheie API (opțional): ") || "";
      break;
    default:
      provider = "deepseek";
      model = "deepseek-chat";
      providerUrl = "https://api.deepseek.com/v1";
      providerKey = "";
  }

  // Port
  console.log("");
  const portInput = await ask(`🔌 Port engine (implicit: ${ENGINE_PORT}): `);
  const port = parseInt(portInput) || ENGINE_PORT;

  // Limbă
  console.log("");
  console.log("🌍 Limbă");
  console.log("───────");
  console.log("  ro — Română (implicit)");
  console.log("  en — Engleză");
  const langInput = await ask("  Alege limba [ro/en] (implicit: ro): ");
  const language = langInput.toLowerCase() === "en" ? "en" : "ro";

  // Canale
  console.log("");
  console.log("📡 Canale");
  console.log("────────");
  console.log("  Bifează canalele dorite (separate prin virgulă):");
  console.log("  web, telegram, discord, whatsapp");
  const channelsInput = await ask("  Canale (implicit: web): ");
  const channelNames = channelsInput
    ? channelsInput.split(",").map((s) => s.trim()).filter((c) => SUPPORTED_CHANNELS.includes(c))
    : ["web"];
  if (channelNames.length === 0) channelNames.push("web");

  // Cere token-uri pentru canalele care necesită
  const channels = {};
  for (const ch of channelNames) {
    channels[ch] = { enabled: true };
    if (ch === "telegram") {
      channels[ch].token = await ask(`  Token Bot Telegram (obține de la @BotFather): `) || "";
    } else if (ch === "discord") {
      channels[ch].token = await ask(`  Token Bot Discord (din Developer Portal): `) || "";
    } else if (ch === "whatsapp") {
      console.log("  ⚠️ WhatsApp necesită Business API — configurează manual în ~/.carpati/config.json");
      channels[ch].token = "";
    }
  }

  rl.close();

  // Construiește și salvează configurația
  const config = {
    version: VERSION,
    provider,
    model,
    port,
    language,
    channels,
    providers: {
      ...(existingCfg ? existingCfg.providers : DEFAULT_CONFIG.providers),
      [provider]: { url: providerUrl, key: providerKey },
    },
  };

  ensureDir(CARPATI_DIR);
  saveConfig(config);

  console.log("");
  console.log("✅ Configurare salvată cu succes!");
  console.log(`   Fișier: ${CONFIG_PATH}`);
  console.log(`   Provider: ${provider}`);
  console.log(`   Model: ${model}`);
  console.log(`   Port: ${port}`);
  console.log(`   Canale: ${channels.join(", ")}`);
  console.log("");
  console.log("Pentru a porni engine-ul: carpati start");
  console.log("");

  return { ok: true, config };
}

// ═══════════════════════════════════════════════════════════════════════════
// Comanda: doctor (diagnosticare)
// ═══════════════════════════════════════════════════════════════════════════

async function cmdDoctor(args) {
  console.log("");
  console.log("🩺  Carpați AI — Diagnosticare");
  console.log("══════════════════════════════");
  console.log("");

  const results = [];
  let ok = true;

  function check(name, testFn) {
    return async () => {
      try {
        const r = await testFn();
        results.push({ name, status: r ? "✅" : "❌", detail: r === true ? "OK" : r || "Eșuat" });
        if (!r) ok = false;
      } catch (e) {
        results.push({ name, status: "❌", detail: e.message });
        ok = false;
      }
    };
  }

  // 1. Node.js version
  await check("Node.js", async () => {
    const v = process.version;
    const major = parseInt(v.slice(1).split(".")[0]);
    return major >= 18 ? `v${v} (≥18 ✅)` : `v${v} (necesită ≥18)`;
  })();

  // 2. Config file
  await check("Fișier config", async () => {
    if (!fs.existsSync(CONFIG_PATH)) return "Nu există — rulează carpati setup";
    try {
      JSON.parse(fs.readFileSync(CONFIG_PATH, "utf-8"));
      return `Prezent: ${CONFIG_PATH}`;
    } catch {
      return "Corupt — șterge și rulează carpati setup";
    }
  })();

  // 3. Config directory writable
  await check("Director ~/.carpati", async () => {
    ensureDir(CARPATI_DIR);
    const testFile = path.join(CARPATI_DIR, ".doctor-test");
    try {
      fs.writeFileSync(testFile, "test");
      fs.unlinkSync(testFile);
      return "Scriere OK";
    } catch {
      return "Nu am permisiune de scriere";
    }
  })();

  // 4. Python disponibil
  await check("Python", async () => {
    const py = findPython();
    if (!py) return "Python 3 nu e instalat";
    const ver = execSync(`${py} --version`, { encoding: "utf-8" }).trim();
    return ver;
  })();

  // 5. Engine port disponibil
  await check("Port engine", async () => {
    const cfg = loadConfig();
    const port = (cfg && cfg.port) || ENGINE_PORT;
    const running = await isEngineRunning(port);
    if (running) return `Port ${port}: engine rulează ✅`;
    // Verifică dacă portul e liber
    return new Promise((resolve) => {
      const srv = require("net").createServer();
      srv.listen(port, "127.0.0.1", () => {
        srv.close(() => resolve(`Port ${port}: liber ✅`));
      });
      srv.on("error", () => resolve(`Port ${port}: ocupat de alt proces ⚠️`));
    });
  })();

  // 6. Ollama (dacă e configurat)
  const cfg = loadConfig();
  await check("Ollama", async () => {
    return new Promise((resolve) => {
      const req = http.get("http://localhost:11434/api/tags", (res) => {
        let data = "";
        res.on("data", (chunk) => (data += chunk));
        res.on("end", () => {
          try {
            const j = JSON.parse(data);
            resolve(`${(j.models || []).length} modele locale`);
          } catch {
            resolve("Răspunde dar răspuns neașteptat");
          }
        });
      });
      req.on("error", () => resolve("Nu rulează / nu e instalat"));
      req.setTimeout(3000, () => {
        req.destroy();
        resolve("Timeout — nu rulează");
      });
    });
  })();

  // 7. Provider connectivity
  if (cfg && cfg.providers && cfg.provider) {
    const p = cfg.providers[cfg.provider];
    if (p) {
      await check(`Provider ${cfg.provider}`, async () => {
        const result = await testProviderConnection(cfg.provider, p.url, p.key);
        if (result.ok) {
          return result.status === 401 ? "Răspunde (verifică cheia API)" : "Conectat ✅";
        }
        return result.error || "Nu răspunde";
      })();
    }
  }

  // 8. Engine script
  await check("Script engine", async () => {
    const engineScript = path.join(PKG_DIR, "engine", "main.py");
    if (fs.existsSync(engineScript)) return "Prezent ✅";
    return `Lipsește: ${engineScript}`;
  })();

  // Afișează rezultatele
  for (const r of results) {
    console.log(`  ${r.status}  ${r.name.padEnd(20)} ${r.detail}`);
  }

  console.log("");
  if (ok) {
    console.log("✅ Toate verificările au trecut! Poți porni engine-ul: carpati start");
  } else {
    console.log("⚠️  Unele verificări au eșuat. Rezolvă problemele de mai sus.");
  }
  console.log("");

  return { ok, results };
}

// ═══════════════════════════════════════════════════════════════════════════
// Comanda: tui (Terminal UI Dashboard)
// ═══════════════════════════════════════════════════════════════════════════

async function cmdTui(args) {
  const cfg = loadConfig();
  const port = (cfg && cfg.port) || ENGINE_PORT;

  console.log("");
  console.log("╔══════════════════════════════════════════════════════╗");
  console.log("║          🏔️  Carpați AI — Dashboard TUI            ║");
  console.log("╚══════════════════════════════════════════════════════╝");
  console.log("");

  // Verifică dacă engine-ul rulează
  const running = await isEngineRunning(port);

  // Afișează informațiile curente
  console.log("┌─ Status ──────────────────────────────────────────┐");
  console.log(`│  Versiune:   ${(cfg && cfg.version || "—").padEnd(40)}│`);
  console.log(`│  Engine:     ${(running ? "✅ rulează" : "❌ oprit").padEnd(40)}│`);
  console.log(`│  Port:       ${String(port).padEnd(40)}│`);
  console.log(`│  Provider:   ${((cfg && cfg.provider) || "—").padEnd(40)}│`);
  console.log(`│  Model:      ${((cfg && cfg.model) || "—").padEnd(40)}│`);
  console.log(`│  Canale:     ${((cfg && (cfg.channels || []).join(", ")) || "—").padEnd(40)}│`);
  console.log(`│  Config:     ${CONFIG_PATH.padEnd(40)}│`);
  console.log("└────────────────────────────────────────────────────┘");
  console.log("");

  if (running) {
    // Afișează un stream live de status (polling la fiecare 2 secunde)
    let refreshCount = 0;
    const maxRefreshes = args.includes("--watch") ? Infinity : 1;

    const refresh = async () => {
      refreshCount++;
      try {
        const detail = await new Promise((resolve, reject) => {
          const req = http.get(`http://localhost:${port}/status`, (res) => {
            let data = "";
            res.on("data", (chunk) => (data += chunk));
            res.on("end", () => {
              try { resolve(JSON.parse(data)); } catch { resolve(null); }
            });
          });
          req.on("error", reject);
          req.setTimeout(2000, () => { req.destroy(); resolve(null); });
        });

        if (detail) {
          console.log("┌─ Detalii live ─────────────────────────────────────┐");
          if (detail.skills_loaded !== undefined) console.log(`│  Skills:     ${String(detail.skills_loaded).padEnd(40)}│`);
          if (detail.agent_state) console.log(`│  Agent:      ${detail.agent_state.padEnd(40)}│`);
          if (detail.uptime) console.log(`│  Uptime:     ${String(Math.round(detail.uptime) + "s").padEnd(40)}│`);
          if (detail.memory_usage) console.log(`│  Memorie:    ${detail.memory_usage.padEnd(40)}│`);
          console.log("└────────────────────────────────────────────────────┘");
        }
      } catch {}
    };

    await refresh();

    if (args.includes("--watch")) {
      console.log("");
      console.log("  🔄  Monitorizare activă — CTRL+C pentru a ieși");
      console.log("");
      const interval = setInterval(async () => {
        process.stdout.write("\x1b[6A\x1b[J"); // Șterge ultimele 6 linii
        await refresh();
      }, 3000);

      // Cleanup la exit
      const cleanup = () => { clearInterval(interval); process.exit(0); };
      process.on("SIGINT", cleanup);
      process.on("SIGTERM", cleanup);

      // Ține procesul alive
      await new Promise(() => {});
    }
  } else {
    console.log("┌─ Acțiuni rapide ───────────────────────────────────┐");
    console.log("│  carpati start     Pornește engine-ul              │");
    console.log("│  carpati setup     Rulează vrăjitorul de setup     │");
    console.log("│  carpati doctor    Diagnosticare sistem            │");
    console.log("│  carpati help      Ajutor complet                  │");
    console.log("└────────────────────────────────────────────────────┘");
    console.log("");
  }

  return { ok: true, running, config: cfg };
}

// ═══════════════════════════════════════════════════════════════════════════
// Comanda: help
// ═══════════════════════════════════════════════════════════════════════════

function cmdHelp(args) {
  const topic = args[0];

  switch (topic) {
    case "start":
      console.log(`
🏔️  carpati start — Pornește engine-ul + WebChat UI

Pornește motorul AI Carpați și interfața WebChat.
Dacă engine-ul rulează deja, afișează un mesaj informativ.

Utilizare:
  carpati start

Detalii:
  - Pornește engine-ul Python pe portul configurat (implicit 5001)
  - Instalează automat dependențele Python necesare
  - WebChat disponibil la http://localhost:<port>
`);
      break;

    case "stop":
      console.log(`
🏔️  carpati stop — Oprește engine-ul

Oprește motorul AI Carpați. Încearcă mai întâi un shutdown
grațios, apoi forțează oprirea dacă e necesar.

Utilizare:
  carpati stop
`);
      break;

    case "status":
      console.log(`
🏔️  carpati status — Status engine + canale

Afișează starea curentă a sistemului: versiune, provider,
model, canale configurate, și status engine.

Utilizare:
  carpati status
`);
      break;

    case "chat":
      console.log(`
🏔️  carpati chat — Deschide WebChat în browser

Deschide interfața WebChat în browser-ul implicit.

Utilizare:
  carpati chat

Notă: Engine-ul trebuie să ruleze (carpati start).
`);
      break;

    case "config":
      console.log(`
🏔️  carpati config — Gestionare configurație

Subcomenzi:
  carpati config get <cheie>         Citește o valoare
  carpati config set <cheie> <val>   Setează o valoare
  carpati config list                Listează toate setările
  carpati config path                Arată calea fișierului config

Fișier config: ${CONFIG_PATH}
`);
      break;

    case "provider":
      console.log(`
🏔️  carpati provider — Gestionare provideri LLM

Subcomenzi:
  carpati provider add <nume> <url> <cheie>   Adaugă provider
  carpati provider remove <nume>               Elimină provider
  carpati provider list                        Listează providerii
  carpati provider use <nume>                  Setează implicit
  carpati provider test <nume>                 Testează conexiunea
`);
      break;

    case "channels":
      console.log(`
🏔️  carpati channels — Gestionare canale

Subcomenzi:
  carpati channels list              Listează canalele
  carpati channels add <canal>       Adaugă canal
  carpati channels remove <canal>    Elimină canal
  carpati channels status            Status conectivitate

Canale: ${SUPPORTED_CHANNELS.join(", ")}
`);
      break;

    case "models":
      console.log(`
🏔️  carpati models — Descoperire modele

Subcomenzi:
  carpati models list              Listează modele disponibile
  carpati models scan              Scanează modele locale (Ollama)
  carpati models use <model>       Setează modelul implicit
`);
      break;

    case "setup":
      console.log(`
🏔️  carpati setup — Vrăjitor interactiv de configurare

Pornește un vrăjitor interactiv care te ghidează prin:
  - Alegerea provider-ului LLM
  - Configurarea cheilor API
  - Selectarea canalelor
  - Setări de limbă și port

Utilizare:
  carpati setup
`);
      break;

    case "doctor":
      console.log(`
🏔️  carpati doctor — Diagnosticare sistem

Rulează o serie de verificări pentru a diagnostica
problemele de configurare și mediu:
  - Versiune Node.js
  - Fișier configurare
  - Permisiuni director
  - Disponibilitate Python
  - Port engine
  - Conexiune Ollama
  - Conectivitate provider

Utilizare:
  carpati doctor
`);
      break;

    case "tui":
      console.log(`
🏔️  carpati tui — Dashboard în terminal

Afișează un dashboard cu statusul curent al sistemului.
Cu opțiunea --watch, monitorizează în timp real.

Utilizare:
  carpati tui              Dashboard one-shot
  carpati tui --watch      Monitorizare live (CTRL+C pentru a ieși)
`);
      break;

    default:
      // Help general
      console.log(`
╔══════════════════════════════════════════════════════════════╗
║               🏔️  Carpați AI v${VERSION.padEnd(32)}║
║          Agent inteligent pentru România                     ║
╚══════════════════════════════════════════════════════════════╝

Comenzi:
  carpati start          Pornește engine-ul + WebChat UI
  carpati stop           Oprește engine-ul
  carpati status         Status engine + canale
  carpati chat           Deschide WebChat în browser

  carpati config         Gestionare configurație
  carpati provider       Gestionare provideri LLM
  carpati channels       Gestionare canale
  carpati models         Descoperire modele

  carpati setup          Vrăjitor interactiv de configurare
  carpati doctor         Diagnosticare sistem
  carpati tui            Dashboard în terminal
  carpati help           Acest mesaj de ajutor

Ajutor detaliat:
  carpati help <comandă>       (ex: carpati help config)

Mediu:
  CARPATI_PORT=<port>          Port engine (implicit: 5001)
  DEEPSEEK_API_KEY=<cheie>     Cheie API DeepSeek
  OLLAMA_HOST=<url>            Host Ollama (implicit: localhost)

Config:  ${CONFIG_PATH}
Versiune: ${VERSION}
`);
  }

  return { ok: true };
}

// ═══════════════════════════════════════════════════════════════════════════
// Router principal
// ═══════════════════════════════════════════════════════════════════════════

/**
 * Parsează argumentele CLI și direcționează către comanda corectă.
 *
 * @param {string[]} argv - Argumentele (implicit process.argv.slice(2))
 * @returns {Promise<object>} Rezultatul execuției
 */
async function runCommand(argv) {
  const args = argv || process.argv.slice(2);
  const cmd = args[0] || "help";
  const rest = args.slice(1);

  switch (cmd) {
    case "start":
      return await cmdStart(rest);
    case "stop":
      return await cmdStop(rest);
    case "status":
      return await cmdStatus(rest);
    case "chat":
      return await cmdChat(rest);
    case "config":
      return cmdConfig(rest);
    case "provider":
      return await cmdProvider(rest);
    case "channels":
      return cmdChannels(rest);
    case "models":
      return await cmdModels(rest);
    case "setup":
      return await cmdSetup(rest);
    case "doctor":
      return await cmdDoctor(rest);
    case "tui":
      return await cmdTui(rest);
    case "help":
    case "--help":
    case "-h":
      return cmdHelp(rest);
    default:
      console.log(`❌  Comandă necunoscută: ${cmd}`);
      console.log("");
      cmdHelp([]);
      process.exit(1);
  }
}

// ═══════════════════════════════════════════════════════════════════════════
// Entry point
// ═══════════════════════════════════════════════════════════════════════════

if (require.main === module) {
  runCommand().catch((e) => {
    console.error(`❌  Eroare: ${e.message}`);
    process.exit(1);
  });
}

// ═══════════════════════════════════════════════════════════════════════════
// Exporturi pentru utilizare programatică (require)
// ═══════════════════════════════════════════════════════════════════════════

module.exports = {
  // Funcția principală
  runCommand,

  // Comenzi individuale
  cmdStart,
  cmdStop,
  cmdStatus,
  cmdChat,
  cmdConfig,
  cmdProvider,
  cmdChannels,
  cmdModels,
  cmdSetup,
  cmdDoctor,
  cmdTui,
  cmdHelp,

  // Helpers
  loadConfig,
  saveConfig,
  getConfig,
  isEngineRunning,
  findPython,
  openBrowser,
  testProviderConnection,
  scanOllamaModels,
  ensureDir,

  // Constante
  CARPATI_DIR,
  CONFIG_PATH,
  ENGINE_PORT,
  VERSION,
  DEFAULT_CONFIG,
  SUPPORTED_CHANNELS,
};
