"""
🏔️ Carpați AI — File Memory Store

Stocare persistentă a faptelor și preferințelor utilizatorilor
într-un fișier JSON local. Servește ca fallback când Mem0 nu e disponibil
și ca strat suplimentar de memorie persistentă.
"""

import json
import os
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Any, Dict, List, Optional


class FileStore:
    """
    Magazin de memorie bazat pe fișier JSON.

    Format:
    {
      "user_id": {
        "facts": ["fact 1", "fact 2"],
        "preferences": {"language": "ro", "tone": "direct"},
        "updated": "2026-04-23"
      }
    }
    """

    def __init__(self, file_path: Optional[str] = None):
        """
        Inițializează magazinul de fișiere.

        Args:
            file_path: Calea către fișierul JSON.
                       Default: ~/carpati-ai/data/memory.json
        """
        if file_path is None:
            base = os.path.expanduser("~/carpati-ai/data")
            file_path = os.path.join(base, "memory.json")

        self.file_path = Path(file_path)
        self._lock = Lock()
        self._ensure_file()

    def _ensure_file(self) -> None:
        """Creează fișierul și directorul părinte dacă nu există."""
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.file_path.exists():
            self._write_atomic({})

    def _read(self) -> Dict[str, Any]:
        """Citește întregul fișier JSON."""
        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return {}

    def _write_atomic(self, data: Dict[str, Any]) -> None:
        """Scrie atomic în fișier (previne coruperea)."""
        tmp_path = self.file_path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        tmp_path.replace(self.file_path)

    def _get_user(self, user_id: str) -> Dict[str, Any]:
        """Obține datele unui utilizator sau returnează default."""
        data = self._read()
        return data.get(user_id, {"facts": [], "preferences": {}, "updated": ""})

    def add_fact(self, user_id: str, fact: str) -> bool:
        """
        Adaugă un fapt pentru utilizator.

        Args:
            user_id: ID-ul utilizatorului.
            fact: Faptul de adăugat (text).

        Returns:
            True dacă faptul a fost adăugat, False dacă exista deja.
        """
        with self._lock:
            data = self._read()
            user = data.setdefault(user_id, {"facts": [], "preferences": {}, "updated": ""})
            user.setdefault("facts", [])

            if fact in user["facts"]:
                return False

            user["facts"].append(fact)
            # Limităm la 50 de fapte per utilizator
            if len(user["facts"]) > 50:
                user["facts"] = user["facts"][-50:]

            user["updated"] = datetime.now().isoformat()
            self._write_atomic(data)
            return True

    def get_facts(self, user_id: str) -> List[str]:
        """
        Returnează toate faptele unui utilizator.

        Args:
            user_id: ID-ul utilizatorului.

        Returns:
            Listă de fapte (string-uri).
        """
        with self._lock:
            user = self._get_user(user_id)
            return user.get("facts", [])

    def search_facts(self, query: str, user_id: str) -> List[str]:
        """
        Caută fapte care conțin query-ul (case-insensitive).

        Args:
            query: Textul de căutat.
            user_id: ID-ul utilizatorului.

        Returns:
            Listă de fapte relevante.
        """
        facts = self.get_facts(user_id)
        query_lower = query.lower()
        return [f for f in facts if query_lower in f.lower()]

    def set_preference(self, user_id: str, key: str, value: Any) -> bool:
        """
        Setează o preferință pentru utilizator.

        Args:
            user_id: ID-ul utilizatorului.
            key: Cheia preferinței.
            value: Valoarea preferinței.

        Returns:
            True întotdeauna.
        """
        with self._lock:
            data = self._read()
            user = data.setdefault(user_id, {"facts": [], "preferences": {}, "updated": ""})
            user.setdefault("preferences", {})
            user["preferences"][key] = value
            user["updated"] = datetime.now().isoformat()
            self._write_atomic(data)
            return True

    def get_preferences(self, user_id: str) -> Dict[str, Any]:
        """
        Returnează toate preferințele unui utilizator.

        Args:
            user_id: ID-ul utilizatorului.

        Returns:
            Dicționar cu preferințe.
        """
        with self._lock:
            user = self._get_user(user_id)
            return user.get("preferences", {})

    def get_all_memory(self, user_id: str) -> Dict[str, Any]:
        """
        Returnează toată memoria (fapte + preferințe) pentru un utilizator.

        Args:
            user_id: ID-ul utilizatorului.

        Returns:
            Dicționar cu fapte, preferințe și data actualizării.
        """
        with self._lock:
            return self._get_user(user_id)

    def delete_user(self, user_id: str) -> bool:
        """
        Șterge toate datele unui utilizator.

        Args:
            user_id: ID-ul utilizatorului.

        Returns:
            True dacă utilizatorul exista, False altfel.
        """
        with self._lock:
            data = self._read()
            if user_id in data:
                del data[user_id]
                self._write_atomic(data)
                return True
            return False

    def format_for_prompt(self, user_id: str) -> str:
        """
        Formatează memoria pentru injectare în prompt.

        Args:
            user_id: ID-ul utilizatorului.

        Returns:
            String formatat cu fapte și preferințe.
        """
        user = self.get_all_memory(user_id)
        facts = user.get("facts", [])
        prefs = user.get("preferences", {})

        if not facts and not prefs:
            return ""

        lines = ["[MEMORIE LOCALĂ]"]
        if facts:
            lines.append("Fapte cunoscute despre utilizator:")
            for i, fact in enumerate(facts, 1):
                lines.append(f"  {i}. {fact}")
        if prefs:
            lines.append("Preferințe:")
            for k, v in prefs.items():
                lines.append(f"  - {k}: {v}")

        return "\n".join(lines)
