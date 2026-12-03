# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the standalone Leaf Vein Order app.

Build from the repository root after ``pip install .`` and ``pip install pyinstaller``:

    pyinstaller build.spec --clean
"""

import os
import platform

from PyInstaller.utils.hooks import collect_all, collect_submodules, copy_metadata

is_windows = platform.system() == "Windows"

datas = []
binaries = []
hiddenimports = []

# Visual C++ runtime DLLs, so the app starts on Windows machines without them.
if is_windows:
    system32 = os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "System32")
    for dll in ("vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll", "msvcp140_1.dll"):
        src = os.path.join(system32, dll)
        if os.path.exists(src):
            binaries.append((src, "."))

# collect_all also copies each distribution's metadata, which npe2 needs to
# discover napari's built-in readers and this plugin's manifest.
for pkg in (
    "leaf_vein_order",
    "napari",
    "napari_builtins",
    "napari_svg",
    "npe2",
    "vispy",
    "magicgui",
    "app_model",
    "skan",
    "skimage",
    "imageio",
    "tifffile",
    "PIL",
):
    pkg_datas, pkg_binaries, pkg_hiddenimports = collect_all(pkg)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hiddenimports

datas += copy_metadata("leaf-vein-order")

hiddenimports += [
    "imageio.plugins.pillow",
    "imageio.plugins.tifffile",
    "PIL.JpegImagePlugin",
    "PIL.PngImagePlugin",
    "PIL.TiffImagePlugin",
    "PIL.BmpImagePlugin",
    # On macOS, collect_all("PyQt6") duplicates Qt frameworks that the Qt hooks
    # already collect and COLLECT fails; rely on PyInstaller's hooks instead.
    "PyQt6",
]
hiddenimports += collect_submodules("napari.plugins")
hiddenimports += collect_submodules("imageio.plugins")

a = Analysis(
    [os.path.join("src", "leaf_vein_order", "__main__.py")],
    pathex=["src"],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["torch", "tensorflow"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LeafVeinOrder",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    name="LeafVeinOrder",
)
