/**
 * 🏔️ Carpați AI — Gateway WebSocket
 *
 * Control plane pentru canale (WhatsApp, Telegram, Discord, SMS, Web),
 * sesiuni, rutare agenți, și integrare cu engine-ul Python.
 */

const { WebSocketServer } = require("ws");
const http = require("http");

const PORT = process.env.CARPATI_PORT || 1989;
const ENGINE_PORT = process.env.ENGINE_PORT || 5001;

class CarpatiGateway {
  constructor() {
    this.agents = new Map(); // session_id -> agent state
    this.channels = new Map(); // channel_name -> connection
    this.sessions = new Map(); // session_id -> message history
  }

  async start() {
    const server = http.createServer((req, res) => {
      if (req.url === "/health") {
        res.writeHead(200, { "Content-Type": "application/json" });
        res.end(JSON.stringify({
          status: "ok",
          version: "0.1.0",
          channels: Array.from(this.channels.keys()),
          sessions: this.sessions.size,
        }));
      }
    });

    const wss = new WebSocketServer({ server });

    wss.on("connection", (ws) => {
      console.log("🦞 Conexiune nouă — Carpați AI");

      ws.on("message", async (data) => {
        const msg = JSON.parse(data.toString());
        await this.handleMessage(ws, msg);
      });

      ws.send(JSON.stringify({
        type: "welcome",
        message: "🏔️ Bun venit la Carpați AI!",
        version: "0.1.0",
      }));
    });

    server.listen(PORT, () => {
      console.log(`🏔️ Carpați AI Gateway pornit pe ws://localhost:${PORT}`);
    });
  }

  async handleMessage(ws, msg) {
    const { type, session_id, channel, content } = msg;

    switch (type) {
      case "message":
        await this.processMessage(session_id, channel, content, ws);
        break;
      case "channel.connect":
        await this.connectChannel(channel, ws);
        break;
      case "agent.status":
        this.sendAgentStatus(session_id, ws);
        break;
      default:
        ws.send(JSON.stringify({ type: "error", error: `Tip necunoscut: ${type}` }));
    }
  }

  async processMessage(sessionId, channel, content, ws) {
    // Salvează mesajul în sesiune
    if (!this.sessions.has(sessionId)) {
      this.sessions.set(sessionId, []);
    }
    this.sessions.get(sessionId).push({
      role: "user",
      content,
      timestamp: Date.now(),
    });

    // Forward către engine-ul Python
    const response = await this.callEngine(sessionId, channel, content);

    ws.send(JSON.stringify({
      type: "response",
      session_id: sessionId,
      content: response,
    }));
  }

  async callEngine(sessionId, channel, content) {
    try {
      const resp = await fetch(`http://localhost:${ENGINE_PORT}/agent/turn`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: sessionId,
          channel,
          messages: this.sessions.get(sessionId) || [],
        }),
      });
      const data = await resp.json();
      return data.response;
    } catch (e) {
      return `Eroare la engine: ${e.message}`;
    }
  }

  async connectChannel(channel, ws) {
    console.log(`📡 Conectare canal: ${channel}`);

    const channelHandlers = {
      whatsapp: () => this.connectWhatsApp(),
      telegram: () => this.connectTelegram(),
      discord: () => this.connectDiscord(),
      web: () => "web_pending",
    };

    const handler = channelHandlers[channel];
    if (!handler) {
      ws.send(JSON.stringify({
        type: "error",
        error: `Canalul '${channel}' nu e suportat încă`,
      }));
      return;
    }

    try {
      const result = await handler();
      this.channels.set(channel, { connected: true, data: result });
      ws.send(JSON.stringify({
        type: "channel.connected",
        channel,
        data: result,
      }));
    } catch (e) {
      ws.send(JSON.stringify({
        type: "channel.error",
        channel,
        error: e.message,
      }));
    }
  }

  async connectWhatsApp() {
    // TODO: Baileys WhatsApp Web integration
    return { status: "scan_qr", message: "Scanează codul QR pentru WhatsApp" };
  }

  async connectTelegram() {
    // TODO: grammY Telegram bot integration
    return { status: "token_required", message: "Configurează TELEGRAM_BOT_TOKEN" };
  }

  async connectDiscord() {
    // TODO: discord.js integration
    return { status: "token_required", message: "Configurează DISCORD_BOT_TOKEN" };
  }

  sendAgentStatus(sessionId, ws) {
    ws.send(JSON.stringify({
      type: "agent.status",
      session_id: sessionId,
      status: "idle",
      memory_usage: "0%",
      uptime: process.uptime(),
    }));
  }
}

// Pornește gateway-ul direct dacă e rulat ca main
if (require.main === module) {
  const gateway = new CarpatiGateway();
  gateway.start().catch(console.error);
}

module.exports = { CarpatiGateway };
