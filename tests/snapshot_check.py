"""Optional offline regression for the public title-count snapshot. No data is bundled."""
import json
import sys
import tempfile
from pathlib import Path

from paper_fetch_mcp.hotspots import paper_hotspots


def check(path):
    groups = {
        "Bearing": ["bearing", "bearings"],
        "Adaptation": ["domain adaptation"],
        "Generalization": ["domain generalization", "domain generalisation"],
    }
    with tempfile.TemporaryDirectory() as out:
        r = paper_hotspots(groups, str(path), out)
        assert r.ok, r.message
        data = json.loads(Path(r.data).read_text("utf8"))
        selected = [p for p in data["papers"] if "Bearing" in p["tags"] and len(p["tags"]) > 1]
        assert all(p["doi"] for p in selected)
        assert data["scope"]["expansion_detected"]
        totals = [r.sample_size, *[c["papers"] for c in data["cooccurrence"][:3]],
                  len({p["doi"] for p in selected})]
        print("Works / Bearing / Adaptation / Generalization / distinct DOIs", totals)
        assert totals == [8084, 1897, 48, 11, 59]


if __name__ == "__main__":
    check(Path(sys.argv[1]))
