"""Small HTTP helper for public JSON APIs."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import aiohttp


async def fetch_json(url: str, params: Mapping[str, str], *, timeout: float) -> Any:
    """Fetch a JSON document.

    Args:
        url: Endpoint URL
        params: Query parameters
        timeout: Maximum seconds for the whole request

    Returns:
        Decoded JSON

    Raises:
        aiohttp.ClientError: If the request fails or returns an error status
        TimeoutError: If the server takes too long
        ValueError: If the response is not valid JSON
    """
    client_timeout = aiohttp.ClientTimeout(total=timeout)
    async with (
        aiohttp.ClientSession(timeout=client_timeout) as session,
        session.get(url, params=params) as response,
    ):
        response.raise_for_status()
        # The suggestions API labels its JSON as text/javascript
        return await response.json(content_type=None)
