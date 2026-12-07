import sys

from fantooth.cli import main as cli_main
from fantooth.gui import launch_gui

if __name__ == "__main__":
    if len(sys.argv) > 1:
        raise SystemExit(cli_main())
    raise SystemExit(launch_gui())
