"""Leaf Vein Order napari plugin."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("leaf-vein-order")
except PackageNotFoundError:  # running from a source tree that is not installed
    __version__ = "unknown"
