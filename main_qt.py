from __future__ import annotations

import multiprocessing
import os
import sys

if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8", errors="replace")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8", errors="replace")

from app.qt_app import run_qt_app


def main() -> None:
    raise SystemExit(run_qt_app())


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
