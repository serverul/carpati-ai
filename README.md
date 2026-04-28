# 🏔️ Carpați AI — Agent Inteligența Artificială pentru România

Agent AI personal și business, creat pentru piața românească.
Rulează local, vorbește românește, se integrează cu servicii românești.

## 🧬 ADN

| Părinte | Ce moștenim |
|---|---|
| **OpenClaw** | Gateway, canale (WhatsApp/Telegram/Discord), Voice, Mobile Nodes |
| **Hermes** | Skills engine, Mem0 memory, Session search, Subagents, Python execution |

## 🚀 Quick Start

```bash
# Instalare
curl -fsSL https://install.carpati.ai | sh

# Pornește gateway-ul (WebSocket pe port 1989)
carpati gateway start

# Conectează canale
carpati channels add whatsapp    # WhatsApp — QR scan
carpati channels add telegram    # Telegram — token bot
```

## 🏗️ Structură

```
carpati-ai/
├── engine/            # Python — AI engine (fork Hermes)
│   ├── skills/        # 150+ skills organizate
│   ├── memory/        # Mem0 + file-based memory
│   ├── tools/         # Tool registry + execution
│   └── providers/     # LLM provider manager
├── gateway/           # Node.js — WebSocket Gateway
│   ├── channels/      # WhatsApp, Telegram, Messenger, SMS
│   ├── sessions/      # Session management
│   └── routes/        # Agent routing
├── integrations/      # Plugin-uri românești
│   ├── anaf/          # e-Factura, SPV
│   ├── smartbill/     # Facturare
│   ├── fancourier/    # Curierat
│   └── mobilpay/      # Plăți online
└── docs/              # Documentație (română + engleză)
```

## 💰 Prețuri

| Plan | Preț (RON/lună) | Canale | Integrări | Suport |
|---|---|---|---|---|
| **Micro** | 49 | 1 | — | Community |
| **Pro** | 199 | 5 | Facturi, Curier, Plăți | Email |
| **Enterprise** | 499 | Nelimitat | Custom + On-premise | Prioritar 24/7 |

## 🌍 Integrări

- 📄 **ANAF** — e-Factura, D112, SPV
- 📊 **SmartBill / SAGA** — Contabilitate
- 📦 **FAN Courier / Sameday** — Curierat
- 💳 **Netopia / MobilPay** — Plăți
- 📅 **Calendra** — Programări online
- 💼 **eJobs / BestJobs** — Recrutare
- 📱 **WhatsApp Business API** — #1 canal în România

## 🔧 Tech Stack

- **Runtime:** Node.js 22+ (gateway) + Python 3.11+ (engine)
- **LLM Default:** DeepSeek-V3 (cel mai bun raport calitate/preț)
- **LLM Local:** Gemma 4 9B (rulează pe RPi 5, GDPR)
- **Memory:** Mem0 (vector) + ChromaDB (documente)
- **Deployment:** Docker Compose (1-click) sau bare-metal

## 📅 Roadmap

- [x] Research & Analiză
- [ ] Săpt. 1: Fork Hermes engine + core skills
- [ ] Săpt. 2: Gateway Node.js + WhatsApp/Telegram
- [ ] Săpt. 3: Integrări RO (ANAF, SmartBill, FAN Courier)
- [ ] Săpt. 4: On-premise RPi image + Docker
- [ ] Săpt. 5: Landing page + docs RO
- [ ] Săpt. 6: Beta cu clienți reali

## 📜 Licență

MIT © 2026 Carpați AI
