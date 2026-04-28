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
    """Output standard pentru orice tool executat."""
    success: bool
    data: Any = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Message:
    """Mesaj standard în conversație."""
    role: str  # "user", "assistant", "system", "tool"
    content: str
    name: Optional[str] = None  # sender/channel name
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentContext:
    """Contextul complet al unui turn de agent."""
    session_id: str
    channel: str  # "whatsapp", "telegram", "discord", "web"
    user_id: str
    messages: List[Message]
    memory: Dict[str, Any]  # injected memory
    skills: List[str]  # skill names to load
    tools: List[str]  # tool names available
    state: AgentState = AgentState.IDLE


class CarpatiAgent:
    """
    Agentul principal Carpați AI.
    Orchestrează: skills → memory → tools → LLM → response.
    """

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.state = AgentState.IDLE
        self.skills_loaded: List[str] = []
        self.tool_results: List[ToolResult] = []

    async def think(self, context: AgentContext) -> Dict[str, Any]:
        """Procesează input-ul și decide următoarea acțiune."""
        self.state = AgentState.THINKING

        # 1. Încarcă skills relevante
        skills_context = await self._load_skills(context.skills)

        # 2. Injectează memory
        memory_context = await self._get_memory(context.user_id)

        # 3. Construiește system prompt (română!)
        system_prompt = self._build_system_prompt(
            skills_context, memory_context, context.channel
        )

        # 4. Cheamă LLM-ul
        plan = await self._call_llm(system_prompt, context.messages)

        return plan

    async def execute(self, plan: Dict[str, Any], context: AgentContext) -> List[ToolResult]:
        """Execută planul de acțiuni (tool calls)."""
        self.state = AgentState.EXECUTING
        results = []

        for action in plan.get("actions", []):
            result = await self._execute_tool(
                action["tool"], action.get("params", {}), context
            )
            results.append(result)

            if not result.success and action.get("critical", False):
                break  # Stop on critical failure

        self.tool_results = results
        return results

    async def respond(self, plan: Dict[str, Any], results: List[ToolResult]) -> str:
        """Generează răspunsul final în română."""
        self.state = AgentState.RESPONDING

        # Construiește răspunsul cu rezultatele tool-urilor
        response = await self._format_response(plan, results)
        self.state = AgentState.IDLE
        return response

    def _build_system_prompt(
        self, skills_ctx: str, memory_ctx: str, channel: str
    ) -> str:
        """Construiește prompt-ul de sistem — în română."""
        return f"""Ești Carpați AI, asistentul inteligent pentru România.
Vorbești română corect cu diacritice (ă, â, î, ș, ț).
Ești pe canalul: {channel}.

{skills_ctx}

{memory_ctx}

Răspunde concis, practic, românește.
Dacă nu știi ceva, spune cinstit. Nu inventa.
Nu da sfaturi fiscale/juridice fără să menționezi că nu ești contabil/avocat."""

    async def _load_skills(self, skill_names: List[str]) -> str:
        """Încarcă skills relevante pentru task."""
        # TODO: Implement skill loader
        return ""

    async def _get_memory(self, user_id: str) -> str:
        """Recuperează memoria utilizatorului."""
        # TODO: Implement Mem0 + file memory
        return ""

    async def _call_llm(self, system_prompt: str, messages: List[Message]) -> Dict:
        """Apelează LLM-ul (DeepSeek default)."""
        # TODO: Implement provider manager + failover
        return {"actions": []}

    async def _execute_tool(
        self, tool_name: str, params: Dict, context: AgentContext
    ) -> ToolResult:
        """Execută un tool și returnează rezultatul standard."""
        # TODO: Implement tool registry
        return ToolResult(success=False, error=f"Tool '{tool_name}' not implemented yet")

    async def _format_response(self, plan: Dict, results: List[ToolResult]) -> str:
        """Formatează răspunsul în română."""
        # TODO: Implement response formatter
        return "Carpați AI în construcție. Revino curând!"
