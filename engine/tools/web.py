"""
Carpați AI — Web Tool

Web search și web extraction folosind requests (stdlib nu are HTTP client async,
dar folosim asyncio.to_thread pentru a nu bloca event loop-ul).

Web search: folosește DuckDuckGo HTML (fără API key).
Web extract: preia conținutul unei pagini web.

Fără dependențe externe — doar stdlib + asyncio.
"""

import asyncio
import urllib.request
import urllib.error
import urllib.parse
import re
import html as html_mod
from typing import Any, Dict, List, Optional
from . import ToolResult


# ── Web Search ───────────────────────────────────────────────────────────

# DuckDuckGo HTML search (no API key needed)
_DDG_SEARCH_URL = "https://html.duckduckgo.com/html/"


async def web_search(query: str, limit: int = 5) -> ToolResult:
    """
    Caută pe web folosind DuckDuckGo.

    Args:
        query: Termenul de căutare.
        limit: Numărul maxim de rezultate (default: 5, max: 20).

    Returns:
        ToolResult cu listă de {url, title, snippet} în data['results'].
    """
    limit = min(max(1, int(limit)), 20)  # clamp 1-20

    try:
        results = await asyncio.to_thread(_duckduckgo_search, query, limit)

        return ToolResult(
            success=True,
            data={
                "query": query,
                "results": results,
                "count": len(results),
            },
            metadata={
                "tool": "web.web_search",
                "query": query,
                "limit": limit,
                "count": len(results),
            },
        )

    except Exception as e:
        return ToolResult(
            success=False,
            error=f"Eroare la căutarea web: {type(e).__name__}: {e}",
            metadata={"tool": "web.web_search", "query": query},
        )


def _duckduckgo_search(query: str, limit: int) -> List[Dict[str, str]]:
    """
    Caută pe DuckDuckGo și parsează HTML-ul returnat.

    Returnează o listă de {url, title, snippet}.
    """
    params = urllib.parse.urlencode({"q": query})
    url = f"{_DDG_SEARCH_URL}?{params}"

    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
        },
    )

    with urllib.request.urlopen(req, timeout=15) as response:
        html_content = response.read().decode("utf-8", errors="replace")

    results = _parse_duckduckgo_html(html_content, limit)
    return results


def _parse_duckduckgo_html(html_text: str, limit: int) -> List[Dict[str, str]]:
    """
    Parsează HTML-ul DuckDuckGo și extrage rezultatele.
    """
    results = []

    # Each result is in a div with class "result"
    # Pattern: <a class="result__a" href="URL">TITLE</a> ... <a class="result__snippet">SNIPPET</a>
    # Regex-based extraction (simplu, fără parser HTML extern)

    # Find all result blocks
    result_blocks = re.split(r'<div class="[^"]*result[^"]*"', html_text)[1:]

    for block in result_blocks[:limit]:
        url_match = re.search(
            r'<a[^>]*class="[^"]*result__a[^"]*"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
            block,
            re.DOTALL,
        )
        if not url_match:
            # Alternative: look for uddg= URL
            url_match = re.search(r'uddg=([^"&\'#]+)', block)

        snippet_match = re.search(
            r'<a[^>]*class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</a>',
            block,
            re.DOTALL,
        )

        url = ""
        title = ""
        snippet = ""

        if url_match:
            if len(url_match.groups()) >= 2:
                url = urllib.parse.unquote(url_match.group(1))
                title = _clean_html(url_match.group(2))
            else:
                url = urllib.parse.unquote(url_match.group(1))

        if snippet_match:
            snippet = _clean_html(snippet_match.group(1))

        # Try alternate extraction if URL still empty
        if not url:
            alt_url = re.search(r'href="(https?://[^"]+)"', block)
            if alt_url:
                url = alt_url.group(1)
            # Try uddg= extraction
            if not url:
                uddg = re.search(r'uddg=([^"&\'#\s]+)', block)
                if uddg:
                    url = urllib.parse.unquote(uddg.group(1))

        # Try alternate title
        if not title:
            alt_title = re.search(r'<a[^>]*class="[^"]*result__a[^"]*"[^>]*>(.*?)</a>', block, re.DOTALL)
            if alt_title:
                title = _clean_html(alt_title.group(1))

        if url:
            results.append({
                "url": url,
                "title": title.strip() if title else url,
                "snippet": snippet.strip() if snippet else "",
            })

    return results


