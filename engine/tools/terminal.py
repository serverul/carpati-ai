"""
Carpați AI — Terminal Tool

Execuție shell asincronă cu timeout și captură stdout/stderr.
Folosește asyncio.create_subprocess_shell — fără dependențe externe.
"""

import asyncio
from typing import Optional
from . import ToolResult


async def execute(command: str, timeout: int = 30) -> ToolResult:
    """
    Execută o comandă shell într-un subprocess asincron.

    Args:
        command: Comanda shell de executat.
        timeout: Timeout în secunde (default: 30).

    Returns:
        ToolResult cu stdout/stderr în data, sau eroare.
    """
    try:
        proc = await asyncio.create_subprocess_shell(
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        stdout_bytes, stderr_bytes = await asyncio.wait_for(
            proc.communicate(), timeout=timeout
        )

        stdout = stdout_bytes.decode("utf-8", errors="replace").strip()
        stderr = stderr_bytes.decode("utf-8", errors="replace").strip()

        return ToolResult(
            success=proc.returncode == 0,
            data={
                "stdout": stdout,
                "stderr": stderr,
                "returncode": proc.returncode,
            },
            error=stderr if proc.returncode != 0 else None,
            metadata={
                "tool": "terminal.execute",
                "command": command,
                "timeout": timeout,
                "returncode": proc.returncode,
            },
        )

    except asyncio.TimeoutError:
        # Kill the process if it times out
        try:
            proc.kill()
            await proc.wait()
        except Exception:
            pass
        return ToolResult(
            success=False,
            error=f"Comanda a depășit timeout-ul de {timeout}s: {command[:100]}",
            metadata={"tool": "terminal.execute", "command": command, "timeout": timeout},
        )

    except FileNotFoundError as e:
        return ToolResult(
            success=False,
            error=f"Comandă negăsită: {e}",
            metadata={"tool": "terminal.execute", "command": command},
        )

    except Exception as e:
        return ToolResult(
            success=False,
            error=f"Eroare la execuția comenzii: {type(e).__name__}: {e}",
            metadata={"tool": "terminal.execute", "command": command},
        )


# ── Schema pentru registry ──────────────────────────────────────────────────

TERMINAL_SCHEMA = {
    "name": "terminal_execute",
    "description": "Execută o comandă shell într-un subprocess. Returnează stdout, stderr și codul de ieșire.",
    "parameters": {
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "Comanda shell de executat.",
            },
            "timeout": {
                "type": "integer",
                "description": "Timeout în secunde (default: 30).",
                "default": 30,
            },
        },
        "required": ["command"],
    },
}
