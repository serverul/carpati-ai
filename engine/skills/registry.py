"""
Skill Registry — cached, keyword-aware skill lookup.

Wraps :class:`SkillLoader` with an in-memory cache and provides
auto-detection of relevant skills based on keyword matching against
user messages.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set

from .loader import DEFAULT_SKILL_DIRS, Skill, SkillLoader, parse_skill_file

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Words that don't add signal for keyword matching.
_STOP_WORDS: Set[str] = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "is", "are", "was", "were", "be", "been",
    "being", "have", "has", "had", "do", "does", "did", "will", "would",
    "could", "should", "may", "might", "can", "shall", "you", "your",
    "i", "me", "my", "we", "us", "our", "it", "its", "they", "them",
    "their", "this", "that", "these", "those", "not", "no", "nor",
    "so", "if", "then", "else", "when", "where", "how", "all", "each",
    "every", "both", "few", "more", "most", "other", "some", "such",
    "only", "own", "same", "just", "about", "above", "after", "again",
    "against", "between", "into", "through", "during", "before",
    "while", "any", "as", "up", "down", "out", "off", "over", "under",
    "very", "too", "also", "now",
}

# Minimum word length to consider for matching.
_MIN_WORD_LENGTH: int = 3

# Scoring weights for the relevance algorithm.
_WEIGHT_NAME: int = 10
_WEIGHT_DESCRIPTION: int = 3
_WEIGHT_CATEGORY: int = 2
_WEIGHT_CONTENT: int = 1


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------


class SkillRegistry:
    """In-memory registry of all available skills with relevance search.

    Caches loaded skills on first access so repeated lookups are instant.
    Supports keyword-based auto-detection of relevant skills from user
    messages (e.g. "remind me to buy milk" → apple-reminders).

    Typical usage::

        registry = SkillRegistry()
        registry.refresh()                          # optional force reload

        # Find skills relevant to a user message
        skills = registry.find_relevant("create a note about meeting notes")
        for s in skills:
            print(s.name, s.description)

        # Load a known skill by name
        obsidian = registry.load_skill("obsidian")

        # List all skills in a category
        apple_skills = registry.list_all(category="apple")
    """

    def __init__(
        self,
        search_dirs: Optional[List[Path]] = None,
        auto_load: bool = True,
    ) -> None:
        """Create a new registry.

        Args:
            search_dirs: Directories to scan for SKILL.md files.
                Defaults to :data:`DEFAULT_SKILL_DIRS`.
            auto_load: If ``True`` (default), immediately loads all skills
                from the filesystem into the cache.
        """
        self._loader = SkillLoader(search_dirs)
        self._cache: Dict[str, Skill] = {}
        self._loaded: bool = False

        if auto_load:
            self._load_if_needed()

    # ------------------------------------------------------------------
    # Public API — relevance search
    # ------------------------------------------------------------------

    def find_relevant(
        self,
        query: str,
        limit: int = 5,
        min_score: int = 0,
    ) -> List[Skill]:
        """Return skills ranked by relevance to a user message.

        The relevance algorithm tokenises the *query* into lowercase
        keywords (stripping stop-words and short tokens), then scores each
        cached skill by how many keywords appear in its **name** (weight
        ×10), **description** (×3), **category** (×2), and **content** (×1).

        Args:
            query: Free-text user message to match against.
            limit: Maximum number of skills to return (default 5).
            min_score: Only return skills whose relevance score is at
                least this value.  Use ``0`` to include all matches.

        Returns:
            Skills sorted by relevance score (highest first), capped at
            ``limit``.
        """
        self._load_if_needed()

        keywords = self._tokenize(query)
        if not keywords:
            return []

        scored: List[tuple[int, Skill]] = []
        for skill in self._cache.values():
            score = self._score_skill(skill, keywords)
            if score >= min_score:
                scored.append((score, skill))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [skill for _score, skill in scored[:limit]]

    # ------------------------------------------------------------------
    # Public API — direct lookups
    # ------------------------------------------------------------------

    def load_skill(self, name: str) -> Optional[Skill]:
        """Retrieve a skill by its frontmatter ``name`` (cached).

        Args:
            name: The skill name (case-sensitive).

        Returns:
            The matching :class:`Skill` or ``None``.
        """
        self._load_if_needed()
        return self._cache.get(name)

    def list_all(self, category: Optional[str] = None) -> List[Skill]:
        """Return all known skills, optionally filtered by category.

        Args:
            category: If given, only skills whose ``.category`` equals
                this value (case-insensitive) are returned.

        Returns:
            Skills sorted alphabetically by name.
        """
        self._load_if_needed()
        skills = list(self._cache.values())
        if category is not None:
            cat_lower = category.lower()
            skills = [s for s in skills if s.category.lower() == cat_lower]
        skills.sort(key=lambda s: s.name)
        return skills

    # ------------------------------------------------------------------
    # Public API — cache management
    # ------------------------------------------------------------------

    def refresh(self) -> None:
        """Force a full reload from the filesystem, discarding any cache."""
        logger.info("Refreshing skill registry…")
        self._cache.clear()
        self._loaded = False
        self._load_if_needed()

    def invalidate(self, name: str) -> Optional[Skill]:
        """Remove a single skill from the cache and return the stale copy.

        The next call to :meth:`load_skill` or :meth:`find_relevant` will
        re-read it from disk.
        """
        return self._cache.pop(name, None)

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def skill_count(self) -> int:
        """Total number of skills currently cached."""
        self._load_if_needed()
        return len(self._cache)

    @property
    def categories(self) -> List[str]:
        """Unique, sorted list of all categories present in the cache."""
        self._load_if_needed()
        cats: Set[str] = {s.category for s in self._cache.values() if s.category}
        return sorted(cats)

    # ------------------------------------------------------------------
    # Internal — loading
    # ------------------------------------------------------------------

    def _load_if_needed(self) -> None:
        """Populate the cache on first access (idempotent)."""
        if self._loaded:
            return

        skills = self._loader.load_all()
        for skill in skills:
            # If a skill with the same name already exists (e.g. from a
            # different search path), the first-loaded one wins.
            if skill.name not in self._cache:
                self._cache[skill.name] = skill

        self._loaded = True
        logger.debug("Cache populated with %d skill(s)", len(self._cache))

    # ------------------------------------------------------------------
    # Internal — keyword matching
    # ------------------------------------------------------------------

    @staticmethod
    def _tokenize(text: str) -> List[str]:
        """Extract meaningful lowercase keywords from a free-text query.

        Strips punctuation, splits on whitespace, removes stop-words
        and tokens shorter than :data:`_MIN_WORD_LENGTH`, then
        deduplicates while preserving order.
        """
        # Normalize: lowercase, replace non-alphanumeric with space
        cleaned = re.sub(r"[^a-zăâîșț0-9\s]", " ", text.lower())
        tokens = cleaned.split()
        seen: Set[str] = set()
        keywords: List[str] = []
        for token in tokens:
            if token in _STOP_WORDS or len(token) < _MIN_WORD_LENGTH:
                continue
            if token not in seen:
                seen.add(token)
                keywords.append(token)
        return keywords

    @staticmethod
    def _score_skill(skill: Skill, keywords: List[str]) -> int:
        """Compute a relevance score for a skill against query keywords.

        Score = sum of per-field weights for every keyword found.
        """
        score = 0
        name_lower = skill.name.lower()
        desc_lower = skill.description.lower()
        cat_lower = skill.category.lower()
        content_lower = skill.content.lower()

        for kw in keywords:
            if kw in name_lower:
                score += _WEIGHT_NAME
            if kw in desc_lower:
                score += _WEIGHT_DESCRIPTION
            if kw in cat_lower:
                score += _WEIGHT_CATEGORY
            if kw in content_lower:
                score += _WEIGHT_CONTENT

        return score
