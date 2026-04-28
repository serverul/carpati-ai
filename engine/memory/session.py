"""
🏔️ Carpați AI — Session Search

Căutare full-text în sesiunile Hermes stocate local.
Folosește ripgrep (rg) pentru căutare rapidă, cu fallback la grep.
"""

import json
import os
import subprocess
from pathlib import Path
from typing import List, Optional


class SessionSearch:
    """
    Motor de căutare în istoricul sesiunilor Hermes.

    Scanează fișierele JSON și JSONL din ~/.hermes/sessions/
    folosind ripgrep (preferat) sau grep (fallback).
    """

    def __init__(self, sessions_dir: Optional[str] = None):
        """
        Inițializează căutarea în sesiuni.

        Args:
            sessions_dir: Directorul cu sesiuni.
                          Default: ~/.hermes/sessions/
        """
        if sessions_dir is None:
            sessions_dir = os.path.expanduser("~/.hermes/sessions")

        self.sessions_dir = Path(sessions_dir)

    def _has_rg(self) -> bool:
        """Verifică dacă ripgrep e disponibil."""
        try:
            subprocess.run(["rg", "--version"], capture_output=True, check=False)
            return True
        except FileNotFoundError:
            return False

    def search(self, query: str, max_results: int = 20, case_sensitive: bool = False) -> List[str]:
        """
        Caută query-ul în toate sesiunile.

        Args:
            query: Textul de căutat.
            max_results: Numărul maxim de rezultate.
            case_sensitive: Dacă True, căutarea e case-sensitive.

        Returns:
            Listă de fragmente relevante din sesiuni,
            fiecare sub forma: "nume_fișier: fragment"
        """
        if not self.sessions_dir.exists():
            return []

        results: List[str] = []

        try:
            if self._has_rg():
                results = self._search_rg(query, max_results, case_sensitive)
            else:
                results = self._search_grep(query, max_results, case_sensitive)
        except Exception:
            pass

        return results

    def _search_rg(self, query: str, max_results: int, case_sensitive: bool) -> List[str]:
        """
        Caută cu ripgrep.

        Args:
            query: Textul de căutat.
            max_results: Numărul maxim de rezultate.
            case_sensitive: Dacă True, căutarea e case-sensitive.

        Returns:
            Listă de fragmente relevante.
        """
        args = [
            "rg",
            "--no-heading",
            "--max-count", str(max_results),
            "--max-filesize", "5M",
            "--type-add", "session:*.json",
            "--type-add", "session:*.jsonl",
            "--type", "session",
        ]

        if not case_sensitive:
            args.append("-i")

        args.append(query)
        args.append(str(self.sessions_dir))

        try:
            result = subprocess.run(
                args,
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode in (0, 1):  # 1 = no matches, not an error
                lines = result.stdout.strip().split("\n")
                return [line for line in lines if line][:max_results]
            return []
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return []

    def _search_grep(self, query: str, max_results: int, case_sensitive: bool) -> List[str]:
        """
        Caută cu grep clasic (fallback).

        Args:
            query: Textul de căutat.
            max_results: Numărul maxim de rezultate.
            case_sensitive: Dacă True, căutarea e case-sensitive.

        Returns:
            Listă de fragmente relevante.
        """
        args = ["grep", "-r", "--max-count", str(max_results)]

        if not case_sensitive:
            args.append("-i")

        args.extend(["-l", query, str(self.sessions_dir)])

        try:
            # Mai întâi găsim fișierele care conțin query-ul
            result = subprocess.run(
                args,
                capture_output=True,
                text=True,
                timeout=15,
            )
            files = [f.strip() for f in result.stdout.strip().split("\n") if f.strip()]

            # Apoi extragem liniile relevante din fiecare fișier
            fragments: List[str] = []
            for filepath in files[:max_results]:
                fname = Path(filepath).name
                try:
                    with open(filepath, "r", encoding="utf-8") as f:
                        for line in f:
                            query_check = query if case_sensitive else query.lower()
                            line_check = line if case_sensitive else line.lower()
                            if query_check in line_check:
                                # Trunchiem linia la 300 caractere
                                clean = line.strip()[:300]
                                fragments.append(f"{fname}: {clean}")
                                if len(fragments) >= max_results:
                                    return fragments
                except Exception:
                    continue

            return fragments
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return []

    def search_sessions(self, query: str) -> List[str]:
        """
        Interfață publică pentru căutarea în sesiuni.

        Args:
            query: Textul de căutat.

        Returns:
            Listă de fragmente relevante.
        """
        return self.search(query)

    def format_for_prompt(self, query: str) -> str:
        """
        Formatează rezultatele căutării pentru injectare în prompt.

        Args:
            query: Textul de căutat.

        Returns:
            String formatat cu fragmente din sesiuni.
        """
        results = self.search(query, max_results=10)
        if not results:
            return ""

        lines = ["[ISTORIC Sesiuni]"]
        lines.append("Conversații relevante din trecut:")
        for i, fragment in enumerate(results, 1):
            lines.append(f"  {i}. {fragment}")

        return "\n".join(lines)
