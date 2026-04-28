"""
🏔️ Carpați AI — Agent Principal

Orchestrează: skills → memory → tools → LLM → response.
Vorbit nativ românește, pentru piața din România.
"""

import json
import asyncio
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from enum import Enum


class AgentState(Enum):
    IDLE = "idle"
    THINKING = "thinking"
    EXECUTING = "executing"
    RESPONDING = "responding"
    ERROR = "error"


@dataclass
class ToolResult:
    success: bool
    data: Any = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Message:
    role: str
    content: str
    name: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentContext:
    session_id: str
    channel: str
    user_id: str
    messages: List[Message] = field(default_factory=list)
    skills: List[str] = field(default_factory=list)
    tools: List[str] = field(default_factory=list)
    state: AgentState = AgentState.IDLE


class CarpatiAgent:
    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        self.state = AgentState.IDLE
        self.tool_results: List[ToolResult] = []

        # Lazy import — loaded on first use
        self._skill_registry = None
        self._memory_manager = None
        self._tool_registry = None
        self._provider_manager = None

    @property
    def skill_registry(self):
        if self._skill_registry is None:
            from engine.skills.registry import SkillRegistry
            self._skill_registry = SkillRegistry()  # uses default dirs
        return self._skill_registry

    @property
    def memory_manager(self):
        if self._memory_manager is None:
            from engine.memory import MemoryManager
            self._memory_manager = MemoryManager()
        return self._memory_manager

    @property
    def tool_registry(self):
        if self._tool_registry is None:
            from engine.tools import get_registry
            self._tool_registry = get_registry()
        return self._tool_registry

    @property
    def provider_manager(self):
        if self._provider_manager is None:
            from engine.providers import get_provider_manager
            self._provider_manager = get_provider_manager(self.config)
        return self._provider_manager

    async def process(self, context: AgentContext) -> str:
        """Procesează un turn complet: think → execute → respond."""
        try:
            plan = await self.think(context)
            results = await self.execute(plan, context)
            response = await self.respond(plan, results, context)
            return response
        except Exception as e:
            self.state = AgentState.ERROR
            return f"❌ Eroare: {str(e)}"

    async def think(self, context: AgentContext) -> Dict[str, Any]:
        """Analizează input-ul și decide acțiunile."""
        self.state = AgentState.THINKING

        last_message = context.messages[-1].content if context.messages else "salut"

        # 1. Găsește skills relevante pe baza mesajului
        relevant = self.skill_registry.find_relevant(last_message, limit=5)
        skills_context = "\n".join([
            f"## Skill: {s.name}\n{s.description}\n{s.content[:500]}"
            for s in relevant
        ])

        # 2. Recuperează memoria utilizatorului
        memory_context = self.memory_manager.get_relevant(last_message, context.user_id)
        prefs = self.memory_manager.get_preferences(context.user_id)

        # 3. Construiește prompt-ul de sistem
        system_prompt = self._build_system_prompt(
            skills_context,
            memory_context,
            context.channel,
            prefs,
        )

        # 4. Build tool schema
        tool_schemas = self.tool_registry.get_schema()

        # 5. Call LLM
        full_messages = [
            {"role": "system", "content": system_prompt},
        ]
        for msg in context.messages:
            full_messages.append({"role": msg.role, "content": msg.content})

        llm_response = await self.provider_manager.chat(
            messages=full_messages,
            tools=tool_schemas if tool_schemas else None,
        )

        # 6. Parse plan from LLM response
        return self._parse_plan(llm_response.content)

    async def execute(self, plan: Dict[str, Any], context: AgentContext) -> List[ToolResult]:
        """Execută tool calls din plan."""
        self.state = AgentState.EXECUTING
        results = []

        for action in plan.get("tool_calls", []):
            tool_name = action.get("function", {}).get("name")
            params_str = action.get("function", {}).get("arguments", "{}")
            try:
                params = json.loads(params_str) if isinstance(params_str, str) else params_str
            except json.JSONDecodeError:
                params = {}

            result = await self.tool_registry.execute(tool_name, **params)
            results.append(result)

            if not result.success and action.get("critical", False):
                break

        self.tool_results = results
        return results

    async def respond(self, plan: Dict[str, Any], results: List[ToolResult], context: AgentContext) -> str:
        """Generează răspunsul final."""
        self.state = AgentState.RESPONDING

        # Construiește context cu rezultatele tool-urilor
        tool_context = "\n".join([
            f"Tool: {r.metadata.get('tool', 'unknown')}\n"
            f"Result: {r.data if r.success else r.error}"
            for r in results
        ]) if results else ""

        last_message = context.messages[-1].content if context.messages else "salut"

        messages = [{
            "role": "system",
            "content": self._build_response_prompt(tool_context)
        }, {
            "role": "user",
            "content": last_message
        }]

        try:
            llm_response = await self.provider_manager.chat(messages=messages)
            response = llm_response.content
        except Exception:
            response = self._format_simple_response(results)

        self.state = AgentState.IDLE

        # Salvează fapte importante în memorie
        await self._auto_memorize(context.user_id, context.messages[-1].content if context.messages else "")

        return response

    def _build_system_prompt(self, skills_ctx: str, memory_ctx: str, channel: str, prefs: Dict) -> str:
        tone = prefs.get("tone", "direct și prietenos")
        language = prefs.get("language", "ro")

        prompt = f"""Ești Carpați AI 🏔️, asistentul inteligent pentru România.

Vorbești română corect cu diacritice (ă, â, î, ș, ț).
Tonul tău este: {tone}.
Ești pe canalul: {channel}.

Ai acces la aceste tool-uri: terminal, files, web, code.
Folosește tool-urile când e necesar pentru a răspunde corect.

"""
        if skills_ctx:
            prompt += f"📚 Skills relevante:\n{skills_ctx}\n\n"

        if memory_ctx:
            prompt += f"🧠 Memorie utilizator:\n{memory_ctx}\n\n"

        prompt += """Răspunde concis, practic, românește.
Dacă nu știi ceva, spune cinstit. Nu inventa.
Nu da sfaturi fiscale sau juridice fără disclaimer."""

        return prompt

    def _build_response_prompt(self, tool_context: str) -> str:
        prompt = "Ești Carpați AI. Formulează un răspuns clar și concis în română."

        if tool_context:
            prompt += f"\n\nRezultate tool-uri:\n{tool_context}\n\nFolosește aceste rezultate pentru a răspunde."

        return prompt

    def _parse_plan(self, llm_content: str) -> Dict[str, Any]:
        """Parse tool calls from LLM response."""
        # Try JSON format first
        try:
            plan = json.loads(llm_content)
            if isinstance(plan, dict) and "tool_calls" in plan:
                return plan
        except (json.JSONDecodeError, TypeError):
            pass

        # Try extracting from markdown code block
        if "```json" in llm_content:
            try:
                start = llm_content.index("```json") + 7
                end = llm_content.index("```", start)
                plan = json.loads(llm_content[start:end])
                if isinstance(plan, dict) and "tool_calls" in plan:
                    return plan
            except (ValueError, json.JSONDecodeError):
                pass

        # No tool calls — just a text response
        return {"response": llm_content, "tool_calls": []}

    def _format_simple_response(self, results: List[ToolResult]) -> str:
        """Fallback formatter when LLM is unavailable."""
        if not results:
            return "Am procesat cererea, dar nu am rezultate de afișat."

        parts = []
        for r in results:
            if r.success:
                parts.append(f"✅ {r.metadata.get('tool', 'tool')}: {r.data}")
            else:
                parts.append(f"❌ {r.metadata.get('tool', 'tool')}: {r.error}")

        return "\n".join(parts)

    async def _auto_memorize(self, user_id: str, message: str):
        """Salvează automat fapte importante din conversație."""
        # Detect patterns worth memorizing
        if any(kw in message.lower() for kw in ["mă numesc", "sunt", "prefer", "vreau să"]):
            self.memory_manager.add_fact(message, user_id)
