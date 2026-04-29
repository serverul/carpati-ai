#!/usr/bin/env python3
"""
🏔️ Carpați AI — Server principal

Pornește engine-ul Python + servește WebChat UI.
Comunică cu gateway-ul Node.js prin WebSocket.
"""

import asyncio
import json
import os
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from engine import CarpatiAgent, AgentContext, Message

AGENT = None
WEBCHAT_HTML = None
ENGINE_CONFIG = {}


def load_carpati_config():
    """Încarcă configurația din ~/.carpati/config.json și o injectează în env vars."""
    global ENGINE_CONFIG

    config_paths = [
        Path.home() / ".carpati" / "config.json",
        Path(__file__).parent.parent / "config.json",
    ]

    for cfg_path in config_paths:
        if cfg_path.exists():
            try:
                ENGINE_CONFIG = json.loads(cfg_path.read_text())
                break
            except (json.JSONDecodeError, IOError):
                continue

    if not ENGINE_CONFIG:
        ENGINE_CONFIG = {}
        return

    # Inject API keys as env vars for ProviderManager
    providers = ENGINE_CONFIG.get("providers", {})
    for name, pdata in providers.items():
        api_key = pdata.get("key", "")
        if api_key:
            env_map = {
                "deepseek": "DEEPSEEK_API_KEY",
                "openai": "OPENAI_API_KEY",
                "anthropic": "ANTHROPIC_API_KEY",
                "google": "GOOGLE_API_KEY",
                "groq": "GROQ_API_KEY",
                "openrouter": "OPENROUTER_API_KEY",
                "xai": "XAI_API_KEY",
                "together": "TOGETHER_API_KEY",
                "mistral": "MISTRAL_API_KEY",
                "perplexity": "PERPLEXITY_API_KEY",
                "cohere": "COHERE_API_KEY",
                "minimax": "MINIMAX_API_KEY",
                "replicate": "REPLICATE_API_KEY",
                "fireworks": "FIREWORKS_API_KEY",
            }
            var_name = env_map.get(name)
            if var_name:
                os.environ[var_name] = api_key

            # Also set generic CARPATI_PROVIDER vars
            name_upper = name.upper()
            if f"{name_upper}_API_KEY" not in os.environ:
                os.environ[f"{name_upper}_API_KEY"] = api_key
            os.environ[f"{name_upper}_BASE_URL"] = pdata.get("url", "")

    # Set default provider and model
    default_provider = ENGINE_CONFIG.get("provider", "deepseek")
    default_model = ENGINE_CONFIG.get("model", "deepseek-chat")
    os.environ.setdefault("CARPATI_PROVIDER", default_provider)
    os.environ.setdefault("CARPATI_MODEL", default_model)

    # Set channel tokens
    channels = ENGINE_CONFIG.get("channels", {})
    if isinstance(channels, dict):
        for ch_name, ch_data in channels.items():
            token = ch_data.get("token", "")
            key = f"{ch_name.upper()}_BOT_TOKEN"
            if token and key not in os.environ:
                os.environ[key] = token
    elif isinstance(channels, list):
        # Legacy: channels as list, check for individual token files
        pass

    # Set Ollama host explicitly
    if not os.environ.get("OLLAMA_HOST"):
        ollama_url = providers.get("ollama", {}).get("url", "")
        if ollama_url:
            # Extract host from URL like http://localhost:11434/v1
            from urllib.parse import urlparse
            parsed = urlparse(ollama_url)
            os.environ["OLLAMA_HOST"] = f"{parsed.scheme}://{parsed.netloc}"


def load_webchat():
    """Load or generate the WebChat UI HTML."""
    webchat_path = Path(__file__).parent.parent / "gateway" / "webchat.html"
    if webchat_path.exists():
        return webchat_path.read_text()

    # Generate inline
    return generate_webchat_html()


