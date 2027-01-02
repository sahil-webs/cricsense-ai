import asyncio

from mcp import Client

from agent.tools import TOOLS
from mcp_server.server import server


def test_mcp_offers_the_same_tools(real_data):
    async def go():
        async with Client(server) as client:
            names = {t.name for t in (await client.list_tools()).tools}
            result = await client.call_tool("win_probability", {"runs_needed": 48, "balls_left": 30, "wickets_left": 7})
            return names, str(result.content)
    names, text = asyncio.run(go())
    assert names == set(TOOLS) and "chasing_team_win_percent" in text