def _clean_html(text: str) -> str:
    """Elimină tag-urile HTML și entitățile."""
    # Remove HTML tags
    text = re.sub(r'<[^>]+>', '', text)
    # Decode HTML entities
    text = html_mod.unescape(text)
    # Normalize whitespace
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


# ── Web Extract ──────────────────────────────────────────────────────────

async def web_extract(url: str) -> ToolResult:
    """
    Extrage conținutul text al unei pagini web.

    Args:
        url: URL-ul paginii de extras.

    Returns:
        ToolResult cu conținutul HTML și text extras în data.
    """
    try:
        html_text, final_url = await asyncio.to_thread(_fetch_page, url)

        # Extract readable text
        text = _extract_text(html_text)

        return ToolResult(
            success=True,
            data={
                "url": final_url,
                "html": html_text,
                "text": text,
                "html_size": len(html_text),
                "text_size": len(text),
            },
            metadata={
                "tool": "web.web_extract",
                "url": final_url,
                "html_size": len(html_text),
            },
        )

    except urllib.error.HTTPError as e:
        return ToolResult(
            success=False,
            error=f"Eroare HTTP {e.code} la accesarea URL-ului: {url}",
            metadata={"tool": "web.web_extract", "url": url, "http_code": e.code},
        )
    except urllib.error.URLError as e:
        return ToolResult(
            success=False,
            error=f"URL invalid sau inaccesibil: {e.reason}",
            metadata={"tool": "web.web_extract", "url": url},
        )
    except Exception as e:
        return ToolResult(
            success=False,
            error=f"Eroare la extragerea paginii: {type(e).__name__}: {e}",
            metadata={"tool": "web.web_extract", "url": url},
        )


def _fetch_page(url: str) -> tuple:
    """Preia o pagină web și returnează (html, final_url)."""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
        },
    )

    with urllib.request.urlopen(req, timeout=15) as response:
        html_content = response.read().decode(
            response.headers.get_content_charset() or "utf-8", errors="replace"
        )
        final_url = response.geturl()

    return html_content, final_url


def _extract_text(html_text: str) -> str:
    """
    Extrage text lizibil din HTML.
    Elimină script-uri, style-uri, și tag-uri.
    """
    # Remove script and style sections
    text = re.sub(r'<script[^>]*>.*?</script>', '', html_text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'<head[^>]*>.*?</head>', '', text, flags=re.DOTALL | re.IGNORECASE)

    # Remove HTML comments
    text = re.sub(r'<!--.*?-->', '', text, flags=re.DOTALL)

    # Replace block elements with newlines
    block_elements = [
        'p', 'div', 'article', 'section', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
        'li', 'tr', 'br', 'pre', 'blockquote', 'table', 'ul', 'ol', 'dl',
        'header', 'footer', 'main', 'nav', 'aside', 'figure', 'figcaption',
    ]
    for tag in block_elements:
        text = re.sub(rf'</?{tag}[^>]*>', '\n', text, flags=re.IGNORECASE)

    # Remove remaining HTML tags
    text = re.sub(r'<[^>]+>', ' ', text)

    # Decode HTML entities
    text = html_mod.unescape(text)

    # Clean up whitespace
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = re.sub(r'^\s+', '', text)
    text = re.sub(r'\s+$', '', text)

    return text.strip()


# ── Schemas ──────────────────────────────────────────────────────────────────

WEB_SCHEMAS = [
    {
        "name": "web_search",
        "description": "Caută pe web folosind DuckDuckGo. Returnează URL-uri, titluri și fragmente relevante.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Termenul de căutare.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Numărul maxim de rezultate (1-20, default: 5).",
                    "default": 5,
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "web_extract",
        "description": "Extrage conținutul text al unei pagini web — preia HTML-ul și extrage textul lizibil.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "URL-ul paginii de extras.",
                },
            },
            "required": ["url"],
        },
    },
]
