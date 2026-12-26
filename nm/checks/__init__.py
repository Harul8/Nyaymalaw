"""Part 8, code's checks (docs/03_design/part-08-checks.md): what code can check of a reply before it is shown. It judges no law."""
from nm.checks.reply import Checks
from nm.checks.calculation import Calculations
from nm.checks.folder import FeedbackCheck, FolderCheck, H76_FOLDER
from nm.checks.rendition import RenditionCheck
from nm.checks.word_file import PAGE, PAGES

__all__ = ["Checks", "Calculations", "FeedbackCheck", "FolderCheck", "H76_FOLDER", "PAGE", "PAGES", "RenditionCheck"]
