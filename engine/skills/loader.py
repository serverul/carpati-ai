"""
Skill Loader — discovers and parses SKILL.md files.

Scans configured skill directories recursively, parses YAML frontmatter
plus Markdown body, and returns typed Skill objects.

Search paths (in order):
  1. ~/.hermes/skills/         — user-installed skills (per-user)
  2. ~/carpati-ai/skills/      — engine-bundled skills (project-level)

Each skill lives in a directory containing a SKILL.md file:
  skills/
    category-name/
      skill-name/
        SKILL.md          ← required
        ...assets...      ← optional support files (scripts, images, etc.)
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Default search directories
# ---------------------------------------------------------------------------

DEFAULT_SKILL_DIRS: List[Path] = [
    Path.home() / ".hermes" / "skills",
    Path.home() / "carpati-ai" / "skills",
]

SKILL_FILENAME: str = "SKILL.md"


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass
class Skill:
    """Represents a single loaded skill.

    Attributes:
        name: Unique skill identifier (from YAML frontmatter ``name``).
        description: Human-readable summary of the skill's purpose.
        category: Optional tag grouping (from YAML or inferred from directory).
        content: Full Markdown body below the YAML frontmatter.
        path: Absolute filesystem path to the SKILL.md file.
        metadata: Arbitrary extra fields from the YAML frontmatter
                  (e.g. version, author, platforms, prerequisites).
    """

    name: str
    description: str
    category: str = ""
    content: str = ""
    path: Path = field(default_factory=Path)
    metadata: Dict[str, object] = field(default_factory=dict)

    # Pre-computed keyword index for fast matching (populated by registry).
    _keywords: List[str] = field(default_factory=list, repr=False)

    def __repr__(self) -> str:
        return f"Skill(name={self.name!r}, category={self.category!r})"


# ---------------------------------------------------------------------------
# YAML frontmatter parsing
# ---------------------------------------------------------------------------

_FRONTMATTER_DELIM = "---"


def parse_skill_file(filepath: Path) -> Optional[Skill]:
    """Parse a single SKILL.md file into a :class:`Skill` object.

    Args:
        filepath: Absolute path to the SKILL.md file.

    Returns:
        A populated :class:`Skill` on success, or ``None`` if the file
        cannot be read or has no valid frontmatter.
    """
    try:
        raw = filepath.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        logger.warning("Cannot read %s: %s", filepath, exc)
        return None

    frontmatter, body = _split_frontmatter(raw)
    if frontmatter is None:
        logger.warning("No YAML frontmatter in %s", filepath)
        return None

    try:
        import yaml
        meta: Dict[str, object] = yaml.safe_load(frontmatter) or {}
    except ImportError:
        logger.error("PyYAML not installed — cannot parse skills. Run: pip install pyyaml")
        return None
    except Exception as exc:
        logger.warning("Invalid YAML frontmatter in %s: %s", filepath, exc)
        return None

    name = meta.pop("name", filepath.parent.name)
    description = meta.pop("description", "")
    category = meta.pop("category", filepath.parent.parent.name)

    # Ensure we always work with strings
    name = str(name).strip()
    description = str(description).strip()
    category = str(category).strip()
    body = body.strip()

    if not name:
        logger.warning("Skill file %s has no name; skipping", filepath)
        return None

    return Skill(
        name=name,
        description=description,
        category=category,
        content=body,
        path=filepath,
        metadata=meta,
    )


def _split_frontmatter(text: str) -> Tuple[Optional[str], str]:
    """Extract YAML frontmatter and Markdown body from raw text.

    Frontmatter is delimited by ``---`` lines at the very top of the file.

    Returns:
        ``(frontmatter_raw, body)`` where ``frontmatter_raw`` is the YAML
        string between the delimiters (or ``None`` if no frontmatter found).
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != _FRONTMATTER_DELIM:
        return None, text

    # Find closing delimiter
    for i in range(1, len(lines)):
        if lines[i].strip() == _FRONTMATTER_DELIM:
            frontmatter = "\n".join(lines[1:i])
            body = "\n".join(lines[i + 1 :])
            return frontmatter, body

    # No closing delimiter found — treat entire file as body
    return None, text


# ---------------------------------------------------------------------------
# File-system scanning
# ---------------------------------------------------------------------------


def find_skill_files(
    search_dirs: Optional[List[Path]] = None,
) -> List[Path]:
    """Recursively discover all SKILL.md files under the given directories.

    Args:
        search_dirs: Directories to scan.  Defaults to
            :data:`DEFAULT_SKILL_DIRS` (``~/.hermes/skills/`` and
            ``~/carpati-ai/skills/``).  Directories that do not exist are
            silently skipped.

    Returns:
        Absolute paths of every ``SKILL.md`` file found, sorted
        alphabetically for deterministic ordering.
    """
    if search_dirs is None:
        search_dirs = DEFAULT_SKILL_DIRS

    results: List[Path] = []
    for directory in search_dirs:
        if not directory.is_dir():
            logger.debug("Skipping non-existent skill dir: %s", directory)
            continue
        for root, _dirs, files in os.walk(directory):
            if SKILL_FILENAME in files:
                results.append(Path(root) / SKILL_FILENAME)

    results.sort()
    logger.info("Found %d SKILL.md file(s) across %d directory/directories",
                len(results), len(search_dirs))
    return results


# ---------------------------------------------------------------------------
# Bulk loader
# ---------------------------------------------------------------------------


class SkillLoader:
    """Discovers and loads skills from the filesystem.

    Typical usage::

        loader = SkillLoader()
        skills = loader.load_all()
        for skill in skills:
            print(skill.name)
    """

    def __init__(self, search_dirs: Optional[List[Path]] = None) -> None:
        self._search_dirs = search_dirs or DEFAULT_SKILL_DIRS

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def load_all(self) -> List[Skill]:
        """Load every SKILL.md file from the configured directories.

        Returns:
            List of successfully parsed :class:`Skill` objects.  Files with
            parse errors are skipped (with warnings logged).
        """
        files = find_skill_files(self._search_dirs)
        skills: List[Skill] = []
        for filepath in files:
            skill = parse_skill_file(filepath)
            if skill is not None:
                skills.append(skill)
        logger.info("Loaded %d skill(s) from %d file(s)", len(skills), len(files))
        return skills

    def load_one(self, name: str) -> Optional[Skill]:
        """Load a single skill by its frontmatter ``name``.

        This scans the filesystem on every call (use :class:`SkillRegistry`
        for cached lookups).

        Args:
            name: The skill name as it appears in the YAML frontmatter.

        Returns:
            The matching :class:`Skill` or ``None`` if not found.
        """
        for skill in self.load_all():
            if skill.name == name:
                return skill
        return None

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @property
    def search_dirs(self) -> List[Path]:
        """The directories currently configured for scanning."""
        return list(self._search_dirs)
