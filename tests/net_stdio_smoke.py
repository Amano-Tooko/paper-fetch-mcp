"""Real MCP transport. Default provider is synthetic. --live makes at most two anonymous requests."""
import asyncio
import json
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

FAKE = """
import io, json, urllib.parse, urllib.request
from paper_fetch_mcp.server import main
def fake(url, timeout):
    params = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    page = int(params['page'][0])
    assert params['per_page'] == ['2']
    assert page in (1, 2)
    rows = [dict(id='W'+str(i), title='Solar storage', publication_year=2020)
            for i in range(2*page-1, 2*page+1)]
    return io.BytesIO(json.dumps(dict(results=rows, meta=dict(count=8, page=page))).encode())
urllib.request.urlopen = fake
main()
"""


async def run(live):
    args = ["-B", "-m", "paper_fetch_mcp"] if live else ["-B", "-c", FAKE]
    params = StdioServerParameters(command=sys.executable, args=args)
    print("live anonymous" if live else "simulated OpenAlex", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        options = dict(topics={"Solar": ["solar"], "Storage": ["storage"]},
                       source="openalex", query="solar energy", start_year=2020, end_year=2021,
                       limit=4, page_budget=1, page_size=2, out_dir=tmp)
        async with stdio_client(params) as streams, ClientSession(*streams) as session:
            await session.initialize()
            for page, reason in enumerate(["page_budget", "limit"], 1):
                response = await session.call_tool("paper_hotspots", options)
                assert not response.model_dump(by_alias=True)["isError"]
                result = json.loads(response.content[0].text)
                print(page, result["pages_fetched"], result["sample_size"], result["available"],
                      result["stop_reason"], flush=True)
                assert result["ok"] and result["stop_reason"] == reason, result["message"]
                assert result["pages_fetched"] == page and result["sample_size"] == page * 2
                assert result["resumable"] == (page == 1)
                assert Path(result["report"]).is_file()
                saved = Path(result["snapshot"]).read_text("utf8").splitlines()
                assert len({json.loads(line)["id"] for line in saved}) == page * 2
                options["resume_from"] = result["checkpoint"]
            offline = await session.call_tool("paper_hotspots", dict(
                topics=options["topics"], jsonl_path=result["snapshot"], out_dir=tmp))
            replay = json.loads(offline.content[0].text)
            assert replay["sample_size"] == 4 and replay["stop_reason"] == "local"
            print("Offline replay OK")


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1:] == ["--live"]))
