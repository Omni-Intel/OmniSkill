"""Launch control projects only through the local application API."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))


def launch():
    from preview_host import run_project
    run_project(Path.cwd())


if __name__=='__main__':
    launch()