def generate_webchat_html():
    """Generate a beautiful WebChat UI for testing."""
    return """<!DOCTYPE html>
<html lang="ro">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>🏔️ Carpați AI — Chat</title>
    <style>
        * { margin:0; padding:0; box-sizing:border-box; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
               background: #0a0a1a; color: #e0e0e0; height: 100vh; display: flex; flex-direction: column; }
        .header { background: linear-gradient(135deg, #1a1a3e, #0d0d2b); padding: 16px 24px;
                  border-bottom: 2px solid #00ff88; display: flex; align-items: center; gap: 12px; }
        .header h1 { font-size: 20px; color: #00ff88; }
        .header .status { font-size: 12px; padding: 4px 10px; border-radius: 20px;
                          background: #003300; color: #00ff88; }
        .header .status.offline { background: #330000; color: #ff4444; }
        .chat { flex: 1; overflow-y: auto; padding: 20px; display: flex; flex-direction: column; gap: 12px; }
        .msg { max-width: 80%; padding: 12px 16px; border-radius: 16px; line-height: 1.5; animation: fadeIn 0.3s; }
        @keyframes fadeIn { from { opacity:0; transform:translateY(10px); } to { opacity:1; transform:translateY(0); } }
        .msg.user { align-self: flex-end; background: linear-gradient(135deg, #00ff88, #00cc66);
                     color: #0a0a1a; border-bottom-right-radius: 4px; }
        .msg.agent { align-self: flex-start; background: linear-gradient(135deg, #1e1e4a, #2a2a5a);
                      border-bottom-left-radius: 4px; }
        .msg.agent .tool-use { font-size: 11px; color: #888; margin-bottom: 4px; font-style: italic; }
        .msg.error { align-self: center; background: #330000; color: #ff6666; border: 1px solid #ff3333; }
        .input-area { display: flex; padding: 16px 24px; gap: 12px; background: #0d0d2b; border-top: 1px solid #1a1a3e; }
        .input-area input { flex: 1; padding: 12px 18px; border-radius: 24px; border: 2px solid #1a1a3e;
                            background: #0a0a1a; color: #e0e0e0; font-size: 15px; outline: none;
                            transition: border-color 0.3s; }
        .input-area input:focus { border-color: #00ff88; }
        .input-area button { padding: 12px 24px; border-radius: 24px; border: none;
                             background: linear-gradient(135deg, #00ff88, #00cc66);
                             color: #0a0a1a; font-weight: bold; font-size: 15px; cursor: pointer;
                             transition: transform 0.2s, box-shadow 0.2s; }
        .input-area button:hover { transform: scale(1.05); box-shadow: 0 0 20px rgba(0,255,136,0.3); }
        .input-area button:disabled { opacity: 0.5; transform: none; cursor: not-allowed; }
        .typing { align-self: flex-start; color: #00ff88; font-size: 13px; padding: 8px 16px; }
    </style>
</head>
<body>
    <div class="header">
        <h1>🏔️ Carpați AI</h1>
        <span class="status" id="status">conectat</span>
    </div>
    <div class="chat" id="chat">
        <div class="msg agent">
            <strong>Carpați AI:</strong> Salut! Sunt asistentul tău inteligent pentru România. Cu ce te pot ajuta?
        </div>
    </div>
    <div class="input-area">
        <input type="text" id="userInput" placeholder="Scrie un mesaj..." autofocus
               onkeydown="if(event.key==='Enter') sendMessage()">
        <button onclick="sendMessage()" id="sendBtn">Trimite</button>
    </div>

    <script>
        let sessionId = 'web-' + Date.now();
        let userId = 'test-user';

        function addMessage(text, role, tools) {
            const chat = document.getElementById('chat');
            const div = document.createElement('div');
            div.className = 'msg ' + role;
            if (tools && tools.length) {
                const toolSpan = document.createElement('span');
                toolSpan.className = 'tool-use';
                toolSpan.textContent = '🔧 ' + tools.join(', ');
                div.appendChild(toolSpan);
            }
            const textNode = document.createTextNode(text);
            div.appendChild(textNode);
            chat.appendChild(div);
            chat.scrollTop = chat.scrollHeight;
        }

        function showTyping() {
            const chat = document.getElementById('chat');
            const div = document.createElement('div');
            div.className = 'typing';
            div.id = 'typing';
            div.textContent = 'Carpați AI se gândește...';
            chat.appendChild(div);
            chat.scrollTop = chat.scrollHeight;
        }

        function hideTyping() {
            const el = document.getElementById('typing');
            if (el) el.remove();
        }

        async function sendMessage() {
            const input = document.getElementById('userInput');
            const btn = document.getElementById('sendBtn');
            const text = input.value.trim();
            if (!text) return;

            addMessage(text, 'user');
            input.value = '';
            btn.disabled = true;
            showTyping();

            try {
                const resp = await fetch('/chat', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        session_id: sessionId,
                        user_id: userId,
                        channel: 'web',
                        message: text,
                    }),
                });

                const data = await resp.json();
                hideTyping();
                addMessage(data.response, 'agent', data.tools_used);
            } catch (e) {
                hideTyping();
                addMessage('Eroare de conexiune: ' + e.message, 'error');
            } finally {
                btn.disabled = false;
                input.focus();
            }
        }
    </script>
</body>
</html>"""


