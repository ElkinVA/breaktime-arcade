"""Генерация CSS-файла темы из токенов (§2.7)."""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

from apps.theme.models import ThemeTokenSet


def compile_theme_css(tokens: dict[str, str]) -> str:
    """Возвращает CSS с :root { ... } из словаря токенов."""
    lines = [":root {"]
    for key, value in sorted(tokens.items()):
        if not key.startswith("--"):
            key = f"--{key}"
        lines.append(f"  {key}: {value};")
    lines.append("}")
    return "\n".join(lines)


def compute_theme_hash(css: str) -> str:
    """SHA-256 первых 16 символов."""
    return hashlib.sha256(css.encode("utf-8")).hexdigest()[:16]


@lru_cache(maxsize=1)
def _default_theme() -> tuple[str, str]:
    # The hashed endpoint and the static fallback use the same two palettes.
    tokens = Path(__file__).resolve().parents[3] / "static" / "src" / "css" / "tokens.css"
    css = tokens.read_text(encoding="utf-8")
    return compute_theme_hash(css), css


def get_active_theme_css() -> tuple[str, str]:
    theme = ThemeTokenSet.objects.filter(is_active=True).first()
    if theme is None:
        return _default_theme()
    return theme.hash, compile_theme_css(theme.tokens)
