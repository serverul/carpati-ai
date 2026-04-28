"""
Carpați AI — Code Execution Tool

Execută cod Python într-un subprocess izolat, cu timeout și captură output.
Folosește tempfile + asyncio.create_subprocess_exec — fără dependențe externe.
"""

import asyncio
import os
import tempfile
import traceback
from typing import Optional
from . import ToolResult


async def execute_python(
    code: str,
    timeout: int = 30,
    python_bin: str = "python3",
) -> ToolResult:
    """
    Execută cod Python într-un subprocess separat.

    Codul este scris într-un fișier temporar și executat cu subprocess.
    Output-ul stdout și stderr sunt capturate.

    Args:
        code: Codul Python de executat.
        timeout: Timeout în secunde (default: 30).
        python_bin: Calea către interpretorul Python (default: "python3").

    Returns:
        ToolResult cu stdout, stderr și returncode în data.
    """
    tmp_path = None
    try:
        # Scrie codul într-un fișier temporar
        tmp_fd, tmp_path = tempfile.mkstemp(suffix=".py", prefix="carpati_")
        os.close(tmp_fd)

        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write(code)

        # Execută subprocess-ul
        proc = await asyncio.create_subprocess_exec(
            python_bin,
            "-u",  # unbuffered
            tmp_path,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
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
                "code": code,
            },
            error=stderr if proc.returncode != 0 else None,
            metadata={
                "tool": "code.execute_python",
                "code_length": len(code),
                "timeout": timeout,
                "returncode": proc.returncode,
            },
        )

    except asyncio.TimeoutError:
        try:
            proc.kill()
            await proc.wait()
        except Exception:
            pass
        return ToolResult(
            success=False,
            error=f"Execuția codului a depășit timeout-ul de {timeout}s",
            data={"code": code},
            metadata={"tool": "code.execute_python", "code_length": len(code), "timeout": timeout},
        )

    except FileNotFoundError:
        return ToolResult(
            success=False,
            error=f"Interpretorul Python '{python_bin}' nu a fost găsit. Verifică instalarea.",
            metadata={"tool": "code.execute_python", "python_bin": python_bin},
        )

    except Exception as e:
        return ToolResult(
            success=False,
            error=f"Eroare la execuția codului: {type(e).__name__}: {e}",
            data={"code": code},
            metadata={"tool": "code.execute_python", "code_length": len(code)},
        )

    finally:
        # Curăță fișierul temporar
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


async def execute_python_with_input(
    code: str,
    stdin_input: str = "",
    timeout: int = 30,
    python_bin: str = "python3",
) -> ToolResult:
    """
    Execută cod Python cu input pe stdin.

    Args:
        code: Codul Python de executat.
        stdin_input: Input trimis pe stdin.
        timeout: Timeout în secunde.
        python_bin: Calea către interpretorul Python.

    Returns:
        ToolResult cu stdout, stderr și returncode.
    """
    tmp_path = None
    try:
        tmp_fd, tmp_path = tempfile.mkstemp(suffix=".py", prefix="carpati_")
        os.close(tmp_fd)

        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write(code)

        proc = await asyncio.create_subprocess_exec(
            python_bin,
            "-u",
            tmp_path,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )

        stdout_bytes, stderr_bytes = await asyncio.wait_for(
            proc.communicate(input=stdin_input.encode("utf-8", errors="replace")),
            timeout=timeout,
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
                "tool": "code.execute_python_with_input",
                "code_length": len(code),
                "timeout": timeout,
                "returncode": proc.returncode,
            },
        )

    except asyncio.TimeoutError:
        try:
            proc.kill()
            await proc.wait()
        except Exception:
            pass
        return ToolResult(
            success=False,
            error=f"Execuția a depășit timeout-ul de {timeout}s",
            metadata={"tool": "code.execute_python_with_input", "timeout": timeout},
        )
    except Exception as e:
        return ToolResult(
            success=False,
            error=f"Eroare: {type(e).__name__}: {e}",
            metadata={"tool": "code.execute_python_with_input"},
        )
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


# ── Schema ───────────────────────────────────────────────────────────────────

CODE_SCHEMA = {
    "name": "code_execute_python",
    "description": (
        "Execută cod Python într-un subprocess izolat cu timeout. "
        "Returnează stdout, stderr și codul de ieșire. "
        "Folosește pentru calcule, analiză date, sau automatizări Python."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "code": {
                "type": "string",
                "description": "Codul Python de executat.",
            },
            "timeout": {
                "type": "integer",
                "description": "Timeout în secunde (default: 30).",
                "default": 30,
            },
        },
        "required": ["code"],
    },
}
