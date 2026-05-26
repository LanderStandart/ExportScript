# -*- coding: utf-8 -*-
import runpy
from pathlib import Path


if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parent / "service" / "windows_service.py"), run_name="__main__")
