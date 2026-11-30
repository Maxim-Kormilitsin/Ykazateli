from __future__ import annotations

import multiprocessing

from main import run_app


if __name__ == "__main__":
    multiprocessing.freeze_support()
    run_app(lan_mode=True)
