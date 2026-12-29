"""Local MCP handshake, discovery and offline call."""
import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run():
    params = StdioServerParameters(command=sys.executable, args=["-B", "-m", "paper_fetch_mcp"])
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await session.initialize()
        names = sorted(tool.name for tool in (await session.list_tools()).tools)
        print(names)
        assert set(names) >= {"paper_fetch", "paper_search", "paper_fetch_many",
                              "paper_fetch_url", "paper_bibtex", "paper_zotero"}
        r = await session.call_tool("paper_fetch", {"doi": "invalid"})
        assert not r.model_dump(by_alias=True)["isError"] and "Invalid DOI" in r.content[0].text
        print("Invalid DOI returned as structured failure")


asyncio.run(run())
