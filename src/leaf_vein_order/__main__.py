"""Open napari with the Leaf Vein Order widget docked.

Used by the ``leaf-vein-order`` command, ``python -m leaf_vein_order`` and the
standalone builds, so people without a napari setup can start the app directly.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_TITLE = "Leaf Vein Order"


def _is_writable(folder: Path) -> bool:
    return folder.is_dir() and os.access(folder, os.W_OK)


def standalone_working_dir(executable: str | Path, documents_dir: str | Path) -> Path:
    """Choose the folder whose ``output/`` receives exports in a standalone build.

    A double-clicked app may start in an unwritable folder (``/`` on macOS), so
    prefer the folder holding the executable and fall back to the user's
    documents folder.
    """
    beside_app = Path(executable).resolve().parent
    if _is_writable(beside_app):
        return beside_app
    return Path(documents_dir) / "LeafVeinOrder"


def main() -> None:
    if getattr(sys, "frozen", False):
        import platformdirs

        folder = standalone_working_dir(sys.executable, platformdirs.user_documents_dir())
        folder.mkdir(parents=True, exist_ok=True)
        os.chdir(folder)

    import napari

    # Absolute import: PyInstaller runs this file as a script, not as a package module.
    from leaf_vein_order._widget import CropWidget

    viewer = napari.Viewer(title=APP_TITLE)
    viewer.window.add_dock_widget(CropWidget(viewer), name=APP_TITLE, area="right")
    napari.run()


if __name__ == "__main__":
    main()
