"""
Carpați AI — Tool Registry & Execution System

Registry central pentru toate tool-urile disponibile agentului.
Oferă: register, execute, list_tools, get_schema (OpenAI function calling).
"""

import asyncio
from typing import Any, Dict, List, Optional, Callable, Awaitable
from dataclasses import dataclass, field


# ── ToolResult ────────────────────────────────────────────────────────────

@dataclass
class ToolResult:
    """Output standard pentru orice tool executat."""
    success: bool
    data: Any = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


# ── ToolRegistry ──────────────────────────────────────────────────────────

class ToolRegistry:
    """
    Registry central pentru tool-uri.

    Fiecare tool e o funcție async care primește **kwargs
    și returnează ToolResult.

    Suportă schema export pentru OpenAI function calling:
    {
        "type": "function",
        "function": {
            "name": "nume_tool",
            "description": "ce face",
            "parameters": { ... }
        }
    }
    """

    def __init__(self):
        self._tools: Dict[str, Callable[..., Awaitable[ToolResult]]] = {}
        self._schemas: Dict[str, Dict[str, Any]] = {}

    def register(
        self,
        name: str,
        tool: Callable[..., Awaitable[ToolResult]],
        description: str = "",
        parameters: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Înregistrează un tool în registry.

        Args:
            name: Nume unic al tool-ului.
            tool: Funcție async ce returnează ToolResult.
            description: Descrierea tool-ului (pentru LLM).
            parameters: Schema parametrilor (JSON Schema).
        """
        self._tools[name] = tool
        self._schemas[name] = {
            "name": name,
            "description": description,
            "parameters": parameters or {"type": "object", "properties": {}},
        }

    async def execute(self, tool_name: str, **kwargs: Any) -> ToolResult:
        """
        Execută un tool după nume.

        Args:
            tool_name: Numele tool-ului înregistrat.
            **kwargs: Parametrii trimiși tool-ului.

        Returns:
            ToolResult cu output-ul execuției.

        Raises:
            Nu aruncă — prinde erori și le pune în ToolResult.error.
        """
        if tool_name not in self._tools:
            return ToolResult(
                success=False,
                error=f"Tool '{tool_name}' nu e înregistrat. Disponibile: {list(self._tools.keys())}",
            )

        try:
            result = await self._tools[tool_name](**kwargs)
            return result
        except Exception as e:
            return ToolResult(
                success=False,
                error=f"Eroare la executarea '{tool_name}': {type(e).__name__}: {e}",
            )

    def list_tools(self) -> List[str]:
        """Returnează lista de nume ale tool-urilor înregistrate."""
        return list(self._tools.keys())

    def get_schema(self) -> List[Dict[str, Any]]:
        """
        Returnează schema tuturor tool-urilor în format OpenAI function calling.

        Returns:
            Listă de dict-uri, fiecare cu 'type': 'function' și 'function': {...}.
        """
        return [
            {
                "type": "function",
                "function": {
                    "name": schema["name"],
                    "description": schema["description"],
                    "parameters": schema["parameters"],
                },
            }
            for schema in self._schemas.values()
        ]

    def get_tool_schema(self, name: str) -> Optional[Dict[str, Any]]:
        """
        Returnează schema unui singur tool.

        Args:
            name: Numele tool-ului.

        Returns:
            Dict în format OpenAI function calling, sau None dacă nu există.
        """
        schema = self._schemas.get(name)
        if schema is None:
            return None
        return {
            "type": "function",
            "function": {
                "name": schema["name"],
                "description": schema["description"],
                "parameters": schema["parameters"],
            },
        }


# ── Convenience: global registry ──────────────────────────────────────────

_default_registry: Optional[ToolRegistry] = None




def get_registry() -> ToolRegistry:
    global _default_registry
    if _default_registry is None:
        _default_registry = ToolRegistry()
        _register_builtin_tools(_default_registry)
    return _default_registry


def _register_builtin_tools(registry: ToolRegistry):
    from engine.tools.terminal import execute as _terminal_execute
    from engine.tools.files import read_file as _fs_read, write_file as _fs_write, patch_file as _fs_patch
    from engine.tools.web import web_search, web_extract
    from engine.tools.code import execute_python

    async def _terminal(**kwargs):
        return await _terminal_execute(kwargs.get("command", ""), kwargs.get("timeout", 30))
    registry.register("terminal", _terminal, description="Executa o comanda shell si returneaza output-ul.",
        parameters={"type": "object", "properties": {"command": {"type": "string"}, "timeout": {"type": "integer", "default": 30}}, "required": ["command"]})

    async def _read(**kwargs):
        return await _fs_read(kwargs.get("path", ""))
    registry.register("read_file", _read, description="Citeste un fisier text.",
        parameters={"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]})

    async def _write(**kwargs):
        return await _fs_write(kwargs.get("path", ""), kwargs.get("content", ""))
    registry.register("write_file", _write, description="Scrie continut intr-un fisier.",
        parameters={"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]})

    async def _patch(**kwargs):
        return await _fs_patch(kwargs.get("path", ""), kwargs.get("old", ""), kwargs.get("new", ""))
    registry.register("patch_file", _patch, description="Inlocuieste text intr-un fisier.",
        parameters={"type": "object", "properties": {"path": {"type": "string"}, "old": {"type": "string"}, "new": {"type": "string"}}, "required": ["path", "old", "new"]})

    async def _search(**kwargs):
        return await web_search(kwargs.get("query", ""), kwargs.get("limit", 5))
    registry.register("web_search", _search, description="Cauta pe web si returneaza rezultate.",
        parameters={"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer", "default": 5}}, "required": ["query"]})

    async def _extract(**kwargs):
        return await web_extract(kwargs.get("url", ""))
    registry.register("web_extract", _extract, description="Extrage continutul unei pagini web.",
        parameters={"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]})

    async def _code(**kwargs):
        return await execute_python(kwargs.get("code", ""), kwargs.get("timeout", 30))
    registry.register("execute_code", _code, description="Executa cod Python si returneaza output-ul.",
        parameters={"type": "object", "properties": {"code": {"type": "string"}, "timeout": {"type": "integer", "default": 30}}, "required": ["code"]})
