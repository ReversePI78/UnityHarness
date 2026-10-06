"""Entry point for explicitly requested validation; never runs on file edits."""
import sys
from verification import run_check
if __name__ == '__main__':
    raise SystemExit(run_check(sys.argv[1:]))
