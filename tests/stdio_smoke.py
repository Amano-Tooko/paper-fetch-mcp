"""Local MCP handshake, discovery and offline call."""
import asyncio
import sys
import json
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run():
    params = StdioServerParameters(command=sys.executable, args=["-B", "-m", "paper_fetch_mcp"])
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await session.initialize()
        names = sorted(tool.name for tool in (await session.list_tools()).tools)
        print(names)
        assert set(names) >= {"paper_fetch", "paper_search", "paper_fetch_many",
                              "paper_fetch_url", "paper_bibtex", "paper_zotero", "paper_hotspots"}
        r = await session.call_tool("paper_fetch", {"doi": "invalid"})
        assert not r.model_dump(by_alias=True)["isError"] and "Invalid DOI" in r.content[0].text
        print("Invalid DOI returned as structured failure")
        src = Path(__file__).resolve().parents[1] / "examples" / "topics.jsonl"
        with tempfile.TemporaryDirectory() as out:
            response = await session.call_tool("paper_hotspots", {
                "topics": {"Solar": ["solar panels", "photovoltaics"],
                           "Storage": ["energy storage", "battery"], "Cities": ["cities", "urban planning"]},
                "jsonl_path": str(src), "out_dir": out, "incomplete_years": [2024]})
            result = json.loads(response.content[0].text)
            assert result["ok"] and result["sample_size"] == 8, result
            data = json.loads(Path(result["data"]).read_text("utf8"))
            assert data["scope"]["internal_edges"] == 8
            assert data["citations"][1]["edges"] == 3 and data["citations"][3]["edges"] == 4
            assert "Annual sample shares" in Path(result["report"]).read_text("utf8")
            print("Hotspot report OK: 8 works, 8 edges, Solar to Storage 3, reverse 4")


asyncio.run(run())
