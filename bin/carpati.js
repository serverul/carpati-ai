#!/usr/bin/env node
/**
 * 🏔️ Carpați AI — CLI principal
 *
 * Instalare:
 *   npm install -g carpati-ai
 *
 * Comenzi:
 *   carpati start        Pornește engine-ul + WebChat UI
 *   carpati setup        Configurare interactivă
 *   carpati status       Status engine + canale
 *   carpati chat         WebChat în browser
 *   carpati --help       Ajutor
 */

const { execSync, spawn, exec } = require("child_process");
const http = require("http");
const path = require("path");
const fs = require("fs");
const os = require("os");

const CARPATI_DIR = path.join(os.homedir(), ".carpati");
const ENGINE_PORT = process.env.CARPATI_PORT || 5001;
const PKG_DIR = path.resolve(__dirname, "..");

// ═══════════════════════════════════════════════════════════════════════
// Helpers
// ═══════════════════════════════════════════════════════════════════════

function log(msg) {
  console.log(`🏔️ ${msg}`);
}

function error(msg) {
  console.error(`❌ ${msg}`);
  process.exit(1);
}

function ensureDir(dir) {
  if (!fs.existsSync(dir)) {
    fs.mkdirSync(dir, { recursive: true });
  }
}

function isEngineRunning() {
  return new Promise((resolve) => {
    const req = http.get(`http://localhost:${ENGINE_PORT}/health`, (res) => {
      resolve(res.statusCode === 200);
    });
    req.on("error", () => resolve(false));
    req.setTimeout(2000, () => { req.destroy(); resolve(false); });
  });
}

function findPython() {
  // Try Python from venv first (where Hermes/OpenClaw Python lives)
  const venvPython = path.join(os.homedir(), ".hermes", "hermes-agent", "venv", "bin", "python3");
  if (fs.existsSync(venvPython)) return venvPython;

  // Try system python3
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

// ═══════════════════════════════════════════════════════════════════════
// Commands
// ═══════════════════════════════════════════════════════════════════════

async function cmdStart() {
  const running = await isEngineRunning();
  if (running) {
    log(`Engine deja rulează pe port ${ENGINE_PORT}`);
    log(`WebChat: http://localhost:${ENGINE_PORT}`);
    return;
  }

  const python = findPython();
  if (!python) {
    error("Python nu e instalat. Instalează Python 3.11+");
  }

  // Verifică dependențe Python
  log("Verific dependențe Python...");
  ensureDir(CARPATI_DIR);
  try {
    execSync(`${python} -c "import yaml, aiohttp"`, { stdio: "ignore" });
  } catch {
    log("Instalez pyyaml, aiohttp...");
    execSync(`${python} -m pip install --user -q pyyaml aiohttp`, { stdio: "inherit" });
  }

  // Pornește engine-ul Python ca proces separat
  const engineScript = path.join(PKG_DIR, "engine", "main.py");
  log("Pornește engine-ul...");

  const proc = spawn(python, [engineScript], {
    detached: true,
    stdio: "ignore",
    env: { ...process.env, CARPATI_ENGINE_PORT: String(ENGINE_PORT) },
  });
  proc.unref();

  // Așteaptă să pornească
  for (let i = 0; i < 15; i++) {
    await new Promise((r) => setTimeout(r, 1000));
    if (await isEngineRunning()) {
      log(`✅ Engine pornit pe http://localhost:${ENGINE_PORT}`);
      log(`🌐 WebChat: http://localhost:${ENGINE_PORT}`);
      return;
    }
    process.stdout.write(".");
  }

  error("Engine-ul nu a pornit. Verifică log-urile.");
}

async function cmdStatus() {
  const running = await isEngineRunning();

  if (running) {
    log("Engine: ✅ rulează");

    // Get detailed status
    const status = await new Promise((resolve) => {
      http.get(`http://localhost:${ENGINE_PORT}/status`, (res) => {
        let data = "";
        res.on("data", (chunk) => (data += chunk));
        res.on("end", () => resolve(JSON.parse(data)));
      }).on("error", () => resolve(null));
    });

    if (status) {
      log(`Skills: ${status.skills_loaded} încărcate`);
      log(`Agent: ${status.agent_state}`);
    }
  } else {
    log("Engine: ❌ nu rulează");
    log("Pornește cu: carpati start");
  }
}

function cmdSetup() {
  log("Configurare Carpați AI...\n");

  ensureDir(CARPATI_DIR);

  const configPath = path.join(CARPATI_DIR, "config.json");
  const config = {
    provider: process.env.CARPATI_PROVIDER || "deepseek",
    model: process.env.DEEPSEEK_MODEL || "deepseek-chat",
    channels: ["web"],
    language: "ro",
    version: require(path.join(PKG_DIR, "package.json")).version,
  };

  fs.writeFileSync(configPath, JSON.stringify(config, null, 2));
  log(`✅ Config salvat în ${configPath}`);
  log("\nPentru a porni: carpati start");
}

function cmdChat() {
  const { exec } = require("child_process");
  const platform = process.platform;

  const url = `http://localhost:${ENGINE_PORT}`;

  if (platform === "darwin") {
    exec(`open "${url}"`);
  } else if (platform === "linux") {
    exec(`xdg-open "${url}" 2>/dev/null || sensible-browser "${url}" 2>/dev/null || echo "Deschide: ${url}"`);
  } else {
    console.log(`Deschide în browser: ${url}`);
  }
}

// ═══════════════════════════════════════════════════════════════════════
// Main
// ═══════════════════════════════════════════════════════════════════════

function showHelp() {
  console.log(`
🏔️ Carpați AI — Agent inteligent pentru România

Comenzi:
  carpati start        Pornește engine-ul + WebChat UI
  carpati status       Status engine + canale
  carpati setup        Configurare interactivă
  carpati chat         Deschide WebChat în browser

Exemple:
  carpati start        # Pornește pe port 5001
  carpati status       # Verifică starea

Mediu:
  CARPATI_PORT=5001         Port engine (default: 5001)
  DEEPSEEK_API_KEY=sk-...   Cheie DeepSeek (opțional)
  OLLAMA_HOST=http://...    Host Ollama (default: local)

`);
}

async function main() {
  const args = process.argv.slice(2);
  const cmd = args[0] || "help";

  ensureDir(CARPATI_DIR);

  switch (cmd) {
    case "start":
      await cmdStart();
      break;
    case "status":
      await cmdStatus();
      break;
    case "setup":
      cmdSetup();
      break;
    case "chat":
      cmdChat();
      break;
    case "help":
    case "--help":
    case "-h":
      showHelp();
      break;
    default:
      console.log(`Comandă necunoscută: ${cmd}`);
      showHelp();
      process.exit(1);
  }
}

main().catch((e) => error(e.message));
