"""
Carpați AI — Skill System
=========================

Skill loader and registry for the Carpați AI engine.
Loads SKILL.md files from ~/.hermes/skills/ and ~/carpati-ai/skills/ directories,
parses YAML frontmatter, and provides keyword-based auto-detection
of relevant skills from user messages.
"""

from .loader import Skill, SkillLoader, find_skill_files, parse_skill_file
from .registry import SkillRegistry

__all__ = [
    "Skill",
    "SkillLoader",
    "SkillRegistry",
    "find_skill_files",
    "parse_skill_file",
]