class CarpatiHandler(BaseHTTPRequestHandler):
    """HTTP handler for the Carpați AI server."""

    def do_GET(self):
        path = urlparse(self.path).path

        if path == "/" or path == "/chat":
            self._serve_webchat()
        elif path == "/health":
            self._json_response({"status": "ok", "version": "0.2.0"})
        elif path == "/status":
            self._json_response({
                "agent_state": AGENT.state.value if AGENT else "not_initialized",
                "skills_loaded": len(AGENT.skill_registry.list_all()) if AGENT else 0,
            })
        else:
            self._error(404, "Not found")

    def do_POST(self):
        path = urlparse(self.path).path

        if path == "/chat":
            self._handle_chat()
        elif path == "/memory/add":
            self._handle_memory_add()
        else:
            self._error(404, "Not found")

    def _serve_webchat(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(WEBCHAT_HTML.encode("utf-8"))

    def _handle_chat(self):
        content_length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(content_length))

        session_id = body.get("session_id", "default")
        user_id = body.get("user_id", "anonymous")
        channel = body.get("channel", "web")
        message_text = body.get("message", "")

        if not message_text:
            self._json_response({"error": "Empty message"}, 400)
            return

        # Create context
        context = AgentContext(
            session_id=session_id,
            channel=channel,
            user_id=user_id,
            messages=[Message(role="user", content=message_text)],
        )

        # Process via agent
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            response = loop.run_until_complete(AGENT.process(context))

            tools_used = [
                r.metadata.get("tool", "unknown")
                for r in AGENT.tool_results
            ]

            self._json_response({
                "response": response,
                "tools_used": tools_used,
                "session_id": session_id,
            })
        except Exception as e:
            self._json_response({"error": str(e), "response": f"❌ {str(e)}"}, 500)

    def _handle_memory_add(self):
        content_length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(content_length))

        user_id = body.get("user_id", "anonymous")
        fact = body.get("fact", "")

        AGENT.memory_manager.add_fact(fact, user_id)
        self._json_response({"status": "ok", "saved": True})

    def _json_response(self, data, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def _error(self, code, message):
        self._json_response({"error": message}, code)

    def log_message(self, format, *args):
        """Suprimă log-urile HTTP standard."""
        pass


def main():
    global AGENT, WEBCHAT_HTML

    port = int(os.environ.get("CARPATI_ENGINE_PORT", "5001"))
    host = os.environ.get("CARPATI_ENGINE_HOST", "0.0.0.0")

    print(f"🏔️ Carpați AI Engine pornind pe http://{host}:{port}")

    # Load Carpați config from disk & inject env vars
    load_carpati_config()
    print("📋 Configurație încărcată din ~/.carpati/config.json")

    # Load WebChat UI
    WEBCHAT_HTML = load_webchat()
    print("✅ WebChat UI loaded")

    # Initialize agent
    AGENT = CarpatiAgent(config={
        "default_provider": os.environ.get("CARPATI_PROVIDER", "deepseek"),
        "deepseek_model": os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
        "ollama_model": os.environ.get("OLLAMA_MODEL", "gemma2:9b"),
    })

    # Load skills (non-critical)
    try:
        skills = AGENT.skill_registry.list_all()
        print(f"📚 {len(skills)} skills încărcate")
    except Exception as e:
        print(f"⚠️ Skills indisponibile: {e}")

    # Check providers
    available = list(AGENT.provider_manager.providers.keys())
    print(f"🤖 Provideri disponibili: {', '.join(available) if available else 'niciunul (setează DEEPSEEK_API_KEY)'}")

    # Start server
    server = HTTPServer((host, port), CarpatiHandler)
    print(f"🌐 WebChat la http://localhost:{port}")
    print(f"🏥 Health la http://localhost:{port}/health")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n👋 Oprire Carpați AI...")
        server.shutdown()


if __name__ == "__main__":
    main()
