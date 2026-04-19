#!/usr/bin/env python3
"""
Brave Search Tool

Native Brave Search API backend for hermes-agent web search.
Uses the Brave Web Search API (https://api.search.brave.com).

Requires BRAVE_API_KEY or BRAVE_SEARCH_API_KEY environment variable.
Zero additional dependencies — uses only httpx (already a hermes-agent dependency).
"""

import json
import logging
import os
from typing import Dict, Any, List

import httpx

logger = logging.getLogger(__name__)

BRAVE_SEARCH_URL = "https://api.search.brave.com/res/v1/web/search"


def _get_brave_api_key() -> str:
    """Return the Brave API key from environment, or empty string."""
    return (os.getenv("BRAVE_API_KEY") or os.getenv("BRAVE_SEARCH_API_KEY") or "").strip()


def check_brave_api_key() -> bool:
    """Return True if a Brave API key is available."""
    return bool(_get_brave_api_key())


def brave_search(query: str, limit: int = 5) -> Dict[str, Any]:
    """Search the web using Brave Search API.

    Args:
        query: The search query.
        limit: Maximum number of results to return (max 20).

    Returns:
        Normalized search results in the standard hermes web search format:
        ``{"success": True, "data": {"web": [{"title", "url", "description"}, ...]}}``
    """
    api_key = _get_brave_api_key()
    if not api_key:
        return {"success": False, "error": "BRAVE_API_KEY or BRAVE_SEARCH_API_KEY not set"}

    headers = {
        "Accept": "application/json",
        "Accept-Encoding": "gzip",
        "X-Subscription-Token": api_key,
    }
    params = {
        "q": query,
        "count": min(limit, 20),
    }

    try:
        with httpx.Client(timeout=30) as client:
            response = client.get(BRAVE_SEARCH_URL, headers=headers, params=params)
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as e:
        logger.error("Brave Search API error: %s", e)
        return {"success": False, "error": f"Brave API error: {e.response.status_code} {e.response.text[:200]}"}
    except httpx.RequestError as e:
        logger.error("Brave Search request error: %s", e)
        return {"success": False, "error": f"Brave Search request failed: {e}"}

    # Normalize results to hermes standard format
    web_results: List[Dict[str, str]] = []
    for result in data.get("web", {}).get("results", []):
        web_results.append({
            "title": result.get("title", ""),
            "url": result.get("url", ""),
            "description": result.get("description", ""),
        })

    return {"success": True, "data": {"web": web_results[:limit]}}


def brave_extract(urls: List[str]) -> List[Dict[str, Any]]:
    """Extract content from URLs using Brave Search Summarizer API.

    Brave doesn't have a dedicated extract/scrape endpoint like Firecrawl,
    so this searches for the URL and returns any available content.

    Args:
        urls: List of URLs to extract content from.

    Returns:
        List of document dicts with ``{url, title, content, metadata}``.
    """
    api_key = _get_brave_api_key()
    if not api_key:
        return [{"url": u, "title": "", "content": "Error: BRAVE_API_KEY not set", "metadata": {}} for u in urls]

    headers = {
        "Accept": "application/json",
        "Accept-Encoding": "gzip",
        "X-Subscription-Token": api_key,
    }

    results: List[Dict[str, Any]] = []
    with httpx.Client(timeout=30) as client:
        for url in urls:
            try:
                params = {"q": url, "count": 1}
                response = client.get(BRAVE_SEARCH_URL, headers=headers, params=params)
                response.raise_for_status()
                data = response.json()

                # Try to find the matching result
                web_results = data.get("web", {}).get("results", [])
                if web_results:
                    best = web_results[0]
                    results.append({
                        "url": best.get("url", url),
                        "title": best.get("title", ""),
                        "content": best.get("description", ""),
                        "metadata": {"extra_snippets": best.get("extra_snippets", [])},
                    })
                else:
                    results.append({
                        "url": url,
                        "title": "",
                        "content": "No content found via Brave Search for this URL.",
                        "metadata": {},
                    })
            except (httpx.HTTPStatusError, httpx.RequestError) as e:
                logger.error("Brave extract error for %s: %s", url, e)
                results.append({
                    "url": url,
                    "title": "",
                    "content": f"Error extracting URL: {e}",
                    "metadata": {},
                })

    return results


# No standalone tool registration — brave_search() and brave_extract() are
# called by web_tools.py when the backend is set to "brave".
