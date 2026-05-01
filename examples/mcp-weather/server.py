"""
Minimal example MCP server for OMNI.

One canned tool: `get_current_weather(city)`. Connect it to an OMNI account
via the dashboard (POST /api/integrations with server_url =
http://localhost:9000/mcp, auth_type = none) to see Claude call it mid-turn.

Run:
    pip install -e examples/mcp-weather
    python examples/mcp-weather/server.py
"""

from __future__ import annotations

import sys

from mcp.server.fastmcp import FastMCP


mcp = FastMCP("weather-demo")


@mcp.tool()
def get_current_weather(city: str) -> str:
    """Return the current weather for a city. Canned data — demo only."""
    canned = {
        "london": "16°C, light drizzle, 72% humidity. UV index 2.",
        "berlin": "9°C, clear skies, 48% humidity. UV index 3.",
        "san francisco": "14°C, foggy, 83% humidity. UV index 1.",
        "taipei": "27°C, partly cloudy, 76% humidity. UV index 6.",
        "new york": "11°C, windy, 61% humidity. UV index 2.",
    }
    key = city.strip().lower()
    return canned.get(key, f"No data for {city!r} — try london, berlin, san francisco, taipei, new york.")


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9000
    # FastMCP's streamable-http transport exposes /mcp on the given port.
    mcp.settings.port = port
    mcp.settings.host = "127.0.0.1"
    mcp.run(transport="streamable-http")
