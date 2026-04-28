"""
🏔️ Carpați AI — Mem0 Client Wrapper

Wrapper pentru API-ul Mem0 (hosted) care oferă memorie semantică
vectorizată. Se activează doar când MEM0_API_KEY e setat în env.
"""

import os
from typing import Any, Dict, List, Optional


class Mem0Client:
    """
    Client wrapper pentru Mem0 API.

    Folosește pachetul `mem0ai` pentru căutare semantică, adăugare
    de amintiri, și profilare utilizator.
    """

    def __init__(self, api_key: Optional[str] = None):
        """
        Inițializează clientul Mem0.

        Args:
            api_key: Cheia API Mem0. Dacă nu e setată,
                     se citește din env var MEM0_API_KEY.
        """
        self.api_key = api_key or os.environ.get("MEM0_API_KEY")
        self._client = None
        self._available = self.api_key is not None

    @property
    def available(self) -> bool:
        """Returnează True dacă Mem0 e disponibil (cheia API setată)."""
        return self._available

    @property
    def client(self):
        """Obține clientul Mem0 (cu lazy init)."""
        if not self._available:
            return None
        if self._client is None:
            try:
                from mem0 import MemoryClient
                self._client = MemoryClient(api_key=self.api_key)
            except Exception:
                self._available = False
                self._client = None
                return None
        return self._client

    def search(self, query: str, user_id: str, top_k: int = 10) -> List[Dict[str, Any]]:
        """
        Caută amintiri relevante semantic.

        Args:
            query: Textul căutării.
            user_id: ID-ul utilizatorului.
            top_k: Numărul maxim de rezultate.

        Returns:
            Listă de amintiri relevante, fiecare cu 'memory' și 'score'.
        """
        c = self.client
        if c is None:
            return []

        try:
            result = c.search(query, filters={"user_id": user_id})
            memories = result.get("results", [])
            return memories[:top_k]
        except Exception:
            return []

    def add(self, messages: Any, user_id: str) -> bool:
        """
        Adaugă o amintire în Mem0.

        Args:
            messages: Mesajul sau lista de mesaje de memorat.
                      Poate fi string, dict, sau listă de dict-uri.
            user_id: ID-ul utilizatorului.

        Returns:
            True dacă amintirea a fost adăugată cu succes.
        """
        c = self.client
        if c is None:
            return False

        try:
            # Normalize messages to the format Mem0 expects
            if isinstance(messages, str):
                msgs = [{"role": "user", "content": messages}]
            elif isinstance(messages, dict):
                msgs = [messages]
            else:
                msgs = list(messages)

            c.add(msgs, user_id=user_id)
            return True
        except Exception:
            return False

    def get_profile(self, user_id: str) -> Dict[str, Any]:
        """
        Obține profilul extras de Mem0 pentru un utilizator.

        Args:
            user_id: ID-ul utilizatorului.

        Returns:
            Dicționar cu profilul utilizatorului (sumarizat de Mem0).
        """
        c = self.client
        if c is None:
            return {}

        try:
            summary = c.get_summary(filters={"user_id": user_id})
            return summary or {}
        except Exception:
            return {}

    def format_for_prompt(self, query: str, user_id: str) -> str:
        """
        Formatează amintirile Mem0 pentru injectare în prompt.

        Args:
            query: Query-ul curent (pentru căutare contextuală).
            user_id: ID-ul utilizatorului.

        Returns:
            String formatat cu amintiri relevante.
        """
        if not self.available:
            return ""

        memories = self.search(query, user_id, top_k=10)
        if not memories:
            return ""

        lines = ["[MEMORIE SEMANTICĂ — Mem0]"]
        lines.append("Amintiri relevante pentru contextul curent:")
        for i, mem in enumerate(memories, 1):
            text = mem.get("memory", str(mem))
            score = mem.get("score", 0)
            lines.append(f"  {i}. {text} (relevanță: {score:.2f})")

        return "\n".join(lines)
