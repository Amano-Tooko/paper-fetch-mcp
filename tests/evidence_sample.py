"""Regenerate the offline example from real result objects with synthetic inputs."""
import json

from test_oa import Offline, TITLE, DOI, metadata


def sample():
    rows = []
    for observed in (DOI, "10.9999/unrelated", ""):
        case = Offline("test_pdf_conflicts")
        case.setUp()
        try:
            case.http.return_value = metadata()
            case.front.return_value = (TITLE, "doi:" + observed) if observed else ("", "")
            result = case.fetch(expected_title=TITLE)
            rows.append(result.model_dump(include={"ok", "source", "version", "attempts", "evidence"}))
        finally:
            case.doCleanups()
    return {"task": "PAPER-OA-01", "mode": "synthetic-offline", "cases": rows}


if __name__ == "__main__":
    print(json.dumps(sample(), indent=2))
