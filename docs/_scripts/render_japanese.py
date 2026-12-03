"""Build the Japanese site (_site/ja/) after the English site.

Run by Quarto as the post-render script of the en profile (_quarto-en.yml). The
English and Japanese sites are built from the same qmd files with profiles
(_quarto.yml).

* The Japanese site is built only when the whole site was rendered, not when
  only some pages were (to rebuild only Japanese: ``quarto render docs --profile ja``).
* Building Japanese overwrites Quarto's page index in .quarto/idx with the
  Japanese content, so it is restored afterwards. Otherwise the navigation would
  turn Japanese the next time a single English page is rendered.

Uses only the standard library, so any Python 3.11 or later works.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parents[1]
INDEX_DIR = DOCS_DIR / ".quarto" / "idx"


def main() -> int:
    profiles = os.environ.get("QUARTO_PROFILE", "").split(",")
    if "ja" in profiles:
        return 0  # building Japanese already (the ja profile has no post-render)
    if os.environ.get("QUARTO_PROJECT_RENDER_ALL") != "1":
        print("Skipped the Japanese site (only some pages were rendered).")
        return 0
    quarto = shutil.which("quarto")
    if quarto is None:
        print("Could not find quarto to render the Japanese site.", file=sys.stderr)
        return 1

    saved = {
        path: path.read_bytes() for path in INDEX_DIR.rglob("*") if path.is_file()
    } if INDEX_DIR.is_dir() else {}
    try:
        result = subprocess.run([quarto, "render", "--profile", "ja"], cwd=DOCS_DIR)
    finally:
        for path, content in saved.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
    if result.returncode != 0:
        print("Rendering the Japanese site failed.", file=sys.stderr)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
