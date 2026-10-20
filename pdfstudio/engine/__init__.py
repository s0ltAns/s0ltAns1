"""PDF Studio processing engine. Importing this package registers every tool."""

try:  # iPhone HEIC photos, when pillow-heif is installed
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

from . import ai, convert, edit, images, organize, security  # noqa: F401
from .common import ToolError
from .registry import CATEGORIES, TOOLS, Result, public_tools

__all__ = ["CATEGORIES", "TOOLS", "Result", "ToolError", "public_tools"]
