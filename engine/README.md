# Carpați AI — Engine (Python)

## Structură

```
engine/
├── __init__.py
├── agent.py           # Main agent loop
├── skills/
│   ├── __init__.py
│   ├── loader.py      # Skill loader + auto-detect
│   └── registry.py    # Skill registry
├── memory/
│   ├── __init__.py
│   ├── mem0.py        # Mem0 vector memory
│   ├── file_store.py  # File-based memory
│   └── session.py     # Session search
├── tools/
│   ├── __init__.py
│   ├── registry.py    # Tool registry
│   ├── terminal.py    # Shell execution
│   ├── browser.py     # Browser automation
│   ├── files.py       # File operations
│   ├── web.py         # Web search + extract
│   └── code.py        # Python code execution
├── providers/
│   ├── __init__.py
│   ├── manager.py     # Provider manager + failover
│   ├── openai.py      # OpenAI-compatible API
│   └── ollama.py      # Local Ollama
└── config.yaml        # Engine configuration
```

## Rulare

```bash
# Direct
python -m engine.agent --config config.yaml

# Via gateway
carpati gateway start --engine-port 5001
```
