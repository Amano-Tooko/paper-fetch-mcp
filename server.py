# -*- coding: utf-8 -*-
"""Backward-compatible launcher: `python server.py` is the same as `paper-fetch-mcp`."""
from paper_fetch_mcp.server import *  # noqa: F401,F403
from paper_fetch_mcp.server import main, mcp  # noqa: F401

if __name__ == "__main__":
    main()
