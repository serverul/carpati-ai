"""
Carpați AI — Files Tool

Operații pe fișiere: read, write, patch.
Async pentru compatibilitate cu registry-ul de tool-uri.
"""

import os
from typing import Any, Dict, Optional
from . import ToolResult


async def read_file(path: str, encoding: str = "utf-8") -> ToolResult:
    """
    Citește conținutul unui fișier.

    Args:
        path: Calea absolută sau relativă către fișier.
        encoding: Encoding-ul fișierului (default: utf-8).

    Returns:
        ToolResult cu conținutul în data['content'].
    """
    try:
        real_path = os.path.abspath(os.path.expanduser(path))
        if not os.path.exists(real_path):
            return ToolResult(
                success=False,
                error=f"Fișierul nu există: {real_path}",
                metadata={"tool": "files.read_file", "path": real_path},
            )
        if os.path.isdir(real_path):
            return ToolResult(
                success=False,
                error=f"Calea este un director, nu un fișier: {real_path}",
                metadata={"tool": "files.read_file", "path": real_path},
            )

        with open(real_path, "r", encoding=encoding) as f:
            content = f.read()

        return ToolResult(
            success=True,
            data={
                "path": real_path,
                "content": content,
                "size": len(content),
                "encoding": encoding,
            },
            metadata={"tool": "files.read_file", "path": real_path, "size": len(content)},
        )

    except UnicodeDecodeError as e:
        return ToolResult(
            success=False,
            error=f"Eroare de encoding la citirea fișierului: {e}. Încearcă alt encoding.",
            metadata={"tool": "files.read_file", "path": path},
        )
    except PermissionError as e:
        return ToolResult(
            success=False,
            error=f"Permisiune refuzată la citirea: {e}",
            metadata={"tool": "files.read_file", "path": path},
        )
    except Exception as e:
        return ToolResult(
            success=False,
            error=f"Eroare la citirea fișierului: {type(e).__name__}: {e}",
            metadata={"tool": "files.read_file", "path": path},
        )


async def write_file(path: str, content: str, encoding: str = "utf-8") -> ToolResult:
    """
    Scrie conținut într-un fișier (overwrite).

    Creează directoarele părinte dacă nu există.

    Args:
        path: Calea absolută sau relativă către fișier.
        content: Conținutul de scris.
        encoding: Encoding-ul fișierului (default: utf-8).

    Returns:
        ToolResult cu path și size în data.
    """
    try:
        real_path = os.path.abspath(os.path.expanduser(path))
        parent_dir = os.path.dirname(real_path)

        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        with open(real_path, "w", encoding=encoding) as f:
            f.write(content)

        return ToolResult(
            success=True,
            data={
                "path": real_path,
                "size": len(content),
                "action": "write",
            },
            metadata={
                "tool": "files.write_file",
                "path": real_path,
                "size": len(content),
            },
        )

    except PermissionError as e:
        return ToolResult(
            success=False,
            error=f"Permisiune refuzată la scriere: {e}",
            metadata={"tool": "files.write_file", "path": path},
        )
    except OSError as e:
        return ToolResult(
            success=False,
            error=f"Eroare de sistem la scriere: {e}",
            metadata={"tool": "files.write_file", "path": path},
        )
    except Exception as e:
        return ToolResult(
            success=False,
            error=f"Eroare la scrierea fișierului: {type(e).__name__}: {e}",
            metadata={"tool": "files.write_file", "path": path},
        )


async def patch_file(path: str, old: str, new: str, encoding: str = "utf-8") -> ToolResult:
    """
    Înlocuiește un fragment de text într-un fișier (find-and-replace).

    Args:
        path: Calea absolută sau relativă către fișier.
        old: Textul de căutat și înlocuit.
        new: Textul cu care se înlocuiește.
        encoding: Encoding-ul fișierului (default: utf-8).

    Returns:
        ToolResult cu path, replacements și content (noul conținut) în data.
    """
    try:
        real_path = os.path.abspath(os.path.expanduser(path))

        if not os.path.exists(real_path):
            return ToolResult(
                success=False,
                error=f"Fișierul nu există: {real_path}",
                metadata={"tool": "files.patch_file", "path": real_path},
            )

        with open(real_path, "r", encoding=encoding) as f:
            original = f.read()

        if old not in original:
            return ToolResult(
                success=False,
                data={
                    "path": real_path,
                    "replacements": 0,
                    "content": original,
                },
                error="Textul căutat nu a fost găsit în fișier.",
                metadata={"tool": "files.patch_file", "path": real_path, "replacements": 0},
            )

        patched = original.replace(old, new)
        replacements = original.count(old) if old else 1  # count occurrences

        with open(real_path, "w", encoding=encoding) as f:
            f.write(patched)

        return ToolResult(
            success=True,
            data={
                "path": real_path,
                "replacements": replacements,
                "content": patched,
            },
            metadata={
                "tool": "files.patch_file",
                "path": real_path,
                "replacements": replacements,
            },
        )

    except UnicodeDecodeError as e:
        return ToolResult(
            success=False,
            error=f"Eroare de encoding: {e}",
            metadata={"tool": "files.patch_file", "path": path},
        )
    except PermissionError as e:
        return ToolResult(
            success=False,
            error=f"Permisiune refuzată: {e}",
            metadata={"tool": "files.patch_file", "path": path},
        )
    except Exception as e:
        return ToolResult(
            success=False,
            error=f"Eroare la patch: {type(e).__name__}: {e}",
            metadata={"tool": "files.patch_file", "path": path},
        )


# ── Schemas ──────────────────────────────────────────────────────────────────

FILES_SCHEMAS = [
    {
        "name": "files_read_file",
        "description": "Citește conținutul unui fișier de pe disk.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Calea absolută sau relativă către fișier.",
                }
            },
            "required": ["path"],
        },
    },
    {
        "name": "files_write_file",
        "description": "Scrie conținut într-un fișier, creând directoarele părinte dacă nu există.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Calea absolută sau relativă către fișier.",
                },
                "content": {
                    "type": "string",
                    "description": "Conținutul de scris în fișier.",
                },
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "files_patch_file",
        "description": "Înlocuiește un fragment de text într-un fișier (find-and-replace).",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Calea absolută sau relativă către fișier.",
                },
                "old": {
                    "type": "string",
                    "description": "Textul de căutat și înlocuit.",
                },
                "new": {
                    "type": "string",
                    "description": "Textul cu care se înlocuiește.",
                },
            },
            "required": ["path", "old", "new"],
        },
    },
]
