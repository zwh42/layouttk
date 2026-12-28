"""Read-only MCPB entry point. The host supplies a single directory."""

import os
import sys
from pathlib import Path

from layouttk.mcp import main

if __name__ == "__main__":
    directory = os.environ.get("LAYOUTTK_REVIEW_ROOT", "")
    if not directory or not Path(directory).is_absolute():
        raise SystemExit("Choose an absolute review folder in the layouttk extension settings.")
    # This extension never forwards arbitrary arguments or an output directory.
    sys.argv = ["layouttk-mcp", "--root", directory]
    main()
