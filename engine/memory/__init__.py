"""
🏔️ Carpați AI — Memory System

Sistem complet de memorie care combină:
1. Mem0 — memorie semantică vectorizată (când MEM0_API_KEY e setat)
2. File Store — memorie locală persistentă (JSON)
3. Session Search — căutare în istoricul sesiunilor Hermes

MemoryManager orchestrează toate cele trei surse și oferă o
interfață unificată pentru injectarea memoriei în prompt-uri.
"""

from typing import Any, Dict, List, Optional

from .file_store import FileStore
from .mem0 import Mem0Client
from .session import SessionSearch


class MemoryManager:
    """
    Manager central pentru sistemul de memorie Carpați AI.

    Orchestrează:
    - Mem0 (memorie semantică)
    - File Store (memorie locală)
    - Session Search (istoric conversații)

    Usage:
        mm = MemoryManager()
        context = mm.get_relevant("ce faci cu ANAF-ul?", user_id="user_123")
        mm.add_fact("Utilizatorul e PFA în IT", user_id="user_123")
    """

    def __init__(
        self,
        mem0_api_key: Optional[str] = None,
        file_store_path: Optional[str] = None,
        sessions_dir: Optional[str] = None,
    ):
        """
        Inițializează MemoryManager cu toate cele trei subsisteme.

        Args:
            mem0_api_key: Cheia API Mem0 (default: din env MEM0_API_KEY).
            file_store_path: Calea fișierului JSON local.
            sessions_dir: Directorul cu sesiunile Hermes.
        """
        self.mem0 = Mem0Client(api_key=mem0_api_key)
        self.file_store = FileStore(file_path=file_store_path)
        self.session_search = SessionSearch(sessions_dir=sessions_dir)

    # ── API Public ─────────────────────────────────────────────

    def get_relevant(self, query: str, user_id: str) -> str:
        """
        Returnează memoria formatată pentru injectare în prompt.

        Combină rezultate din Mem0, file store și sesiuni,
        structurate pentru a fi adăugate în system prompt.

        Args:
            query: Query-ul curent al utilizatorului.
            user_id: ID-ul utilizatorului.

        Returns:
            String formatat cu toată memoria relevantă.
        """
        sections: List[str] = []

        # 1. Mem0 — memorie semantică
        mem0_section = self.mem0.format_for_prompt(query, user_id)
        if mem0_section:
            sections.append(mem0_section)

        # 2. File store — fapte locale relevante
        file_section = self.file_store.format_for_prompt(user_id)
        if file_section:
            sections.append(file_section)

        # 3. Session search — istoric conversational
        session_section = self.session_search.format_for_prompt(query)
        if session_section:
            sections.append(session_section)

        if not sections:
            return ""

        return "\n\n".join(sections)

    def add_fact(self, fact: str, user_id: str) -> bool:
        """
        Adaugă un fapt despre utilizator în ambele sisteme de memorie.

        Salvează local și, dacă Mem0 e disponibil, și în memoria semantică.

        Args:
            fact: Faptul de memorat (text descriptiv).
            user_id: ID-ul utilizatorului.

        Returns:
            True dacă faptul a fost salvat cu succes (local sau Mem0).
        """
        success = False

        # Salvează local
        if self.file_store.add_fact(user_id, fact):
            success = True

        # Salvează în Mem0 dacă e disponibil
        if self.mem0.available:
            mem0_ok = self.mem0.add(fact, user_id)
            success = success or mem0_ok

        return success

    def search_sessions(self, query: str) -> List[str]:
        """
        Caută în istoricul sesiunilor Hermes.

        Args:
            query: Textul de căutat.

        Returns:
            Listă de fragmente relevante din sesiuni.
        """
        return self.session_search.search_sessions(query)

    def get_preferences(self, user_id: str) -> Dict[str, Any]:
        """
        Returnează preferințele unui utilizator.

        Combinează preferințele din file store cu profilul Mem0
        (dacă disponibil).

        Args:
            user_id: ID-ul utilizatorului.

        Returns:
            Dicționar cu preferințe.
        """
        prefs: Dict[str, Any] = {}

        # Preferințe locale
        local_prefs = self.file_store.get_preferences(user_id)
        prefs.update(local_prefs)

        # Profil Mem0 (preferințe extrase automat)
        if self.mem0.available:
            mem0_profile = self.mem0.get_profile(user_id)
            if mem0_profile:
                # Adăugăm doar ce nu există deja
                for k, v in mem0_profile.items():
                    if k not in prefs:
                        prefs[k] = v

        return prefs

    # ── Metode auxiliare ──────────────────────────────────────

    def set_preference(self, user_id: str, key: str, value: Any) -> bool:
        """
        Setează o preferință pentru utilizator (local).

        Args:
            user_id: ID-ul utilizatorului.
            key: Cheia preferinței.
            value: Valoarea.

        Returns:
            True.
        """
        return self.file_store.set_preference(user_id, key, value)

    def get_facts(self, user_id: str) -> List[str]:
        """
        Returnează toate faptele locale pentru un utilizator.

        Args:
            user_id: ID-ul utilizatorului.

        Returns:
            Listă de fapte.
        """
        return self.file_store.get_facts(user_id)

    def delete_user(self, user_id: str) -> bool:
        """
        Șterge toate datele locale ale unui utilizator.

        Args:
            user_id: ID-ul utilizatorului.

        Returns:
            True dacă utilizatorul a fost găsit și șters.
        """
        return self.file_store.delete_user(user_id)

    @property
    def mem0_available(self) -> bool:
        """Returnează True dacă Mem0 e configurat și disponibil."""
        return self.mem0.available
