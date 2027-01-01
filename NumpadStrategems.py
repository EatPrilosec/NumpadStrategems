#!/usr/bin/env python3
"""
NumpadStrategems - Cross-platform Helldivers 2 Strategem Numpad
Works on Windows and Linux (KDE Wayland compatible via XWayland)

Usage:
    pip install -r requirements.txt
    python NumpadStrategems.py

On Linux/Wayland: pynput uses XWayland for global hotkeys.
You may need to be in the 'input' group for key listening:
    sudo usermod -aG input $USER
"""

import sys
import os
os.environ["QT_LOGGING_RULES"] = "qt.gui.imageio=false"
import re
import time
import html as html_module
import gzip
import email.utils
import platform
import configparser
import shutil
import threading
import subprocess
import selectors
import hashlib
import json
import ssl
import urllib.request
import urllib.error
import tempfile
from pathlib import Path
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from typing import Optional, Dict, List, Tuple

# Version
VERSION = "0.2.3"
GITHUB_REPO = "EatPrilosec/NumpadStrategems"

# ─── Third-party imports ────────────────────────────────────────────────────

try:
    from PyQt6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QLabel, QPushButton, QCheckBox,
        QGridLayout, QVBoxLayout, QHBoxLayout, QFrame, QToolTip, QMessageBox,
        QDialog, QSizePolicy, QScrollArea, QSpacerItem, QComboBox
    )
    from PyQt6.QtCore import (
        Qt, QTimer, QThread, pyqtSignal, QPoint, QSize, QRect, QEvent
    )
    from PyQt6.QtGui import (
        QPixmap, QImage, QColor, QFont, QPainter, QIcon, QCursor,
        QPalette, QPolygon, QPen, QBrush
    )
except ImportError:
    print("PyQt6 is required. Install with: pip install PyQt6")
    sys.exit(1)

try:
    import requests
except ImportError:
    print("requests is required. Install with: pip install requests")
    sys.exit(1)

try:
    from PIL import Image as PILImage, ImageDraw
except ImportError:
    print("Pillow is required. Install with: pip install Pillow")
    sys.exit(1)

# pynput is optional – used for global hotkeys on Windows
try:
    from pynput import keyboard as pynput_keyboard
    from pynput.keyboard import Key as PynputKey, Controller as KeyboardController, KeyCode
    HAS_PYNPUT = True
except ImportError:
    HAS_PYNPUT = False

# evdev is used for global hotkeys on Linux (works on Wayland)
try:
    import evdev
    from evdev import ecodes as ec
    HAS_EVDEV = True
except ImportError:
    HAS_EVDEV = False

# ─── Constants ──────────────────────────────────────────────────────────────

SCRIPT_NAME = "NumpadStrategems"
STEAM_URL = "https://steamcommunity.com/sharedfiles/filedetails/?id=3161075951"
GITHUB_HTML_FALLBACK_URL = f"https://raw.githubusercontent.com/{GITHUB_REPO}/master/StrategmsRaw.html.gz"
BUNDLED_HTML_SNAPSHOT = "StrategmsRaw.html.gz"
STEAM_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Upgrade-Insecure-Requests": "1",
}
IMAGE_HEADERS = {
    "User-Agent": STEAM_HEADERS["User-Agent"],
    "Accept": "image/avif,image/webp,image/png,image/*,*/*;q=0.8",
    "Accept-Language": STEAM_HEADERS["Accept-Language"],
}
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}

# Direction code image URL → letter mapping
CODE_MAP = {
    "https://images.steamusercontent.com/ugc/2502382292978626563/2BC55527EC20C05D73CBEC9F3EA3659C099D4AB8/": "U",
    "https://images.steamusercontent.com/ugc/2502382292978627056/A30A455C1EF5BF8740045A7604D79FFD2AC4E32C/": "D",
    "https://images.steamusercontent.com/ugc/2502382292978625466/31B94090BCCDC70ADACDEBED9E684B25EA9DCD9E/": "L",
    "https://images.steamusercontent.com/ugc/2502382292978625471/9BB08C279B93D1ECD6E7387386FFFC22B90A8BFC/": "R",
}

# Reference colours for icon classification (name → RGB)
COLOR_REFS = {
    "Green": (102, 147, 81),   # #669351
    "Blue":  (72, 171, 199),   # #48ABC7
    "Red":   (220, 122, 107),  # #DC7A6B
}
COLOR_TOLERANCE = 60

DEFAULT_ITEMS_PER_ROW = 17
MIN_ITEMS_PER_ROW = 4
ITEMS_PER_ROW = 17
ICON_SIZE = 50
ICON_SPACING = 5
DARK_BG = "#1e1e1e"
DARK_BG_RGB = (30, 30, 30)

DEFAULT_WINDOW_WIDTH = 1170
DEFAULT_WINDOW_HEIGHT = 560
MIN_WINDOW_WIDTH = 455
MIN_WINDOW_HEIGHT = 530

# Razer Naga default mappings: buttons 1-9 -> numpad 1-9, 10 -> numpad 0, 11 -> numpad ., 12 -> numpad Enter
DEFAULT_NAGA_MAPPINGS = {
    1: "1", 2: "2", 3: "3",
    4: "4", 5: "5", 6: "6",
    7: "7", 8: "8", 9: "9",
    10: "0", 11: ".", 12: "Enter",
}

NAGA_KEY_CHOICES = [
    ("1", "Numpad 1"),
    ("2", "Numpad 2"),
    ("3", "Numpad 3"),
    ("4", "Numpad 4"),
    ("5", "Numpad 5"),
    ("6", "Numpad 6"),
    ("7", "Numpad 7"),
    ("8", "Numpad 8"),
    ("9", "Numpad 9"),
    ("0", "Numpad 0"),
    (".", "Numpad . (Period)"),
    ("Enter", "Numpad Enter"),
    ("+", "Numpad +"),
    ("-", "Numpad -"),
    ("*", "Numpad *"),
    ("/", "Numpad /"),
    ("NumLock", "Numpad NumLock"),
]

# Numpad virtual-key → button id maps  (pynput key.vk values)
if platform.system() == "Windows":
    _NUMPAD_VK_MAP = {
        96: "0", 97: "1", 98: "2", 99: "3", 100: "4",
        101: "5", 102: "6", 103: "7", 104: "8", 105: "9",
        106: "*", 107: "+", 109: "-", 110: ".", 111: "/",
        13: "Enter",
    }
else:
    _NUMPAD_VK_MAP = {
        # NumLock ON
        65456: "0", 65457: "1", 65458: "2", 65459: "3", 65460: "4",
        65461: "5", 65462: "6", 65463: "7", 65464: "8", 65465: "9",
        65450: "*", 65451: "+", 65453: "-", 65454: ".", 65455: "/",
        65421: "Enter",
        # NumLock OFF
        65438: "0", 65436: "1", 65433: "2", 65435: "3", 65430: "4",
        65437: "5", 65432: "6", 65429: "7", 65431: "8", 65434: "9",
    }

# Arrow key maps for code execution (pynput – Windows)
_ARROW_KEYS = {"U": PynputKey.up, "D": PynputKey.down, "L": PynputKey.left, "R": PynputKey.right} if HAS_PYNPUT else {}
_WASD_KEYS = {"U": "w", "D": "s", "L": "a", "R": "d"}

# evdev keycode maps (Linux)
_EV_NUMPAD_MAP = {
    82: "0", 79: "1", 80: "2", 81: "3", 75: "4",
    76: "5", 77: "6", 71: "7", 72: "8", 73: "9",
    83: ".", 98: "/", 55: "*", 74: "-", 78: "+", 96: "Enter",
}
_EV_CTRL_CODES = {29, 97}  # KEY_LEFTCTRL, KEY_RIGHTCTRL
_EV_ARROW_KEYS = {"U": 103, "D": 108, "L": 105, "R": 106}
_EV_WASD_KEYS = {"U": 17, "D": 31, "L": 30, "R": 32}  # W, S, A, D


# ─── Platform utilities ────────────────────────────────────────────────────

def get_data_dir() -> Path:
    """Return the platform-appropriate data directory."""
    if platform.system() == "Windows":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / SCRIPT_NAME


def get_icon_path() -> Optional[Path]:
    """Get path to application icon, checking both source and compiled binary locations.
    
    On Windows compiled binaries, the icon is embedded in the EXE and doesn't need
    to be loaded here. On Linux/source, we load it from the filesystem.
    """
    is_frozen = getattr(sys, 'frozen', False)
    is_windows = platform.system() == "Windows"
    
    # On Windows compiled binaries, skip icon loading – it's in the EXE
    if is_frozen and is_windows:
        return None
    
    # Check if running as PyInstaller bundle (Linux or other platforms)
    if is_frozen:
        bundle_dir = Path(sys._MEIPASS)
        icon_path = bundle_dir / 'Resupply.png'
        if icon_path.exists():
            return icon_path
    
    # Running from source – icon is in project directory
    source_icon = Path(__file__).parent / 'Resupply.png'
    if source_icon.exists():
        return source_icon
    
    return None


def get_bundled_resource_path(filename: str) -> Optional[Path]:
    """Return path to a bundled data file (PyInstaller _MEIPASS or source directory)."""
    if getattr(sys, 'frozen', False):
        bundle_path = Path(sys._MEIPASS) / filename
        if bundle_path.exists():
            return bundle_path
    source_path = Path(__file__).parent / filename
    if source_path.exists():
        return source_path
    return None


def _parse_retry_after(header_value: Optional[str], default_wait: float, max_wait: float = 15.0) -> float:
    """Parse an HTTP Retry-After header (seconds or HTTP-date), clamped to [1.0, max_wait]."""
    if not header_value:
        return min(default_wait, max_wait)
    raw = header_value.strip()
    try:
        secs = float(raw)
        return max(1.0, min(secs, max_wait))
    except ValueError:
        pass
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        if dt is not None:
            now = datetime.now(dt.tzinfo) if dt.tzinfo else datetime.now()
            secs = (dt - now).total_seconds()
            if secs > 0:
                return max(1.0, min(secs, max_wait))
    except Exception:
        pass
    return min(default_wait, max_wait)


def _format_request_error(exc: Exception) -> str:
    """Return a concise, human-readable summary of an HTTP/network error."""
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        code = exc.response.status_code
        reason = exc.response.reason or ""
        return f"HTTP {code} {reason}".strip()
    if isinstance(exc, requests.Timeout):
        return "Request timed out"
    if isinstance(exc, requests.ConnectionError):
        return "Connection error"
    return str(exc)


def safe_filename(name: str) -> str:
    """Sanitise a strategem name for use as a filename."""
    return re.sub(r'[<>:"/\\|?*]', '_', name)


def strip_html(text: str) -> str:
    """Strip HTML tags and decode entities."""
    text = re.sub(r'<[^>]+>', '', text)
    return html_module.unescape(text).strip()


# ─── Data model ─────────────────────────────────────────────────────────────

@dataclass
class Strategem:
    name: str
    code: str = ""
    warbond: str = "General"
    color: str = "Yellow"
    icon_url: str = ""


# ─── Settings ───────────────────────────────────────────────────────────────

class Settings:
    """Manages INI-based settings with case-sensitive keys."""

    def __init__(self, path: Path):
        self.path = path
        self.config = configparser.ConfigParser(interpolation=None)
        self.config.optionxform = str  # preserve case
        if self.path.exists():
            self.config.read(str(self.path))
        else:
            self._create_defaults()

    def _create_defaults(self):
        self.config["Settings"] = {
            "AutoClose": "1",
            "KeyDelayMS": "67",
            "TestMode": "0",
        }
        self.config["Numpad"] = {
            "AlwaysOnTop": "0",
            "ArrowKeys": "1",
            "NagaMode": "0",
        }
        self.config["Naga"] = {
            f"NagaMap_{k}": v for k, v in DEFAULT_NAGA_MAPPINGS.items()
        }
        self.config["GUI"] = {}
        self.config["Devices"] = {}
        self.save()

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "w") as f:
            self.config.write(f)

    def get(self, section: str, key: str, default: str = "") -> str:
        return self.config.get(section, key, fallback=default)

    def getint(self, section: str, key: str, default: int = 0) -> int:
        try:
            return int(self.get(section, key, str(default)))
        except ValueError:
            return default

    def getbool(self, section: str, key: str, default: bool = False) -> bool:
        return self.getint(section, key, int(default)) != 0

    def set(self, section: str, key: str, value):
        if not self.config.has_section(section):
            self.config.add_section(section)
        self.config.set(section, key, str(value))
        self.save()

    def remove_option(self, section: str, key: str):
        if self.config.has_section(section) and self.config.has_option(section, key):
            self.config.remove_option(section, key)
            self.save()


class StrategemDB:
    """Manages Strategems.ini and assignments.ini."""

    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.ini_path = data_dir / "Strategems.ini"
        self.assignments_path = data_dir / "assignments.ini"
        self._cfg = configparser.ConfigParser(interpolation=None)
        self._cfg.optionxform = str
        self._assign_cfg = configparser.ConfigParser(interpolation=None)
        self._assign_cfg.optionxform = str
        self.reload()

    def reload(self):
        self._cfg = configparser.ConfigParser(interpolation=None)
        self._cfg.optionxform = str
        if self.ini_path.exists():
            self._cfg.read(str(self.ini_path))
        self._assign_cfg = configparser.ConfigParser(interpolation=None)
        self._assign_cfg.optionxform = str
        if self.assignments_path.exists():
            self._assign_cfg.read(str(self.assignments_path))

    # Strategem data
    def sections(self) -> List[str]:
        """Return list of strategem sections (excluding metadata sections like [Devices])."""
        return [s for s in self._cfg.sections() if s not in ("__None__", "Devices", "Settings", "Assignments")]

    def get(self, name: str, key: str, default: str = "") -> str:
        return self._cfg.get(name, key, fallback=default)

    def set_strat(self, name: str, key: str, value: str):
        if not self._cfg.has_section(name):
            self._cfg.add_section(name)
        self._cfg.set(name, key, value)
        with open(self.ini_path, "w") as f:
            self._cfg.write(f)

    def backup_device_section(self):
        """Backup device preferences to backup file."""
        backup_path = self.data_dir / ".device_backup.ini"
        if self._cfg.has_section("Devices"):
            backup_cfg = configparser.ConfigParser()
            backup_cfg.add_section("Devices")
            for k, v in self._cfg.items("Devices"):
                backup_cfg.set("Devices", k, v)
            with open(backup_path, "w") as f:
                backup_cfg.write(f)

    def restore_device_section_from_backup(self):
        """Restore device preferences from backup file after reset."""
        backup_path = self.data_dir / ".device_backup.ini"
        if not backup_path.exists():
            return
        try:
            backup_cfg = configparser.ConfigParser()
            backup_cfg.read(str(backup_path))
            if backup_cfg.has_section("Devices"):
                if not self._cfg.has_section("Devices"):
                    self._cfg.add_section("Devices")
                for k, v in backup_cfg.items("Devices"):
                    self._cfg.set("Devices", k, v)
                with open(self.ini_path, "w") as f:
                    self._cfg.write(f)
            backup_path.unlink()  # Remove backup after restore
        except Exception as e:
            print(f"Failed to restore device preferences: {e}")

    def save_strategems(self, strategems: List[Strategem]):
        """Write full strategem list to INI."""
        # Preserve Devices section
        devices = {}
        if self._cfg.has_section("Devices"):
            devices = dict(self._cfg.items("Devices"))
        
        self._cfg = configparser.ConfigParser(interpolation=None)
        self._cfg.optionxform = str
        for s in strategems:
            self._cfg.add_section(s.name)
            self._cfg.set(s.name, "Code", s.code)
            self._cfg.set(s.name, "Warbond", s.warbond)
            if s.color:
                self._cfg.set(s.name, "Color", s.color)
        
        # Restore Devices section
        if devices:
            self._cfg.add_section("Devices")
            for k, v in devices.items():
                self._cfg.set("Devices", k, v)
        
        with open(self.ini_path, "w") as f:
            self._cfg.write(f)

    def load_strategems(self) -> List[Strategem]:
        result = []
        for name in self.sections():
            result.append(Strategem(
                name=name,
                code=self.get(name, "Code"),
                warbond=self.get(name, "Warbond", "General"),
                color=self.get(name, "Color", "Yellow"),
            ))
        return result

    # Assignments
    def get_assignment(self, button_key: str) -> str:
        return self._assign_cfg.get("Assignments", button_key, fallback="")

    def set_assignment(self, button_key: str, strategem_name: str):
        if not self._assign_cfg.has_section("Assignments"):
            self._assign_cfg.add_section("Assignments")
        self._assign_cfg.set("Assignments", button_key, strategem_name)
        with open(self.assignments_path, "w") as f:
            self._assign_cfg.write(f)

    def all_assignments(self) -> Dict[str, str]:
        if not self._assign_cfg.has_section("Assignments"):
            return {}
        return dict(self._assign_cfg.items("Assignments"))

    def find_assignment_for(self, strategem_name: str) -> str:
        """Return button key assigned to this strategem, or ''."""
        for k, v in self.all_assignments().items():
            if v == strategem_name:
                return k
        return ""


# ─── Image utilities ────────────────────────────────────────────────────────

def create_placeholder(width: int, height: int, path: Path):
    """Create a dark placeholder PNG."""
    img = PILImage.new("RGB", (width, height), DARK_BG_RGB)
    img.save(str(path))


def create_arrow_images(arrow_dir: Path):
    """Generate simple white triangle arrow PNGs."""
    arrow_dir.mkdir(parents=True, exist_ok=True)
    size = 20
    arrows = {
        "up":    [(size // 2, 2), (2, size - 2), (size - 2, size - 2)],
        "down":  [(size // 2, size - 2), (2, 2), (size - 2, 2)],
        "left":  [(2, size // 2), (size - 2, 2), (size - 2, size - 2)],
        "right": [(size - 2, size // 2), (2, 2), (2, size - 2)],
    }
    for name, pts in arrows.items():
        p = arrow_dir / f"{name}.png"
        if p.exists():
            continue
        img = PILImage.new("RGBA", (size, size), (0, 0, 0, 0))
        ImageDraw.Draw(img).polygon(pts, fill=(255, 255, 255, 255))
        img.save(str(p))


def detect_icon_color(icon_path: str) -> str:
    """Sample pixels to classify an icon as Yellow/Red/Green/Blue."""
    try:
        img = PILImage.open(icon_path).convert("RGBA")
        w, h = img.size
        step_x = max(1, w // 10)
        step_y = max(1, h // 10)
        counts = {"Green": 0, "Blue": 0, "Red": 0, "Yellow": 0}

        for y in range(0, h, step_y):
            for x in range(0, w, step_x):
                r, g, b, a = img.getpixel((x, y))
                if a < 128:
                    continue
                if max(r, g, b) < 50:
                    continue
                if r > 200 and g > 200 and b > 200:
                    continue
                diffs = {
                    cn: abs(r - cr) + abs(g - cg) + abs(b - cb)
                    for cn, (cr, cg, cb) in COLOR_REFS.items()
                }
                best = min(diffs, key=diffs.get)
                if diffs[best] < COLOR_TOLERANCE:
                    counts[best] += 1
                else:
                    counts["Yellow"] += 1

        total = sum(counts.values())
        if total == 0:
            return "Yellow"
        return max(counts, key=counts.get)
    except Exception:
        return "Yellow"


def scale_icon_to_button(source: str, width: int, height: int, dest: str):
    """Create a scaled+letterboxed version of an icon for non-square buttons."""
    try:
        src = PILImage.open(source).convert("RGBA")
        bg = PILImage.new("RGBA", (width, height), (*DARK_BG_RGB, 255))
        # Calculate fit with 2px margin
        sw, sh = src.size
        scale = min((width - 4) / sw, (height - 4) / sh)
        nw, nh = int(sw * scale), int(sh * scale)
        resized = src.resize((nw, nh), PILImage.LANCZOS)
        ox, oy = (width - nw) // 2, (height - nh) // 2
        bg.paste(resized, (ox, oy), resized)
        bg.save(dest)
    except Exception:
        pass


# ─── Init worker (background thread) ───────────────────────────────────────

class InitWorker(QThread):
    html_progress = pyqtSignal(str)
    ini_progress = pyqtSignal(str)
    icon_progress = pyqtSignal(str)
    download_progress = pyqtSignal(str)
    finished = pyqtSignal(bool)  # success

    def __init__(self, data_dir: Path, db: StrategemDB, parent=None):
        super().__init__(parent)
        self.data_dir = data_dir
        self.db = db
        self.icon_dir = data_dir / "icons"
        self.strategems: List[Strategem] = []

    def run(self):
        try:
            # 1. HTML download
            was_downloaded = self._grab_html()

            # 2. Placeholders
            self.icon_progress.emit("Placeholder Generation: Creating...")
            self._ensure_placeholders()
            create_arrow_images(self.icon_dir / "arrows")
            self.icon_progress.emit("Placeholder Generation: Complete")

            # 3. Parse if needed
            existing_strats = self.db.load_strategems()
            need_parse = was_downloaded or not self.db.ini_path.exists() or len(existing_strats) == 0

            if need_parse:
                self._parse_html()
                if not self._all_icons_organized():
                    self._download_icons()
                    self._detect_colors()
                    self._organize_icons()
                else:
                    self.download_progress.emit("Icon Download: Complete (cached)")
            else:
                self.ini_progress.emit("DB Generation: Skipped (cached)")
                self.strategems = existing_strats
                if not self._all_icons_organized():
                    self._download_icons()
                    self._detect_colors()
                    self._organize_icons()
                else:
                    self.download_progress.emit("Icon Download: Complete (cached)")

            # 4. Check missing icons
            self._check_missing_icons()

            self.finished.emit(True)
        except Exception as exc:
            self.ini_progress.emit(f"ERROR: {exc}")
            self.finished.emit(False)

    # ── helpers ──

    def _sleep_interruptible(self, seconds: float) -> bool:
        """Sleep up to `seconds`, waking promptly if interruption is requested."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.isInterruptionRequested():
                return False
            time.sleep(min(0.2, max(0.0, end - time.monotonic())))
        return not self.isInterruptionRequested()

    def _request_with_retry(
        self,
        session: requests.Session,
        url: str,
        headers: Dict[str, str],
        timeout: int,
        max_attempts: int = 3,
        base_delay: float = 2.0,
        max_delay: float = 10.0,
        skip_long_retry_after: bool = False,
        on_retry=None,
    ) -> requests.Response:
        """GET a URL with retry/backoff for HTTP 429, 5xx, and transient network errors."""
        last_exc: Optional[Exception] = None
        for attempt in range(1, max_attempts + 1):
            if self.isInterruptionRequested():
                raise InterruptedError("Download cancelled")
            try:
                resp = session.get(url, headers=headers, timeout=timeout)
                if resp.status_code in RETRYABLE_STATUS_CODES:
                    retry_after_hdr = resp.headers.get("Retry-After")
                    if attempt >= max_attempts:
                        resp.raise_for_status()
                    # If server explicitly asks to wait longer than max_delay and a fallback exists, fail fast
                    if skip_long_retry_after and retry_after_hdr:
                        try:
                            if float(retry_after_hdr.strip()) > max_delay:
                                resp.raise_for_status()
                        except ValueError:
                            pass
                    delay = _parse_retry_after(
                        retry_after_hdr,
                        base_delay * (2 ** (attempt - 1)),
                        max_wait=max_delay,
                    )
                    if on_retry:
                        on_retry(resp.status_code, attempt + 1, max_attempts, delay)
                    if not self._sleep_interruptible(delay):
                        raise InterruptedError("Download cancelled")
                    continue

                resp.raise_for_status()
                return resp
            except requests.HTTPError as exc:
                last_exc = exc
                status = exc.response.status_code if exc.response is not None else None
                if status not in RETRYABLE_STATUS_CODES or attempt >= max_attempts:
                    raise
            except (requests.ConnectionError, requests.Timeout) as exc:
                last_exc = exc
                if attempt >= max_attempts:
                    raise
                delay = min(base_delay * (2 ** (attempt - 1)), max_delay)
                if on_retry:
                    on_retry(None, attempt + 1, max_attempts, delay)
                if not self._sleep_interruptible(delay):
                    raise InterruptedError("Download cancelled")
        assert last_exc is not None
        raise last_exc

    @staticmethod
    def _decode_snapshot_bytes(raw: bytes) -> Optional[bytes]:
        """Decompress (if gzipped) and validate a StrategmsRaw.html payload."""
        try:
            data = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
            text = data.decode("utf-8", errors="replace")
            if len(text) >= 1000 and "bb_table_tr" in text:
                return data
        except Exception:
            pass
        return None

    def _try_github_fallback(self, session: requests.Session, html_path: Path) -> bool:
        """Try fetching the gzipped fallback HTML snapshot from GitHub."""
        self.html_progress.emit("HTML Download: Trying GitHub mirror...")
        try:
            resp = session.get(
                GITHUB_HTML_FALLBACK_URL,
                headers={"User-Agent": f"{SCRIPT_NAME}/{VERSION}"},
                timeout=15,
            )
            resp.raise_for_status()
            data = self._decode_snapshot_bytes(resp.content)
            if data is None:
                return False
            html_path.write_bytes(data)
            self.html_progress.emit("HTML Download: Loaded from GitHub mirror")
            return True
        except Exception:
            return False

    def _try_bundled_fallback(self, html_path: Path) -> bool:
        """Try extracting the bundled offline HTML snapshot."""
        bundled = get_bundled_resource_path(BUNDLED_HTML_SNAPSHOT)
        if not bundled:
            return False
        try:
            data = self._decode_snapshot_bytes(bundled.read_bytes())
            if data is None:
                return False
            html_path.write_bytes(data)
            self.html_progress.emit("HTML Download: Loaded from bundled snapshot")
            return True
        except Exception:
            return False

    def _grab_html(self) -> bool:
        html_path = self.data_dir / "StrategmsRaw.html"
        has_valid_cache = False
        need_download = True

        if html_path.exists():
            try:
                content = html_path.read_text(encoding="utf-8", errors="replace")
                if len(content) >= 1000 and "bb_table_tr" in content:
                    has_valid_cache = True
                    mtime = datetime.fromtimestamp(html_path.stat().st_mtime)
                    need_download = (datetime.now() - mtime) > timedelta(days=7)
            except Exception:
                has_valid_cache = False
                need_download = True

        if not need_download:
            self.html_progress.emit("HTML Download: Using cached version")
            return False

        self.html_progress.emit("HTML Download: Downloading from Steam...")
        has_bundled = get_bundled_resource_path(BUNDLED_HTML_SNAPSHOT) is not None
        # Keep retries brief when we have a cache or bundled snapshot to fall back to
        max_attempts = 2 if (has_valid_cache or has_bundled) else 3

        def _on_retry(status, next_attempt, total_attempts, delay):
            if status == 429:
                self.html_progress.emit(
                    f"HTML Download: Steam rate-limited (429), retrying in {delay:.0f}s ({next_attempt}/{total_attempts})..."
                )
            elif status:
                self.html_progress.emit(
                    f"HTML Download: Steam HTTP {status}, retrying in {delay:.0f}s ({next_attempt}/{total_attempts})..."
                )
            else:
                self.html_progress.emit(
                    f"HTML Download: Connection issue, retrying in {delay:.0f}s ({next_attempt}/{total_attempts})..."
                )

        with requests.Session() as session:
            try:
                resp = self._request_with_retry(
                    session,
                    STEAM_URL,
                    headers=STEAM_HEADERS,
                    timeout=30,
                    max_attempts=max_attempts,
                    base_delay=2.0,
                    max_delay=10.0,
                    skip_long_retry_after=(has_valid_cache or has_bundled),
                    on_retry=_on_retry,
                )
                text = resp.text
                if "bb_table_tr" not in text:
                    raise ValueError("Steam response missing expected guide content")
                html_path.write_bytes(resp.content)
                self.html_progress.emit("HTML Download: Complete")
                return True
            except InterruptedError:
                self.html_progress.emit("HTML Download: Cancelled")
                return False
            except Exception as e:
                short_err = _format_request_error(e)
                if has_valid_cache:
                    self.html_progress.emit(
                        f"HTML Download: Steam unavailable ({short_err}), using cached version"
                    )
                    return False

                # No local cache — try GitHub mirror, then bundled offline snapshot
                if self._try_github_fallback(session, html_path):
                    return True
                if self._try_bundled_fallback(html_path):
                    return True

                self.html_progress.emit(f"HTML Download: Failed ({short_err})")
                return False

    def _ensure_placeholders(self):
        self.icon_dir.mkdir(parents=True, exist_ok=True)
        for name, w, h in [("placeholder.png", 50, 50),
                           ("placeholder_wide.png", 105, 50),
                           ("placeholder_tall.png", 50, 105)]:
            p = self.icon_dir / name
            if not p.exists():
                create_placeholder(w, h, p)

    def _parse_html(self):
        self.ini_progress.emit("DB Generation: Reading HTML...")
        html_path = self.data_dir / "StrategmsRaw.html"
        if not html_path.exists():
            self.ini_progress.emit("DB Generation: No HTML file")
            raise FileNotFoundError("StrategmsRaw.html does not exist")
        html = html_path.read_text(encoding="utf-8", errors="replace")
        if not html:
            self.ini_progress.emit("DB Generation: Empty HTML")
            raise ValueError("StrategmsRaw.html is empty")

        # Collect section positions
        section_regex = re.compile(r'<div class="subSectionTitle">\s*(.*?)\s*</div>', re.DOTALL)
        section_map: List[Tuple[int, str]] = []
        for m in section_regex.finditer(html):
            title = strip_html(m.group(1))
            if title and title not in ("Intro", "Overview", "Credits", "Log"):
                section_map.append((m.start(), title))

        row_regex = re.compile(
            r'<div class="bb_table_tr">((?:<div class="bb_table_td">.*?</div>)*)</div>',
            re.DOTALL,
        )
        td_regex = re.compile(r'<div class="bb_table_td">(.*?)</div>', re.DOTALL)
        img_regex = re.compile(r'<img[^>]+src="([^"]+)"')
        href_regex = re.compile(r'<a[^>]+href="([^"]+)"')

        strategems: List[Strategem] = []
        current_category = "General"
        count = 0

        self.ini_progress.emit("DB Generation: Parsing...")
        for row_match in row_regex.finditer(html):
            pos = row_match.start()
            # Update category
            for sp, st in section_map:
                if sp < pos:
                    current_category = st
                else:
                    break

            row_html = row_match.group(1)
            if '<div class="bb_table_th">' in row_html:
                continue

            cells = [m.group(1) for m in td_regex.finditer(row_html)]
            if len(cells) < 3:
                continue

            name = strip_html(cells[1])
            if not name:
                continue

            icon_url = ""
            href_m = href_regex.search(cells[0])
            if href_m:
                icon_url = href_m.group(1)
            else:
                img_m = img_regex.search(cells[0])
                if img_m:
                    icon_url = img_m.group(1)

            code = ""
            for img_m in img_regex.finditer(cells[2]):
                src = img_m.group(1).split("?")[0]
                d = CODE_MAP.get(src, "") or CODE_MAP.get(img_m.group(1), "")
                code += d

            strategems.append(Strategem(
                name=name, code=code, warbond=current_category,
                color="Yellow", icon_url=icon_url,
            ))
            count += 1
            if count % 10 == 0:
                self.ini_progress.emit(f"DB Generation: {count} strategems...")

        if not strategems:
            self.ini_progress.emit("DB Generation: Failed (0 strategems found)")
            raise RuntimeError("No strategems parsed from HTML")

        self.strategems = strategems
        self.db.save_strategems(strategems)
        self.ini_progress.emit(f"DB Generation: Complete ({count} strategems)")

    def _download_icons(self):
        self.download_progress.emit("Icon Download: Starting...")
        self.icon_dir.mkdir(parents=True, exist_ok=True)
        total = len(self.strategems)
        downloaded = skipped = 0

        with requests.Session() as session:
            for i, s in enumerate(self.strategems):
                if self.isInterruptionRequested():
                    break
                if not s.icon_url:
                    skipped += 1
                    continue

                fname = safe_filename(s.name) + ".png"
                dest = self.icon_dir / fname
                color = self.db.get(s.name, "Color", "Yellow")
                color_dest = self.icon_dir / color / fname

                if dest.exists() or color_dest.exists():
                    skipped += 1
                    continue

                try:
                    resp = self._request_with_retry(
                        session,
                        s.icon_url,
                        headers=IMAGE_HEADERS,
                        timeout=15,
                        max_attempts=3,
                        base_delay=1.0,
                        max_delay=8.0,
                    )
                    head = resp.content[:32].lstrip().lower()
                    if not resp.content or head.startswith((b"<html", b"<!doctype")):
                        raise ValueError("Icon response was not image data")
                    dest.write_bytes(resp.content)
                    downloaded += 1
                except Exception:
                    skipped += 1

                if (i + 1) % 5 == 0:
                    self.download_progress.emit(
                        f"Icon Download: {downloaded}/{total} ({skipped} skipped)"
                    )

        self.download_progress.emit(
            f"Icon Download: Complete ({downloaded} downloaded, {skipped} skipped)"
        )

    def _detect_colors(self):
        self.download_progress.emit("Color Detection: Starting...")
        total = len(self.strategems)
        for i, s in enumerate(self.strategems):
            fname = safe_filename(s.name) + ".png"
            fpath = self.icon_dir / fname
            if not fpath.exists():
                continue
            color = detect_icon_color(str(fpath))
            s.color = color
            self.db.set_strat(s.name, "Color", color)
            if (i + 1) % 10 == 0:
                self.download_progress.emit(f"Color Detection: {i + 1}/{total}")
        self.download_progress.emit(f"Color Detection: Complete ({total} icons)")

    def _organize_icons(self):
        self.download_progress.emit("Organizing icons by color...")
        for color in ("Yellow", "Red", "Green", "Blue"):
            (self.icon_dir / color).mkdir(exist_ok=True)

        organized = 0
        for s in self.strategems:
            fname = safe_filename(s.name) + ".png"
            src = self.icon_dir / fname
            if not src.exists():
                continue
            color = self.db.get(s.name, "Color", "Yellow")
            dst = self.icon_dir / color / fname
            if not dst.exists():
                shutil.copy2(str(src), str(dst))
            src.unlink(missing_ok=True)
            organized += 1
        self.download_progress.emit(f"Organizing: Complete ({organized})")

    def _all_icons_organized(self) -> bool:
        if not self.strategems:
            return False
        for color in ("Yellow", "Red", "Green", "Blue"):
            if not (self.icon_dir / color).is_dir():
                return False
        for s in self.strategems:
            if not s.icon_url:
                continue
            fname = safe_filename(s.name) + ".png"
            color = self.db.get(s.name, "Color", "Yellow")
            if not (self.icon_dir / color / fname).exists():
                return False
        return True

    def _check_missing_icons(self):
        self.download_progress.emit("Icon Check: Verifying...")
        if not self.strategems:
            self.strategems = self.db.load_strategems()

        for color in ("Yellow", "Red", "Green", "Blue"):
            (self.icon_dir / color).mkdir(parents=True, exist_ok=True)

        missing = 0
        for s in self.strategems:
            fname = safe_filename(s.name) + ".png"
            color = self.db.get(s.name, "Color", "Yellow")
            if not (self.icon_dir / color / fname).exists():
                missing += 1

        if missing == 0:
            self.download_progress.emit("Icon Check: Complete (all present)")
        else:
            self.download_progress.emit(f"Icon Check: {missing} icons missing")


# ─── Device helper functions (Linux) ────────────────────────────────────────

def _is_virtual_device(name: str) -> bool:
    """Check if device is a virtual or remapped device."""
    n = name.lower()
    return any(v in n for v in ("input-remapper", "inputmapper", "piper", "kmonad", "keyd", "virtual", "uinput"))

def _is_our_virtual_device(name: str) -> bool:
    """Check if device is our own uinput virtual keyboard."""
    return name == HotkeyManager.UINPUT_NAME


# ─── Hotkey manager ─────────────────────────────────────────────────────────

class HotkeyManager:
    """Listens for Ctrl+Numpad keys and executes strategem codes.

    On Linux/Wayland: uses evdev to grab keyboard/remapper devices exclusively,
    intercepts Ctrl+Numpad combos, and re-emits everything else via uinput.
    Features dynamic hotplugging, per-device error isolation, and crash-proof fail-safe ungrab.
    On Windows: uses pynput.
    """

    UINPUT_NAME = "NumpadStrategems-vkbd"

    def __init__(self, db: StrategemDB, get_settings_fn, settings: Settings = None):
        self.db = db
        self.settings = settings
        self.get_settings = get_settings_fn  # returns (arrow_keys: bool, delay_ms: int, release_ctrl: bool)
        self.ctrl_pressed = False
        self._executing = False
        self._running = False

        # evdev state (Linux) – supports dynamic multi-device grab and hotplug
        self._ev_devices: list = []   # list of grabbed InputDevice
        self._ev_uinput = None
        self._ev_lock = threading.Lock()     # lock for uinput writes
        self._dev_lock = threading.Lock()    # lock for device list / selector operations
        self._ev_thread = None
        self._hotplug_thread = None
        self._ev_selector = None
        self._ev_ctrl_down = set()
        self._last_heartbeat = time.time()

        # pynput state (Windows)
        self._pynput_listener = None
        self._pynput_controller = None
        self._pynput_ctrl_down = set()

    def get_selected_device_paths(self) -> Optional[set]:
        """Get set of device paths to grab. None means grab all available."""
        if not self.settings:
            return None
        paths = set()
        if self.settings.config.has_section("Devices"):
            for key, val in self.settings.config.items("Devices"):
                if key.startswith("path_") and val == "1":
                    paths.add(key[5:])
        return paths if paths else None

    def set_selected_device_paths(self, paths: Optional[set]):
        """Store device paths to grab. None means grab all."""
        if not self.settings:
            return
        # Clear existing device paths
        if self.settings.config.has_section("Devices"):
            for key in list(self.settings.config["Devices"].keys()):
                if key.startswith("path_"):
                    self.settings.config.remove_option("Devices", key)
        # Set new device paths
        if paths:
            for path in paths:
                self.settings.set("Devices", f"path_{path}", "1")

    def backup_device_prefs(self):
        """Backup device preferences before reset."""
        if self.settings:
            # Device preferences are saved in Settings, which is separate from app data
            # They will be preserved across resets automatically
            pass

    def is_healthy(self) -> bool:
        """Check if the hotkey worker is alive and responsive."""
        if not self._running:
            return True
        if platform.system() == "Linux" and HAS_EVDEV:
            if self._ev_thread and self._ev_thread.is_alive():
                return (time.time() - self._last_heartbeat) < 5.0
            return False
        return True

    def restart_evdev(self):
        """Safely restart the evdev listener backend."""
        self.stop()
        time.sleep(0.2)
        self.start()

    def start(self):
        self._running = True
        self._last_heartbeat = time.time()
        import atexit
        atexit.register(self.stop)

        if platform.system() == "Linux" and HAS_EVDEV:
            if self._start_evdev():
                return
            print("evdev backend failed, falling back to pynput...")

        if HAS_PYNPUT:
            self._start_pynput()
        else:
            print("WARNING: No hotkey backend available – global hotkeys disabled")

    def stop(self):
        self._running = False
        self._stop_evdev()
        self._stop_pynput()

    # ─── evdev backend (Linux / Wayland) ────────────────────────────────

    def _create_uinput(self, devices: list) -> bool:
        """Safely create a virtual uinput device merging capabilities of grabbed devices."""
        if not devices:
            return False
        try:
            with self._ev_lock:
                if self._ev_uinput:
                    try:
                        self._ev_uinput.close()
                    except Exception:
                        pass
                    self._ev_uinput = None

                self._ev_uinput = evdev.UInput.from_device(
                    *devices, name=self.UINPUT_NAME
                )
            return True
        except Exception as e:
            print(f"evdev: failed to create uinput device: {e}")
            return False

    def _start_evdev(self) -> bool:
        try:
            # Collect candidate devices (skip our own virtual keyboard)
            candidates = []
            for path in evdev.list_devices():
                try:
                    dev = evdev.InputDevice(path)
                    if _is_our_virtual_device(dev.name):
                        dev.close()
                        continue
                    caps = dev.capabilities(verbose=False)
                    key_caps = set(caps.get(ec.EV_KEY, []))
                    has_numpad = bool(key_caps & set(_EV_NUMPAD_MAP.keys()))
                    has_ctrl = bool(key_caps & _EV_CTRL_CODES)
                    has_wasd = bool(key_caps & set(_EV_WASD_KEYS.values()))
                    if has_numpad or has_ctrl or has_wasd:
                        candidates.append(dev)
                    else:
                        dev.close()
                except Exception:
                    pass

            if not candidates:
                print("No keyboard/input devices found")
                return False

            # Filter devices based on user selection
            selected_paths = self.get_selected_device_paths()
            if selected_paths is None:
                # "Grab all" mode
                devices_to_grab = candidates
            else:
                devices_to_grab = [dev for dev in candidates if dev.path in selected_paths]
                for dev in candidates:
                    if dev not in devices_to_grab:
                        try:
                            dev.close()
                        except Exception:
                            pass

            if not devices_to_grab:
                print("No selected devices to grab")
                return False

            # Initialize selector and device list
            with self._dev_lock:
                self._ev_selector = selectors.DefaultSelector()
                self._ev_devices.clear()

                # Grab selected devices exclusively with per-device error protection
                for dev in devices_to_grab:
                    try:
                        dev.grab()
                        self._ev_devices.append(dev)
                        self._ev_selector.register(dev, selectors.EVENT_READ)
                        print(f"evdev: grabbed '{dev.name}' ({dev.path})")
                    except Exception as e:
                        print(f"evdev: skipped/failed to grab '{dev.name}': {e}")
                        try:
                            dev.close()
                        except Exception:
                            pass

            if not self._ev_devices:
                print("Failed to grab any devices")
                self._emergency_ungrab_all()
                return False

            # Create virtual keyboard that merges capabilities of grabbed devices
            if not self._create_uinput(self._ev_devices):
                print("Failed to initialize uinput device")
                self._emergency_ungrab_all()
                return False

            self._last_heartbeat = time.time()
            self._ev_thread = threading.Thread(target=self._evdev_loop, daemon=True)
            self._ev_thread.start()

            # Dedicated background hotplug scanner (never blocks real-time reading)
            self._hotplug_thread = threading.Thread(target=self._hotplug_loop, daemon=True)
            self._hotplug_thread.start()
            return True

        except PermissionError:
            print("Permission denied accessing input devices.")
            print("The application needs elevated privileges to capture global hotkeys on Linux.")
            print("\nRestart the application and grant permission when prompted,")
            print("OR run with: pkexec python NumpadStrategems.py")
            return False
        except Exception as e:
            print(f"evdev init error: {e}")
            return False

    def _remove_device(self, device):
        """Safely remove a disconnected device without disrupting other devices."""
        with self._dev_lock:
            if self._ev_selector:
                try:
                    self._ev_selector.unregister(device)
                except Exception:
                    pass
            try:
                device.ungrab()
            except Exception:
                pass
            try:
                device.close()
            except Exception:
                pass
            if device in self._ev_devices:
                self._ev_devices.remove(device)

    def _add_device(self, dev, verbose: bool = False) -> bool:
        """Safely grab and register a newly connected device."""
        with self._dev_lock:
            try:
                dev.grab()
                self._ev_devices.append(dev)
                if self._ev_selector:
                    self._ev_selector.register(dev, selectors.EVENT_READ)
                print(f"evdev: dynamically grabbed '{dev.name}' ({dev.path})")
                if not self._ev_uinput:
                    self._create_uinput(self._ev_devices)
                return True
            except Exception as e:
                # Suppress repeated EBUSY spam when background hotplug checks devices held by other daemons
                if verbose or not (isinstance(e, OSError) and getattr(e, "errno", None) == 16):
                    print(f"evdev: skipped dynamic device '{dev.name}': {e}")
                try:
                    dev.close()
                except Exception:
                    pass
                return False

    def _hotplug_loop(self):
        """Dedicated background thread for device discovery without interrupting event reading."""
        while self._running:
            # Sleep in short intervals (2.0s total) for responsive exit
            for _ in range(20):
                if not self._running:
                    return
                time.sleep(0.1)

            if not self._running or platform.system() != "Linux" or not HAS_EVDEV:
                return

            try:
                self._check_for_new_devices()
            except Exception:
                pass

    def _check_for_new_devices(self):
        """Scans for newly added or reconnected devices (runs exclusively on background hotplug thread)."""
        if not self._running or platform.system() != "Linux" or not HAS_EVDEV:
            return
        try:
            with self._dev_lock:
                current_paths = {d.path for d in self._ev_devices}
            available_paths = set(evdev.list_devices())
            new_paths = available_paths - current_paths
            if not new_paths:
                return

            selected_paths = self.get_selected_device_paths()

            for path in new_paths:
                try:
                    dev = evdev.InputDevice(path)
                    if _is_our_virtual_device(dev.name):
                        dev.close()
                        continue

                    # If user selected specific paths, check if path matches or if it's a remapper virtual device
                    if selected_paths is not None and path not in selected_paths:
                        if not _is_virtual_device(dev.name):
                            dev.close()
                            continue

                    caps = dev.capabilities(verbose=False)
                    key_caps = set(caps.get(ec.EV_KEY, []))
                    has_numpad = bool(key_caps & set(_EV_NUMPAD_MAP.keys()))
                    has_ctrl = bool(key_caps & _EV_CTRL_CODES)
                    has_wasd = bool(key_caps & set(_EV_WASD_KEYS.values()))
                    if has_numpad or has_ctrl or has_wasd:
                        self._add_device(dev)
                    else:
                        dev.close()
                except Exception:
                    pass
        except Exception:
            pass

    def _evdev_loop(self):
        """Dedicated tight event loop: reads events with zero blocking and forwards them."""
        try:
            while self._running:
                self._last_heartbeat = time.time()

                with self._dev_lock:
                    selector = self._ev_selector
                    has_devices = bool(self._ev_devices)

                if not selector or not has_devices:
                    time.sleep(0.1)
                    continue

                try:
                    events = selector.select(timeout=0.5)
                except (OSError, ValueError):
                    continue

                for key, _mask in events:
                    device = key.fileobj
                    try:
                        raw_events = list(device.read())
                    except (BlockingIOError, InterruptedError):
                        continue
                    except (OSError, Exception) as dev_err:
                        # Device disconnected (e.g. input-remapper reloaded or USB unplugged)
                        dev_name = getattr(device, "name", "unknown")
                        dev_path = getattr(device, "path", "?")
                        print(f"evdev: device disconnected on '{dev_name}' ({dev_path}): {dev_err}")
                        self._remove_device(device)
                        continue

                    if not self._running or not raw_events:
                        continue

                    self._handle_events(raw_events)

        except Exception as e:
            print(f"evdev loop error: {e}")
        finally:
            # Guaranteed fail-safe ungrab: If the loop exits for any reason,
            # ensure all devices are ungrabbed so user input is never frozen
            self._emergency_ungrab_all()

    def _handle_events(self, raw_events):
        """Process a batch of events with minimal overhead."""
        to_forward = []
        for event in raw_events:
            consumed = False

            if event.type == ec.EV_KEY:
                # Track Ctrl state
                if event.code in _EV_CTRL_CODES:
                    if event.value != 0:
                        self._ev_ctrl_down.add(event.code)
                    else:
                        self._ev_ctrl_down.discard(event.code)
                    self.ctrl_pressed = bool(self._ev_ctrl_down)

                # Intercept ALL Ctrl+Numpad events (down, repeat, release)
                elif self.ctrl_pressed and event.code in _EV_NUMPAD_MAP:
                    if event.value == 1:  # key down → trigger strategem
                        button_id = _EV_NUMPAD_MAP[event.code]
                        self._trigger(button_id)
                    consumed = True  # swallow down, repeat, and release

            # Forward everything we didn't consume (including SYN, LED, mouse movement, etc.)
            if not consumed:
                to_forward.append(event)

        if to_forward and self._ev_uinput:
            try:
                with self._ev_lock:
                    for ev in to_forward:
                        self._ev_uinput.write_event(ev)
            except (OSError, Exception):
                # Ignore transient write errors on individual events
                pass

    def _emergency_ungrab_all(self):
        """Emergency release of all devices to ensure keyboard/mouse are never locked."""
        with self._dev_lock:
            if self._ev_selector:
                try:
                    self._ev_selector.close()
                except Exception:
                    pass
                self._ev_selector = None
            for dev in list(self._ev_devices):
                try:
                    dev.ungrab()
                except Exception:
                    pass
                try:
                    dev.close()
                except Exception:
                    pass
            self._ev_devices.clear()
            if self._ev_uinput:
                try:
                    with self._ev_lock:
                        self._ev_uinput.close()
                except Exception:
                    pass
                self._ev_uinput = None

    def _stop_evdev(self):
        # Signal thread to exit and wait for it to finish
        self._running = False
        if self._ev_thread and self._ev_thread.is_alive():
            self._ev_thread.join(timeout=0.5)
        self._ev_thread = None
        if self._hotplug_thread and self._hotplug_thread.is_alive():
            self._hotplug_thread.join(timeout=0.5)
        self._hotplug_thread = None
        self._emergency_ungrab_all()

    # ─── pynput backend (Windows / fallback) ────────────────────────────

    def _start_pynput(self):
        self._pynput_controller = KeyboardController()
        self._pynput_listener = pynput_keyboard.Listener(
            on_press=self._pynput_on_press,
            on_release=self._pynput_on_release,
        )
        self._pynput_listener.daemon = True
        self._pynput_listener.start()

    def _stop_pynput(self):
        if self._pynput_listener:
            self._pynput_listener.stop()
            self._pynput_listener = None

    def _pynput_on_press(self, key):
        if key in (PynputKey.ctrl_l, PynputKey.ctrl_r):
            self.ctrl_pressed = True
            self._pynput_ctrl_down.add(key)
            return
        if not self.ctrl_pressed:
            return
        vk = getattr(key, "vk", None)
        if vk is None:
            return
        button_id = _NUMPAD_VK_MAP.get(vk)
        if button_id:
            self._trigger(button_id)

    def _pynput_on_release(self, key):
        if key in (PynputKey.ctrl_l, PynputKey.ctrl_r):
            self._pynput_ctrl_down.discard(key)
            self.ctrl_pressed = bool(self._pynput_ctrl_down)

    def _release_ctrl_modifiers(self):
        if self._ev_uinput and self._ev_ctrl_down:
            with self._ev_lock:
                for code in list(self._ev_ctrl_down):
                    self._ev_uinput.write(ec.EV_KEY, code, 0)
                self._ev_uinput.syn()
            self._ev_ctrl_down.clear()
            self.ctrl_pressed = False
        elif self._pynput_controller and self._pynput_ctrl_down:
            for key in list(self._pynput_ctrl_down):
                try:
                    self._pynput_controller.release(key)
                except Exception:
                    pass
            self._pynput_ctrl_down.clear()
            self.ctrl_pressed = False

    # ─── Shared trigger / execute logic ─────────────────────────────────

    def _trigger(self, button_key: str):
        if self._executing:
            return
        name = self.db.get_assignment(button_key)
        if not name or name == "__None__":
            return
        code = self.db.get(name, "Code")
        if not code:
            return
        self._executing = True
        t = threading.Thread(target=self._execute, args=(code,), daemon=True)
        t.start()

    def _execute(self, code: str):
        release_ctrl = False  # Default in case of early exception
        try:
            arrow_keys, delay_ms, release_ctrl = self.get_settings()
            delay = delay_ms / 1000.0

            if release_ctrl:
                self._release_ctrl_modifiers()

            if self._ev_uinput:
                # ── evdev output ──
                key_map = _EV_ARROW_KEYS if arrow_keys else _EV_WASD_KEYS
                for ch in code:
                    if not self.ctrl_pressed and not release_ctrl:
                        return
                    keycode = key_map.get(ch)
                    if keycode is None:
                        continue
                    with self._ev_lock:
                        self._ev_uinput.write(ec.EV_KEY, keycode, 1)
                        self._ev_uinput.syn()
                    time.sleep(delay)
                    with self._ev_lock:
                        self._ev_uinput.write(ec.EV_KEY, keycode, 0)
                        self._ev_uinput.syn()
                    time.sleep(delay)

            elif self._pynput_controller:
                # ── pynput output ──
                key_map = _ARROW_KEYS if arrow_keys else _WASD_KEYS
                for ch in code:
                    if not self.ctrl_pressed and not release_ctrl:
                        return
                    k = key_map.get(ch)
                    if k is None:
                        continue
                    self._pynput_controller.press(k)
                    time.sleep(delay)
                    self._pynput_controller.release(k)
                    time.sleep(delay)
        finally:
            self._executing = False


# ─── Custom Qt widgets ──────────────────────────────────────────────────────

class ClickableLabel(QLabel):
    """QLabel that emits signals on click/hover."""
    clicked = pyqtSignal()
    right_clicked = pyqtSignal()
    entered = pyqtSignal()
    left = pyqtSignal()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        elif ev.button() == Qt.MouseButton.RightButton:
            self.right_clicked.emit()
        super().mousePressEvent(ev)

    def enterEvent(self, ev):
        self.entered.emit()
        super().enterEvent(ev)

    def leaveEvent(self, ev):
        self.left.emit()
        super().leaveEvent(ev)


# ─── Device selection dialog ────────────────────────────────────────────────

class DeviceSelectionDialog(QDialog):
    """Dialog to select which input devices to grab for hotkeys."""

    def __init__(self, hotkey_mgr: 'HotkeyManager', parent=None):
        super().__init__(parent)
        self.hotkey_mgr = hotkey_mgr
        self.device_checkboxes: Dict[str, QCheckBox] = {}
        self.setWindowTitle("Select Input Devices")
        self.setStyleSheet(f"background-color: {DARK_BG}; color: white;")
        self.setMinimumSize(640, 460)
        self.resize(700, 500)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)
        
        # Instructions
        instr = QLabel("Select which input devices to use for global hotkeys:")
        instr.setStyleSheet("color: #ccc; margin-bottom: 8px;")
        layout.addWidget(instr)
        
        # Device list with scrolling
        scroll = QScrollArea()
        scroll.setStyleSheet(f"background-color: {DARK_BG}; border: 1px solid #444;")
        scroll_widget = QWidget()
        scroll_layout = QVBoxLayout(scroll_widget)
        scroll_layout.setContentsMargins(0, 0, 0, 0)
        scroll_layout.setSpacing(4)
        
        # Get available devices
        available = self._get_available_devices()
        selected_paths = hotkey_mgr.get_selected_device_paths()
        
        for dev_path, dev_name in available:
            cb = QCheckBox(dev_name)
            cb.setStyleSheet("QCheckBox { color: white; spacing: 4px; }")
            is_selected = selected_paths is None or dev_path in selected_paths
            cb.setChecked(is_selected)
            self.device_checkboxes[dev_path] = cb
            scroll_layout.addWidget(cb)
        
        scroll_layout.addStretch()
        scroll.setWidget(scroll_widget)
        scroll.setWidgetResizable(True)
        layout.addWidget(scroll)
        
        # Buttons
        btn_layout = QHBoxLayout()
        sel_all = QPushButton("Select All")
        sel_all.setStyleSheet("QPushButton { background-color: #444; color: white; padding: 6px; }")
        sel_all.clicked.connect(lambda: [cb.setChecked(True) for cb in self.device_checkboxes.values()])
        desel_all = QPushButton("Deselect All")
        desel_all.setStyleSheet("QPushButton { background-color: #444; color: white; padding: 6px; }")
        desel_all.clicked.connect(lambda: [cb.setChecked(False) for cb in self.device_checkboxes.values()])
        btn_layout.addWidget(sel_all)
        btn_layout.addWidget(desel_all)
        layout.addLayout(btn_layout)
        
        # OK/Cancel
        dialog_btns = QHBoxLayout()
        ok_btn = QPushButton("OK")
        ok_btn.setStyleSheet("QPushButton { background-color: #555; color: white; padding: 8px 20px; }")
        ok_btn.clicked.connect(self.accept)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setStyleSheet("QPushButton { background-color: #444; color: white; padding: 8px 20px; }")
        cancel_btn.clicked.connect(self.reject)
        dialog_btns.addStretch()
        dialog_btns.addWidget(ok_btn)
        dialog_btns.addWidget(cancel_btn)
        layout.addLayout(dialog_btns)

    def _get_available_devices(self) -> List[Tuple[str, str]]:
        """Get list of (path, name) for available input devices."""
        devices = []
        try:
            for device_path in evdev.list_devices():
                try:
                    dev = evdev.InputDevice(device_path)
                    if _is_our_virtual_device(dev.name):
                        dev.close()
                        continue
                    caps = dev.capabilities(verbose=False)
                    key_caps = set(caps.get(ec.EV_KEY, []))
                    has_numpad = bool(key_caps & set(_EV_NUMPAD_MAP.keys()))
                    has_ctrl = bool(key_caps & _EV_CTRL_CODES)
                    has_wasd = bool(key_caps & set(_EV_WASD_KEYS.values()))
                    if has_numpad or has_ctrl or has_wasd:
                        is_virt = _is_virtual_device(dev.name)
                        tag = "[Virtual] " if is_virt else "[Hardware] "
                        devices.append((device_path, f"{tag}{dev.name} ({device_path})"))
                    dev.close()
                except Exception:
                    pass
        except Exception:
            pass
        return devices

    def get_selected_paths(self) -> Optional[set]:
        """Return None if all selected, else set of selected paths."""
        selected = {p for p, cb in self.device_checkboxes.items() if cb.isChecked()}
        if len(selected) == len(self.device_checkboxes) and len(selected) > 0:
            return None
        return selected if selected else None


# ─── Naga configuration dialog ──────────────────────────────────────────────

class NagaConfigDialog(QDialog):
    """Dialog to configure mapping for the 12 Razer Naga side buttons."""

    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.combos: Dict[int, QComboBox] = {}
        self.setWindowTitle("Configure Naga Mappings")
        self.setStyleSheet(f"background-color: {DARK_BG}; color: white;")
        self.setMinimumWidth(440)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        instr = QLabel("Map each Razer Naga button (1–12) to its corresponding Numpad key:")
        instr.setStyleSheet("color: #ccc; font-size: 11px;")
        instr.setWordWrap(True)
        layout.addWidget(instr)

        # 2 columns of 6 buttons each
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)

        for slot in range(1, 13):
            col_offset = 0 if slot <= 6 else 3
            row = (slot - 1) % 6

            lbl = QLabel(f"Naga {slot:2d}:")
            lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            lbl.setStyleSheet("color: #FFD700;")
            grid.addWidget(lbl, row, col_offset)

            combo = QComboBox()
            combo.setStyleSheet(
                "QComboBox { background-color: #2a2a2a; color: white; border: 1px solid #555; padding: 4px 8px; border-radius: 3px; }"
                "QComboBox QAbstractItemView { background-color: #2a2a2a; color: white; selection-background-color: #FFD700; selection-color: black; }"
            )
            current_target = self.settings.get("Naga", f"NagaMap_{slot}", DEFAULT_NAGA_MAPPINGS.get(slot, str(slot)))
            for key_val, key_label in NAGA_KEY_CHOICES:
                combo.addItem(key_label, key_val)
                if key_val == current_target:
                    combo.setCurrentIndex(combo.count() - 1)

            self.combos[slot] = combo
            grid.addWidget(combo, row, col_offset + 1)

        layout.addLayout(grid)

        # Button row: Reset Defaults on left, Save/Cancel on right
        btn_layout = QHBoxLayout()
        reset_btn = QPushButton("Reset Defaults")
        reset_btn.setStyleSheet(
            "QPushButton { background-color: #444; color: white; padding: 6px 14px; border: 1px solid #666; border-radius: 3px; }"
            "QPushButton:hover { background-color: #555; }"
        )
        reset_btn.clicked.connect(self._reset_defaults)
        btn_layout.addWidget(reset_btn)

        btn_layout.addStretch()

        ok_btn = QPushButton("Save")
        ok_btn.setStyleSheet(
            "QPushButton { background-color: #555; color: white; padding: 6px 20px; border: 1px solid #777; border-radius: 3px; font-weight: bold; }"
            "QPushButton:hover { background-color: #666; }"
        )
        ok_btn.clicked.connect(self._save_and_accept)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setStyleSheet(
            "QPushButton { background-color: #333; color: white; padding: 6px 16px; border: 1px solid #555; border-radius: 3px; }"
            "QPushButton:hover { background-color: #444; }"
        )
        cancel_btn.clicked.connect(self.reject)

        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

    def _reset_defaults(self):
        for slot, combo in self.combos.items():
            default_key = DEFAULT_NAGA_MAPPINGS.get(slot, str(slot))
            idx = combo.findData(default_key)
            if idx >= 0:
                combo.setCurrentIndex(idx)

    def _save_and_accept(self):
        for slot, combo in self.combos.items():
            target_key = combo.currentData()
            self.settings.set("Naga", f"NagaMap_{slot}", target_key)
        self.accept()


# ─── Status window ──────────────────────────────────────────────────────────

class StatusWindow(QDialog):
    dismissed = pyqtSignal()
    retry_requested = pyqtSignal()

    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Parsing Strategems")
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        self.html_label = QLabel("HTML Download: Checking...")
        self.ini_label = QLabel("DB Generation: Waiting...")
        self.icon_label = QLabel("Placeholder Generation: Waiting...")
        self.dl_label = QLabel("Icon Download: Waiting...")
        for lbl in (self.html_label, self.ini_label, self.icon_label, self.dl_label):
            lbl.setWordWrap(True)
            layout.addWidget(lbl)

        row = QHBoxLayout()
        self.auto_close_cb = QCheckBox("Auto-close when complete")
        self.auto_close_cb.setChecked(settings.getbool("Settings", "AutoClose", True))
        self.auto_close_cb.toggled.connect(self._on_auto_close_toggled)
        row.addWidget(self.auto_close_cb)
        self.retry_btn = QPushButton("Retry")
        self.retry_btn.clicked.connect(self._on_retry)
        self.retry_btn.hide()
        row.addWidget(self.retry_btn)
        self.dismiss_btn = QPushButton("Dismiss")
        self.dismiss_btn.clicked.connect(self._on_dismiss)
        row.addWidget(self.dismiss_btn)
        layout.addLayout(row)

        # Restore position
        x = settings.get("GUI", "StatusX")
        y = settings.get("GUI", "StatusY")
        if x and y:
            self.move(int(x), int(y))

        self._auto_close_timer: Optional[QTimer] = None
        self._already_dismissed = False
        self._init_complete = False

    def _on_retry(self):
        self.reset_for_retry()
        self.retry_requested.emit()

    def show_failure(self):
        self._init_complete = False
        self._stop_timer()
        self.retry_btn.show()
        self.adjustSize()

    def reset_for_retry(self):
        self._init_complete = False
        self._stop_timer()
        self.retry_btn.hide()
        self.html_label.setText("HTML Download: Checking...")
        self.ini_label.setText("DB Generation: Waiting...")
        self.icon_label.setText("Placeholder Generation: Waiting...")
        self.dl_label.setText("Icon Download: Waiting...")
        self.adjustSize()

    def _on_auto_close_toggled(self, checked):
        self.settings.set("Settings", "AutoClose", int(checked))
        if not checked:
            # Unchecked: cancel any running timer
            self._stop_timer()
        else:
            # Re-checked: start timer if init already finished
            if self._init_complete:
                self.start_auto_close()

    def _on_dismiss(self):
        if self._already_dismissed:
            return
        self._already_dismissed = True
        self._stop_timer()
        self._save_pos()
        self.dismissed.emit()
        self.close()

    def closeEvent(self, ev):
        if not self._already_dismissed:
            self._already_dismissed = True
            self._stop_timer()
            self._save_pos()
            self.dismissed.emit()
        super().closeEvent(ev)

    def _save_pos(self):
        self.settings.set("GUI", "StatusX", self.x())
        self.settings.set("GUI", "StatusY", self.y())

    def start_auto_close(self):
        self._init_complete = True
        if self.auto_close_cb.isChecked():
            self._stop_timer()  # Clear any existing timer first
            self._auto_close_timer = QTimer(self)
            self._auto_close_timer.setSingleShot(True)
            self._auto_close_timer.timeout.connect(self._on_dismiss)
            self._auto_close_timer.start(3000)

    def _stop_timer(self):
        if self._auto_close_timer:
            self._auto_close_timer.stop()
            self._auto_close_timer = None

    def moveEvent(self, ev):
        self._save_pos()
        super().moveEvent(ev)


# ─── Main window ────────────────────────────────────────────────────────────

class MainWindow(QMainWindow):
    def __init__(self, data_dir: Path, settings: Settings, db: StrategemDB,
                 hotkey_mgr: HotkeyManager, parent=None):
        super().__init__(parent)
        self.data_dir = data_dir
        self.settings = settings
        self.db = db
        self.hotkey_mgr = hotkey_mgr
        self.icon_dir = data_dir / "icons"

        self.current_items_per_row = DEFAULT_ITEMS_PER_ROW
        self.category_strats: Dict[str, List[Strategem]] = {}
        self.is_naga_mode = self.settings.getbool("Numpad", "NagaMode", False)
        self.selected_strategem: str = ""
        self.selected_numpad_key: str = ""
        self.strat_buttons: Dict[str, ClickableLabel] = {}
        self.numpad_buttons: Dict[str, ClickableLabel] = {}
        self.low_delay_warning_shown = False
        self.secret_buffer = ""

        self.setWindowTitle("Stratagem Numpad")
        self.setStyleSheet(f"background-color: {DARK_BG}; color: white;")

        # Set window icon
        icon_path = get_icon_path()
        if icon_path:
            self.setWindowIcon(QIcon(str(icon_path)))

        self._build_ui()
        self._load_assignments()

        self.setMinimumSize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)

        # Restore saved window size if valid, otherwise use default 17-item width & height
        saved_w = self.settings.getint("GUI", "NumpadW", 0)
        saved_h = self.settings.getint("GUI", "NumpadH", 0)
        if saved_w >= MIN_WINDOW_WIDTH and saved_h >= MIN_WINDOW_HEIGHT:
            self.resize(saved_w, saved_h)
        else:
            self.resize(DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT)

        self._update_reflow_for_width(self.width())

        # Restore position
        x = settings.get("GUI", "NumpadX")
        y = settings.get("GUI", "NumpadY")
        if x and y:
            self.move(int(x), int(y))

        self.hotkey_mgr.start()
        # Update input status after hotkey manager starts (evdev may grab devices asynchronously)
        QTimer.singleShot(250, self._update_input_status)
        # Periodic input status & watchdog timer (checks health and updates device status)
        self._watchdog_timer = QTimer(self)
        self._watchdog_timer.timeout.connect(self._watchdog_check)
        self._watchdog_timer.start(1000)

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(5, 5, 5, 5)
        main_layout.setSpacing(10)

        # ── Left: strategem scroll area & container ──
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll_area.setStyleSheet("""
            QScrollArea {
                border: none;
                background: transparent;
            }
            QScrollBar:vertical {
                background: #1e1e1e;
                width: 8px;
                margin: 0px;
                border-radius: 4px;
            }
            QScrollBar::handle:vertical {
                background: #555;
                min-height: 25px;
                border-radius: 4px;
            }
            QScrollBar::handle:vertical:hover {
                background: #777;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
                background: none;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: none;
            }
        """)

        self.grid_widget = QWidget()
        self.grid_widget.setStyleSheet("background: transparent;")
        self.grid_layout = QVBoxLayout(self.grid_widget)
        self.grid_layout.setContentsMargins(0, 0, 0, 0)
        self.grid_layout.setSpacing(0)

        self.category_widgets: Dict[str, QWidget] = {}
        self.category_grids: Dict[str, QGridLayout] = {}

        for cat in ("Missing", "Yellow", "Red", "Green", "Blue"):
            cat_w = QWidget()
            cat_grid = QGridLayout(cat_w)
            cat_grid.setContentsMargins(0, 0, 0, 0)
            cat_grid.setSpacing(ICON_SPACING)
            cat_grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            self.category_widgets[cat] = cat_w
            self.category_grids[cat] = cat_grid
            self.grid_layout.addWidget(cat_w, 0)
            if cat != "Blue":
                self.grid_layout.addStretch(1)

        self.scroll_area.setWidget(self.grid_widget)
        main_layout.addWidget(self.scroll_area, 1)

        # ── Right: numpad + controls container ──
        self.right_widget = QWidget()
        self.right_widget.setFixedWidth(220)
        right = QVBoxLayout(self.right_widget)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)

        # ── Top Panel: Naga toggle + Pad (anchored to top right) ──
        top_panel = QWidget()
        top_layout = QVBoxLayout(top_panel)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(0)

        naga_row = QHBoxLayout()
        naga_row.setContentsMargins(0, 0, 0, 0)
        naga_row.setSpacing(6)
        naga_row.addStretch()

        self.naga_mode_cb = QCheckBox("NagaMode")
        self.naga_mode_cb.setFont(QFont("Segoe UI", 10))
        self.naga_mode_cb.setStyleSheet("color: white;")
        self.naga_mode_cb.setChecked(self.is_naga_mode)
        self.naga_mode_cb.toggled.connect(self._toggle_naga_mode)
        naga_row.addWidget(self.naga_mode_cb)

        self.naga_cfg_btn = QPushButton("⚙")
        self.naga_cfg_btn.setFixedSize(24, 24)
        self.naga_cfg_btn.setToolTip("Configure Naga Mappings")
        self.naga_cfg_btn.setStyleSheet(
            "QPushButton { color: white; background-color: #333; border: 1px solid #555; border-radius: 3px; font-size: 13px; }"
            "QPushButton:hover { background-color: #444; border-color: #777; }"
        )
        self.naga_cfg_btn.clicked.connect(self._open_naga_config)
        naga_row.addWidget(self.naga_cfg_btn)
        naga_row.addStretch()

        top_layout.addLayout(naga_row)
        top_layout.addSpacing(6)

        # Numpad grid widget (fixed size matching standard numpad: 215x270)
        self.numpad_widget = QWidget()
        self.numpad_widget.setFixedSize(215, 270)
        self.numpad_grid = QGridLayout(self.numpad_widget)
        self.numpad_grid.setSpacing(5)
        self.numpad_grid.setContentsMargins(0, 0, 0, 0)
        self.numpad_grid.setSizeConstraint(QGridLayout.SizeConstraint.SetFixedSize)
        self.numpad_widget.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        self._rebuild_numpad_grid()
        top_layout.addWidget(self.numpad_widget, 0, Qt.AlignmentFlag.AlignCenter)

        right.addWidget(top_panel, 0, Qt.AlignmentFlag.AlignTop)

        # Expanding vertical stretch between top pad and bottom info/checkbox pane
        right.addStretch(1)

        # ── Bottom Panel: Controls & Hover info (anchored to bottom right) ──
        bottom_panel = QWidget()
        bottom_layout = QVBoxLayout(bottom_panel)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.setSpacing(5)

        # Delay control
        delay_row = QHBoxLayout()
        lbl = QLabel("Delay:")
        lbl.setFont(QFont("Segoe UI", 10))
        delay_row.addWidget(lbl)

        self.delay_display = QLabel(str(self.settings.getint("Settings", "KeyDelayMS", 67)))
        self.delay_display.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        self.delay_display.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.delay_display.setMinimumWidth(40)
        delay_row.addWidget(self.delay_display)

        ms_lbl = QLabel("ms")
        ms_lbl.setFont(QFont("Segoe UI", 10))
        delay_row.addWidget(ms_lbl)

        up_btn = QPushButton("▲")
        up_btn.setFixedSize(28, 24)
        up_btn.setStyleSheet("color: white; background-color: #333; border: 1px solid #555;")
        up_btn.clicked.connect(self._delay_up)
        delay_row.addWidget(up_btn)

        dn_btn = QPushButton("▼")
        dn_btn.setFixedSize(28, 24)
        dn_btn.setStyleSheet("color: white; background-color: #333; border: 1px solid #555;")
        dn_btn.clicked.connect(self._delay_down)
        delay_row.addWidget(dn_btn)

        delay_row.addStretch()
        bottom_layout.addLayout(delay_row)

        # Checkboxes
        self.always_on_top_cb = QCheckBox("Always on Top")
        self.always_on_top_cb.setFont(QFont("Segoe UI", 10))
        self.always_on_top_cb.setStyleSheet("color: white;")
        self.always_on_top_cb.setChecked(self.settings.getbool("Numpad", "AlwaysOnTop"))
        self.always_on_top_cb.toggled.connect(self._toggle_always_on_top)
        bottom_layout.addWidget(self.always_on_top_cb)
        if self.always_on_top_cb.isChecked():
            self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)

        self.arrow_keys_cb = QCheckBox("Arrow Keys")
        self.arrow_keys_cb.setFont(QFont("Segoe UI", 10))
        self.arrow_keys_cb.setStyleSheet("color: white;")
        self.arrow_keys_cb.setChecked(self.settings.getbool("Numpad", "ArrowKeys", True))
        self.arrow_keys_cb.toggled.connect(
            lambda v: self.settings.set("Numpad", "ArrowKeys", int(v))
        )
        bottom_layout.addWidget(self.arrow_keys_cb)

        self.release_ctrl_cb = QCheckBox("Release Ctrl Before Input")
        self.release_ctrl_cb.setFont(QFont("Segoe UI", 10))
        self.release_ctrl_cb.setStyleSheet("color: white;")
        self.release_ctrl_cb.setChecked(self.settings.getbool("Numpad", "ReleaseCtrl", False))
        self.release_ctrl_cb.toggled.connect(
            lambda v: self.settings.set("Numpad", "ReleaseCtrl", int(v))
        )
        bottom_layout.addWidget(self.release_ctrl_cb)

        # Hover info display
        bottom_layout.addSpacing(6)
        self.info_name = QLabel("")
        self.info_name.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        self.info_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.info_name.setWordWrap(True)
        self.info_name.setMinimumWidth(215)
        bottom_layout.addWidget(self.info_name)

        self.info_warbond = QLabel("")
        self.info_warbond.setFont(QFont("Segoe UI", 10))
        self.info_warbond.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bottom_layout.addWidget(self.info_warbond)

        self.info_assignment = QLabel("")
        self.info_assignment.setFont(QFont("Segoe UI", 10))
        self.info_assignment.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bottom_layout.addWidget(self.info_assignment)

        # Arrow code display
        self.arrow_container = QHBoxLayout()
        self.arrow_container.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.arrow_labels: List[QLabel] = []
        for _ in range(8):
            al = QLabel()
            al.setFixedSize(22, 22)
            al.hide()
            self.arrow_container.addWidget(al)
            self.arrow_labels.append(al)
        bottom_layout.addLayout(self.arrow_container)

        # Status & Version
        self.version_label = QLabel(f"v{VERSION}")
        self.version_label.setFont(QFont("Segoe UI", 9))
        self.version_label.setStyleSheet("color: #aaa; padding: 2px;")
        self.version_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
        self.input_status_label = ClickableLabel()
        self.input_status_label.setFont(QFont("Segoe UI", 9))
        self.input_status_label.setStyleSheet("color: #aaa; padding: 2px;")
        self.input_status_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
        self.input_status_label.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.input_status_label.clicked.connect(self._on_device_status_clicked)

        status_row = QHBoxLayout()
        status_row.addStretch()
        status_row.addWidget(self.version_label)
        status_row.addWidget(self.input_status_label)
        bottom_layout.addLayout(status_row)

        right.addWidget(bottom_panel, 0, Qt.AlignmentFlag.AlignBottom)
        main_layout.addWidget(self.right_widget, 0)

        self._update_input_status()

        # ── Populate strategem grid ──
        self._populate_grid()

    def showEvent(self, ev):
        super().showEvent(ev)
        self._update_reflow_for_width(self.width())

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._update_reflow_for_width(ev.size().width())

    def _update_reflow_for_width(self, win_w: int):
        scrollbar_w = 8 if hasattr(self, "scroll_area") and self.scroll_area.verticalScrollBar().isVisible() else 0
        available_w = win_w - 240 - scrollbar_w  # 10 margins + 10 spacing + 220 right panel + scrollbar
        if available_w > 0:
            new_items = max(MIN_ITEMS_PER_ROW, (available_w + ICON_SPACING) // (ICON_SIZE + ICON_SPACING))
            if new_items != self.current_items_per_row:
                self.current_items_per_row = new_items
                self._reflow_grid()

    def _watchdog_check(self):
        """Heartbeat monitor: keeps status updated and recovers from unexpected backend stalls."""
        if hasattr(self, "hotkey_mgr") and self.hotkey_mgr:
            if not self.hotkey_mgr.is_healthy():
                print("Watchdog: HotkeyManager backend stalled. Restarting...")
                self.hotkey_mgr.restart_evdev()
            self._update_input_status()

    def _update_input_status(self):
        mgr = self.hotkey_mgr
        status = None
        evdev_available = False
        pynput_available = False

        if platform.system() == "Linux" and hasattr(mgr, "_ev_devices"):
            with mgr._dev_lock:
                count = len(mgr._ev_devices)
            if count > 0:
                status = f"evdev: grabbed {count} device(s)"
                evdev_available = True
            elif mgr._running and HAS_EVDEV:
                status = "evdev: scanning for devices..."
                evdev_available = True

        if hasattr(mgr, "_pynput_listener") and mgr._pynput_listener:
            pynput_available = True
            if not evdev_available:
                status = "pynput: active"

        if not evdev_available and not pynput_available:
            status = "failed to grab any devices"

        if status is None:
            status = "No hotkey backend"

        self.input_status_label.setText(status)

    def _populate_grid(self):
        strategems = self.db.load_strategems()
        strategems = self._sort_by_color(strategems)

        # Separate strategems with missing icons from those with icons
        missing_icons = []
        with_icons = []
        for s in strategems:
            icon_path = self.icon_dir / s.color / (safe_filename(s.name) + ".png")
            if icon_path.exists():
                with_icons.append(s)
            else:
                missing_icons.append(s)

        # Group strategems with icons by color
        groups: Dict[str, List[Strategem]] = {
            "Yellow": [], "Red": [], "Green": [], "Blue": []
        }
        for s in with_icons:
            groups.setdefault(s.color, []).append(s)

        # Sort sub-groups
        groups["Blue"] = self._sort_blue(groups.get("Blue", []))
        groups["Red"] = self._sort_red(groups.get("Red", []))
        groups["Green"] = self._sort_green(groups.get("Green", []))

        self.category_strats = {
            "Missing": missing_icons,
            "Yellow": groups.get("Yellow", []),
            "Red": groups.get("Red", []),
            "Green": groups.get("Green", []),
            "Blue": groups.get("Blue", []),
        }

        # Create buttons once
        for cat, items in self.category_strats.items():
            for s in items:
                if s.name not in self.strat_buttons:
                    self.strat_buttons[s.name] = self._make_strat_button(s)

        self._reflow_grid()

    def _reflow_grid(self):
        k = self.current_items_per_row
        for cat, grid in self.category_grids.items():
            while grid.count():
                item = grid.takeAt(0)
                widget = item.widget()
                if widget:
                    widget.setParent(None)

            items = self.category_strats.get(cat, [])
            cat_widget = self.category_widgets.get(cat)
            if not items:
                if cat_widget:
                    cat_widget.hide()
                continue
            if cat_widget:
                cat_widget.show()

            for idx, s in enumerate(items):
                r = idx // k
                c = idx % k
                btn = self.strat_buttons.get(s.name)
                if btn:
                    grid.addWidget(btn, r, c)

    def _make_strat_button(self, s: Strategem) -> ClickableLabel:
        btn = ClickableLabel()
        btn.setFixedSize(ICON_SIZE, ICON_SIZE)
        btn.setAlignment(Qt.AlignmentFlag.AlignCenter)

        icon_path = self.icon_dir / s.color / (safe_filename(s.name) + ".png")
        if icon_path.exists():
            pm = QPixmap(str(icon_path)).scaled(
                ICON_SIZE, ICON_SIZE,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            btn.setPixmap(pm)
        else:
            btn.setText("?")
            btn.setFont(QFont("Segoe UI", 14))

        btn.setStyleSheet("border: 1px solid #333;")
        btn.clicked.connect(lambda name=s.name: self._strat_clicked(name))
        btn.entered.connect(lambda name=s.name: self._show_strat_info(name))
        btn.left.connect(self._clear_info)
        return btn

    # ── Sorting helpers ──

    def _sort_by_color(self, strats: List[Strategem]) -> List[Strategem]:
        prio = {"Yellow": 0, "Red": 1, "Green": 2, "Blue": 3}
        return sorted(strats, key=lambda s: prio.get(s.color, 4))

    def _sort_blue(self, items: List[Strategem]) -> List[Strategem]:
        vehicles, top, prio, other = [], [], [], []
        for s in items:
            n = s.name
            if any(k in n for k in ("Exosuit", "Vehicule", "Vehicle")):
                vehicles.append(s)
            elif any(k in n for k in ("Hover", "Jump", "Warp")):
                top.append(s)
            elif any(k in n for k in ("Guard Dog", "Pack", "Shield", "Hellbomb")):
                prio.append(s)
            else:
                other.append(s)
        return vehicles + top + prio + other

    def _sort_red(self, items: List[Strategem]) -> List[Strategem]:
        rearm, eagles, regular = [], [], []
        for s in items:
            if "Eagle Rearm" in s.name:
                rearm.append(s)
            elif "Eagle" in s.name:
                eagles.append(s)
            else:
                regular.append(s)
        return rearm + eagles + regular

    def _sort_green(self, items: List[Strategem]) -> List[Strategem]:
        regular, sentries = [], []
        for s in items:
            if "Sentry" in s.name or "Emplacement" in s.name:
                sentries.append(s)
            else:
                regular.append(s)
        return regular + sentries

    # ── NagaMode and Numpad Grid Rebuilding ──

    def _get_naga_mapping(self, slot: int) -> str:
        return self.settings.get("Naga", f"NagaMap_{slot}", DEFAULT_NAGA_MAPPINGS.get(slot, str(slot)))

    def _open_naga_config(self):
        dialog = NagaConfigDialog(self.settings, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            if self.is_naga_mode:
                self._load_assignments()

    def _toggle_naga_mode(self, checked: bool):
        self.is_naga_mode = bool(checked)
        self.settings.set("Numpad", "NagaMode", int(checked))
        self._rebuild_numpad_grid()
        self._deselect_all()

    def _rebuild_numpad_grid(self):
        # Clear existing buttons from layout
        while self.numpad_grid.count():
            item = self.numpad_grid.takeAt(0)
            widget = item.widget()
            if widget:
                widget.setParent(None)
                widget.deleteLater()
        self.numpad_buttons.clear()
        self.selected_numpad_key = ""

        if self.is_naga_mode:
            # 3x4 layout centered in 215x270 space (margins top=27, bottom=28 center 4 rows of 50px)
            self.numpad_grid.setContentsMargins(0, 27, 0, 28)
            col_widths = [68, 69, 68]
            for slot in range(1, 13):
                row = (slot - 1) // 3
                col = (slot - 1) % 3
                w = col_widths[col]
                h = 50
                key_id = f"Naga_{slot}"
                btn = ClickableLabel()
                btn.setFixedSize(w, h)
                btn.setAlignment(Qt.AlignmentFlag.AlignCenter)
                btn.setText(str(slot))
                btn.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
                btn.setStyleSheet(
                    "border: 1px solid #555; color: white; background-color: #2a2a2a;"
                )
                btn.clicked.connect(lambda s=slot: self._naga_clicked(s))
                btn.right_clicked.connect(lambda s=slot: self._naga_right_clicked(s))
                btn.entered.connect(lambda s=slot: self._show_naga_info(s))
                btn.left.connect(self._clear_info)
                self.numpad_grid.addWidget(btn, row, col, 1, 1)
                self.numpad_buttons[key_id] = btn
        else:
            # Standard Numpad layout (flush margins fill entire 215x270 space)
            self.numpad_grid.setContentsMargins(0, 0, 0, 0)
            btn_defs = [
                ("NumLock", 0, 0, 1, 1, 50, 50),
                ("/",       0, 1, 1, 1, 50, 50),
                ("*",       0, 2, 1, 1, 50, 50),
                ("-",       0, 3, 1, 1, 50, 50),
                ("7",       1, 0, 1, 1, 50, 50),
                ("8",       1, 1, 1, 1, 50, 50),
                ("9",       1, 2, 1, 1, 50, 50),
                ("+",       1, 3, 2, 1, 50, 105),
                ("4",       2, 0, 1, 1, 50, 50),
                ("5",       2, 1, 1, 1, 50, 50),
                ("6",       2, 2, 1, 1, 50, 50),
                ("1",       3, 0, 1, 1, 50, 50),
                ("2",       3, 1, 1, 1, 50, 50),
                ("3",       3, 2, 1, 1, 50, 50),
                ("Enter",   3, 3, 2, 1, 50, 105),
                ("0",       4, 0, 1, 2, 105, 50),
                (".",       4, 2, 1, 1, 50, 50),
            ]
            for key, r, c, rs, cs, w, h in btn_defs:
                btn = ClickableLabel()
                btn.setFixedSize(w, h)
                btn.setAlignment(Qt.AlignmentFlag.AlignCenter)
                btn.setText(self._NUMPAD_DISPLAY.get(key, key))
                btn.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
                btn.setStyleSheet(
                    "border: 1px solid #555; color: white; background-color: #2a2a2a;"
                )
                btn.clicked.connect(lambda k=key: self._numpad_clicked(k))
                btn.right_clicked.connect(lambda k=key: self._numpad_right_clicked(k))
                btn.entered.connect(lambda k=key: self._show_numpad_info(k))
                btn.left.connect(self._clear_info)
                self.numpad_grid.addWidget(btn, r, c, rs, cs)
                self.numpad_buttons[key] = btn

        self._load_assignments()

    def _load_assignments(self):
        if self.is_naga_mode:
            for slot in range(1, 13):
                target_key = self._get_naga_mapping(slot)
                name = self.db.get_assignment(target_key)
                self._update_naga_button(slot, name)
        else:
            for key in self.numpad_buttons:
                name = self.db.get_assignment(key)
                if name:
                    self._update_numpad_button(key, name)

    # ── Click handlers ──

    def _strat_clicked(self, name: str):
        if self.selected_numpad_key:
            if self.selected_numpad_key.startswith("Naga_"):
                slot = int(self.selected_numpad_key.split("_")[1])
                target_key = self._get_naga_mapping(slot)
                self.db.set_assignment(target_key, name)
                self._update_naga_button(slot, name)
            else:
                self._assign(name, self.selected_numpad_key)
            self._deselect_all()
        elif self.selected_strategem == name:
            # Clicking same strategem deselects
            self._deselect_all()
        else:
            self._deselect_all()
            self.selected_strategem = name
            if name in self.strat_buttons:
                self.strat_buttons[name].setStyleSheet(
                    "border: 2px solid #FFD700;"
                )

    def _numpad_clicked(self, key: str):
        if self.selected_strategem:
            # Strategem already selected → assign
            self._assign(self.selected_strategem, key)
            self._deselect_all()
        elif self.selected_numpad_key == key:
            self._deselect_all()
        else:
            self._deselect_all()
            self.selected_numpad_key = key
            if key in self.numpad_buttons:
                self.numpad_buttons[key].setStyleSheet(
                    "border: 2px solid #FFD700; color: white; background-color: #2a2a2a;"
                )

    def _numpad_right_clicked(self, key: str):
        self.db.set_assignment(key, "__None__")
        self._update_numpad_button(key, "__None__")
        self._deselect_all()

    def _naga_clicked(self, slot: int):
        target_key = self._get_naga_mapping(slot)
        key_id = f"Naga_{slot}"
        if self.selected_strategem:
            # Strategem already selected → assign to target_key
            self.db.set_assignment(target_key, self.selected_strategem)
            self._update_naga_button(slot, self.selected_strategem)
            self._deselect_all()
        elif self.selected_numpad_key == key_id:
            self._deselect_all()
        else:
            self._deselect_all()
            self.selected_numpad_key = key_id
            if key_id in self.numpad_buttons:
                self.numpad_buttons[key_id].setStyleSheet(
                    "border: 2px solid #FFD700; color: white; background-color: #2a2a2a;"
                )

    def _naga_right_clicked(self, slot: int):
        target_key = self._get_naga_mapping(slot)
        self.db.set_assignment(target_key, "__None__")
        self._update_naga_button(slot, "__None__")
        self._deselect_all()

    def _show_naga_info(self, slot: int):
        target_key = self._get_naga_mapping(slot)
        name = self.db.get_assignment(target_key)
        if name and name != "__None__":
            self._show_strat_info(name)
            self.info_assignment.setText(f"Naga {slot} (Numpad {target_key})")
        else:
            self.info_name.setText(f"Naga {slot}")
            self.info_warbond.setText("")
            self.info_assignment.setText(f"Not assigned (Numpad {target_key})")
            self._clear_arrows()

    def _deselect_all(self):
        if self.selected_strategem and self.selected_strategem in self.strat_buttons:
            self.strat_buttons[self.selected_strategem].setStyleSheet(
                "border: 1px solid #333;"
            )
        if self.selected_numpad_key and self.selected_numpad_key in self.numpad_buttons:
            self.numpad_buttons[self.selected_numpad_key].setStyleSheet(
                "border: 1px solid #555; color: white; background-color: #2a2a2a;"
            )
        self.selected_strategem = ""
        self.selected_numpad_key = ""

    def _assign(self, strategem_name: str, button_key: str):
        self.db.set_assignment(button_key, strategem_name)
        self._update_numpad_button(button_key, strategem_name)

    _NUMPAD_DISPLAY = {
        "NumLock": "NL", "/": "/", "*": "*", "-": "-",
        "7": "7", "8": "8", "9": "9", "+": "+",
        "4": "4", "5": "5", "6": "6",
        "1": "1", "2": "2", "3": "3", "Enter": "En",
        "0": "0", ".": ".",
    }

    def _stamp_label_on_pixmap(self, pm: QPixmap, key: str, btn_w: int, btn_h: int) -> QPixmap:
        """Create a button-sized pixmap with the icon centered and label overlaid."""
        # Create full button-size pixmap with dark background
        result = QPixmap(btn_w, btn_h)
        result.fill(QColor(DARK_BG))

        painter = QPainter(result)
        # Center the icon pixmap on the full-size result
        ox = (btn_w - pm.width()) // 2
        oy = (btn_h - pm.height()) // 2
        painter.drawPixmap(ox, oy, pm)

        # Draw text label with dark outline for visibility
        label = self._NUMPAD_DISPLAY.get(key, key)
        font = QFont("Segoe UI", 12, QFont.Weight.Bold)
        painter.setFont(font)

        rect = result.rect()
        # Draw dark outline by drawing text offset in each direction
        painter.setPen(QColor(0, 0, 0, 220))
        for dx, dy in [(-1,-1), (-1,1), (1,-1), (1,1), (-2,0), (2,0), (0,-2), (0,2)]:
            painter.drawText(rect.adjusted(dx, dy, dx, dy), Qt.AlignmentFlag.AlignCenter, label)

        # Draw white text on top
        painter.setPen(QColor(255, 255, 255, 240))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)
        painter.end()
        return result

    def _update_numpad_button(self, key: str, strategem_name: str):
        btn = self.numpad_buttons.get(key)
        if not btn:
            return

        # Determine button dimensions
        w, h = btn.width(), btn.height()
        label = self._NUMPAD_DISPLAY.get(key, key)

        if strategem_name and strategem_name != "__None__":
            color = self.db.get(strategem_name, "Color", "Yellow")
            icon_path = self.icon_dir / color / (safe_filename(strategem_name) + ".png")
            if icon_path.exists():
                if w != h:
                    # Non-square: create scaled version
                    scaled_dir = self.icon_dir / "scaled"
                    scaled_dir.mkdir(exist_ok=True)
                    scaled_path = scaled_dir / f"{safe_filename(strategem_name)}_{w}x{h}.png"
                    if not scaled_path.exists():
                        scale_icon_to_button(str(icon_path), w, h, str(scaled_path))
                    if scaled_path.exists():
                        pm = QPixmap(str(scaled_path))
                    else:
                        pm = QPixmap(str(icon_path)).scaled(
                            w, h, Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation)
                else:
                    pm = QPixmap(str(icon_path)).scaled(
                        w, h, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)
                # Overlay the numpad label on the icon
                pm = self._stamp_label_on_pixmap(pm, key, w, h)
                btn.setPixmap(pm)
                btn.setText("")
            else:
                btn.setPixmap(QPixmap())
                btn.setText("?")
        else:
            # Unassigned: clear pixmap and restore the text label
            btn.setPixmap(QPixmap())
            btn.setText(label)

        btn.setStyleSheet(
            "border: 1px solid #555; color: white; background-color: #2a2a2a;"
        )

    def _update_naga_button(self, slot: int, strategem_name: str):
        key_id = f"Naga_{slot}"
        btn = self.numpad_buttons.get(key_id)
        if not btn:
            return

        w, h = btn.width(), btn.height()
        label = str(slot)

        if strategem_name and strategem_name != "__None__":
            color = self.db.get(strategem_name, "Color", "Yellow")
            icon_path = self.icon_dir / color / (safe_filename(strategem_name) + ".png")
            if icon_path.exists():
                if w != h:
                    scaled_dir = self.icon_dir / "scaled"
                    scaled_dir.mkdir(exist_ok=True)
                    scaled_path = scaled_dir / f"{safe_filename(strategem_name)}_{w}x{h}.png"
                    if not scaled_path.exists():
                        scale_icon_to_button(str(icon_path), w, h, str(scaled_path))
                    if scaled_path.exists():
                        pm = QPixmap(str(scaled_path))
                    else:
                        pm = QPixmap(str(icon_path)).scaled(
                            w, h, Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation)
                else:
                    pm = QPixmap(str(icon_path)).scaled(
                        w, h, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation
                    )
                pm = self._stamp_label_on_pixmap(pm, label, w, h)
                btn.setPixmap(pm)
                btn.setText("")
            else:
                btn.setPixmap(QPixmap())
                btn.setText("?")
        else:
            btn.setPixmap(QPixmap())
            btn.setText(label)

        btn.setStyleSheet(
            "border: 1px solid #555; color: white; background-color: #2a2a2a;"
        )

    def _on_device_status_clicked(self):
        """Show device selection dialog on evdev status click."""
        mgr = self.hotkey_mgr
        # Only show for Linux with evdev active
        if platform.system() != "Linux" or not HAS_EVDEV:
            return
        dialog = DeviceSelectionDialog(mgr, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            selected = dialog.get_selected_paths()
            mgr.set_selected_device_paths(selected)
            # Restart hotkey manager cleanly
            mgr.restart_evdev()
            self._update_input_status()

    # ── Hover info ──

    def _show_strat_info(self, name: str):
        self.info_name.setText(name)
        warbond = self.db.get(name, "Warbond", "General")
        self.info_warbond.setText(warbond if warbond != "General" else "")
        assignment = self.db.find_assignment_for(name)
        if assignment:
            if self.is_naga_mode:
                naga_slots = [s for s in range(1, 13) if self._get_naga_mapping(s) == assignment]
                if naga_slots:
                    slot_str = "/".join(str(s) for s in naga_slots)
                    self.info_assignment.setText(f"Naga {slot_str} (Numpad {assignment})")
                else:
                    self.info_assignment.setText(f"Numpad {assignment}")
            else:
                self.info_assignment.setText(f"Numpad {assignment}")
        else:
            self.info_assignment.setText("")
        code = self.db.get(name, "Code")
        self._show_arrows(code)

    def _show_numpad_info(self, key: str):
        name = self.db.get_assignment(key)
        if name and name != "__None__":
            self._show_strat_info(name)
            self.info_assignment.setText(f"Numpad {key}")
        else:
            self.info_name.setText(f"Numpad {key}")
            self.info_warbond.setText("")
            self.info_assignment.setText("Not assigned")
            self._clear_arrows()

    def _clear_info(self):
        self.info_name.setText("")
        self.info_warbond.setText("")
        self.info_assignment.setText("")
        self._clear_arrows()

    def _show_arrows(self, code: str):
        arrow_dir = self.icon_dir / "arrows"
        arrow_map = {"U": "up.png", "D": "down.png", "L": "left.png", "R": "right.png"}
        for i, lbl in enumerate(self.arrow_labels):
            if i < len(code):
                ch = code[i]
                fname = arrow_map.get(ch)
                if fname:
                    ap = arrow_dir / fname
                    if ap.exists():
                        pm = QPixmap(str(ap)).scaled(
                            20, 20,
                            Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation)
                        lbl.setPixmap(pm)
                        lbl.show()
                        continue
                lbl.hide()
            else:
                lbl.setPixmap(QPixmap())
                lbl.hide()

    def _clear_arrows(self):
        for lbl in self.arrow_labels:
            lbl.setPixmap(QPixmap())
            lbl.hide()

    # ── Delay control ──

    def _delay_up(self):
        val = int(self.delay_display.text()) + 1
        if val <= 999:
            self.delay_display.setText(str(val))

    def _delay_down(self):
        val = int(self.delay_display.text()) - 1
        if val >= 1:
            if val < 25 and int(self.delay_display.text()) >= 25 and not self.low_delay_warning_shown:
                self.low_delay_warning_shown = True
                QMessageBox.warning(
                    self, "Low Delay Warning",
                    "Delays below 25ms may cause reliability issues with longer strategems.\n"
                    "The longer the strategem code, the more delay is recommended.\n\n"
                    "You need about 6-7ms for each strategem input."
                )
            self.delay_display.setText(str(val))

    # ── Always on top ──

    def _toggle_always_on_top(self, checked):
        self.settings.set("Numpad", "AlwaysOnTop", int(checked))
        if checked:
            self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        else:
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowStaysOnTopHint)
        self.show()

    # ── Settings bridge for hotkey manager ──

    def get_hotkey_settings(self) -> Tuple[bool, int, bool]:
        return (self.arrow_keys_cb.isChecked(), int(self.delay_display.text()), self.release_ctrl_cb.isChecked())

    # ── Secret code ──

    def keyPressEvent(self, ev):
        ch = ev.text().lower()
        if ch in "sixevn":
            self.secret_buffer += ch
            if len(self.secret_buffer) > 9:
                self.secret_buffer = self.secret_buffer[-9:]
            if "sixseven" in self.secret_buffer:
                self.secret_buffer = ""
                self._reset_appdata()
                return
            super().keyPressEvent(ev)
        else:
            self.secret_buffer = ""
            super().keyPressEvent(ev)

    def _reset_appdata(self):
        self.hotkey_mgr.stop()

        # Flush state to settings, but clear saved window dimensions so reset reopens at default 17-icon size
        self.settings.set("GUI", "NumpadX", self.x())
        self.settings.set("GUI", "NumpadY", self.y())
        self.settings.remove_option("GUI", "NumpadW")
        self.settings.remove_option("GUI", "NumpadH")
        self.settings.set("Settings", "KeyDelayMS", self.delay_display.text())
        self.settings.set("Numpad", "NagaMode", int(self.is_naga_mode))
        self.settings.save()
        
        # Backup settings INI (preserves Naga mappings, evdev selection, device prefs, and GUI settings)
        settings_path = self.settings.path
        temp_settings = None
        if settings_path.exists():
            temp_dir = tempfile.mkdtemp()
            temp_settings = Path(temp_dir) / "NumpadStrategems.ini"
            shutil.copy(str(settings_path), str(temp_settings))
        
        # Delete entire app data directory (clears cached HTML, icons, strategem assignments)
        try:
            shutil.rmtree(str(self.data_dir))
        except Exception:
            pass
        
        # Restore settings INI from temp backup
        if temp_settings and temp_settings.exists():
            self.data_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy(str(temp_settings), str(settings_path))
            shutil.rmtree(str(temp_settings.parent))
        
        # Restart
        if getattr(sys, "frozen", False):
            os.execv(sys.executable, sys.argv)
        else:
            os.execv(sys.executable, [sys.executable] + sys.argv)

    # ── Save state on close ──

    def closeEvent(self, ev):
        self.settings.set("GUI", "NumpadX", self.x())
        self.settings.set("GUI", "NumpadY", self.y())
        self.settings.set("GUI", "NumpadW", self.width())
        self.settings.set("GUI", "NumpadH", self.height())
        self.settings.set("Settings", "KeyDelayMS", self.delay_display.text())
        self.settings.set("Numpad", "NagaMode", int(self.is_naga_mode))
        self.settings.save()
        self.hotkey_mgr.stop()
        super().closeEvent(ev)

    def moveEvent(self, ev):
        self.settings.set("GUI", "NumpadX", self.x())
        self.settings.set("GUI", "NumpadY", self.y())
        super().moveEvent(ev)


# ─── Auto-updater ───────────────────────────────────────────────────────────

class Updater:
    """Check GitHub for new releases and update the binary."""
    
    @staticmethod
    def _get_ssl_context() -> ssl.SSLContext:
        """Get an SSL context that works in PyInstaller bundles."""
        # Try default context first
        ctx = ssl.create_default_context()
        # Try certifi if available (bundled or installed)
        try:
            import certifi
            ctx.load_verify_locations(certifi.where())
            print("[updater] Using certifi CA bundle")
            return ctx
        except (ImportError, Exception):
            pass
        # Try common system CA paths
        ca_paths = [
            "/etc/ssl/certs/ca-certificates.crt",       # Debian/Ubuntu
            "/etc/pki/tls/certs/ca-bundle.crt",         # RHEL/Fedora
            "/etc/ssl/ca-bundle.pem",                   # openSUSE
            "/etc/ssl/cert.pem",                        # macOS/Alpine
            "/usr/local/share/certs/ca-root-nss.crt",   # FreeBSD
        ]
        for ca in ca_paths:
            if os.path.exists(ca):
                try:
                    ctx.load_verify_locations(ca)
                    print(f"[updater] Using system CA: {ca}")
                    return ctx
                except Exception:
                    continue
        # Last resort: disable verification (still HTTPS, just no cert check)
        print("[updater] WARNING: No CA certs found, disabling SSL verification")
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    
    @staticmethod
    def get_latest_release() -> Optional[Dict]:
        """Fetch latest release info from GitHub API."""
        try:
            url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
            print(f"[updater] Fetching: {url}")
            ctx = Updater._get_ssl_context()
            req = urllib.request.Request(url, headers={"User-Agent": "NumpadStrategems-Updater"})
            with urllib.request.urlopen(req, timeout=10, context=ctx) as response:
                data = json.loads(response.read().decode())
                print(f"[updater] Got release: {data.get('tag_name', '???')}")
                return data
        except Exception as e:
            print(f"[updater] Failed to fetch release: {e}")
            return None
    
    @staticmethod
    def parse_version(version_str: str) -> tuple:
        """Parse version string like 'v0.1.0' into tuple (0, 1, 0)."""
        try:
            cleaned = version_str.lstrip('v')
            parts = cleaned.split('.')
            return tuple(int(p) for p in parts)
        except Exception:
            return (0, 0, 0)
    
    @staticmethod
    def should_update(current_ver: str, latest_ver: str) -> bool:
        """Check if update is available."""
        current = Updater.parse_version(current_ver)
        latest = Updater.parse_version(latest_ver)
        result = latest > current
        print(f"[updater] Current: {current_ver} ({current}) | Latest: {latest_ver} ({latest}) | Update needed: {result}")
        return result
    
    @staticmethod
    def get_platform_asset(release: Dict) -> Optional[Dict]:
        """Find the asset for current platform."""
        system = platform.system()
        platform_str = "Windows" if system == "Windows" else "Linux"
        print(f"[updater] Looking for platform asset: {platform_str}")
        
        for asset in release.get("assets", []):
            name = asset["name"]
            print(f"[updater]   Asset: {name}")
            if platform_str in name:
                print(f"[updater]   -> Match!")
                return asset
        print("[updater] No matching asset found")
        return None
    
    @staticmethod
    def download_and_replace(asset: Dict, new_version: str, progress_callback=None) -> bool:
        """Download new binary with version in filename, delete old binary.

        If `progress_callback` is provided it will be called as
            progress_callback(downloaded_bytes, total_bytes) -> bool
        and should return True to continue or False to cancel.
        """
        try:
            current_exe = os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__)
            if not os.path.exists(current_exe):
                print(f"Current executable not found: {current_exe}")
                return False

            # Determine new filename with version
            system = platform.system()
            platform_str = "Windows" if system == "Windows" else "Linux"
            ext = ".exe" if system == "Windows" else ""
            new_filename = f"NumpadStrategems-{new_version.lstrip('v')}-{platform_str}{ext}"
            new_exe_path = os.path.join(os.path.dirname(current_exe), new_filename)

            # Download to new versioned filename (streamed)
            download_url = asset["browser_download_url"]
            print(f"[updater] Downloading to: {new_exe_path}")
            ctx = Updater._get_ssl_context()
            with urllib.request.urlopen(download_url, timeout=30, context=ctx) as response:
                total = None
                try:
                    total = int(response.getheader('Content-Length') or 0)
                except Exception:
                    total = 0

                downloaded = 0
                tmp_path = new_exe_path + ".part"
                with open(tmp_path, 'wb') as f:
                    chunk_size = 8192
                    while True:
                        chunk = response.read(chunk_size)
                        if not chunk:
                            break
                        f.write(chunk)
                        downloaded += len(chunk)
                        if progress_callback:
                            try:
                                cont = progress_callback(downloaded, total)
                                if cont is False:
                                    print("[updater] Download cancelled by user")
                                    try:
                                        f.close()
                                    except Exception:
                                        pass
                                    try:
                                        os.unlink(tmp_path)
                                    except Exception:
                                        pass
                                    return False
                            except Exception:
                                pass

                # Move temp to final
                os.replace(tmp_path, new_exe_path)

            # Make executable on Linux
            if platform.system() == "Linux":
                os.chmod(new_exe_path, 0o755)

            # Delete old binary
            try:
                os.remove(current_exe)
            except Exception as e:
                print(f"Could not remove old binary: {e}")

            print(f"Update installed to: {new_exe_path}")
            return True

        except Exception as e:
            print(f"Update failed: {e}")
            return False


# ─── Application ────────────────────────────────────────────────────────────

class App:
    def __init__(self):
        self.qt_app = QApplication(sys.argv)
        self.qt_app.setStyle("Fusion")
        
        # Set application name and icon for Wayland/desktop environment
        self.qt_app.setApplicationName("Stratagem Numpad")
        self.qt_app.setApplicationVersion(VERSION)

        # Dark palette
        palette = QPalette()
        palette.setColor(QPalette.ColorRole.Window, QColor(DARK_BG))
        palette.setColor(QPalette.ColorRole.WindowText, QColor("white"))
        palette.setColor(QPalette.ColorRole.Base, QColor("#2a2a2a"))
        palette.setColor(QPalette.ColorRole.AlternateBase, QColor(DARK_BG))
        palette.setColor(QPalette.ColorRole.Text, QColor("white"))
        palette.setColor(QPalette.ColorRole.Button, QColor("#2a2a2a"))
        palette.setColor(QPalette.ColorRole.ButtonText, QColor("white"))
        palette.setColor(QPalette.ColorRole.Highlight, QColor("#FFD700"))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor("black"))
        self.qt_app.setPalette(palette)

        # Set application icon globally (works for both source and compiled binary)
        icon_path = get_icon_path()
        if icon_path:
            self.qt_app.setWindowIcon(QIcon(str(icon_path)))

        self.data_dir = get_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)

        self.settings = Settings(self.data_dir / f"{SCRIPT_NAME}.ini")
        self.db = StrategemDB(self.data_dir)

        self.status_win: Optional[StatusWindow] = None
        self.main_win: Optional[MainWindow] = None
        self.hotkey_mgr: Optional[HotkeyManager] = None
        self.worker: Optional[InitWorker] = None
        self.qt_app.aboutToQuit.connect(self._on_about_to_quit)

    def run(self):
        # Check for updates BEFORE showing init window
        self._check_for_updates_blocking()
        
        # Show status window
        self.status_win = StatusWindow(self.settings)
        self.status_win.dismissed.connect(self._on_status_dismissed)
        self.status_win.retry_requested.connect(self._on_retry_init)
        self.status_win.show()

        # Start init worker
        self._start_init_worker()

        return self.qt_app.exec()

    def _start_init_worker(self):
        if self.worker and self.worker.isRunning():
            return
        self.worker = InitWorker(self.data_dir, self.db)
        if self.status_win:
            self.worker.html_progress.connect(self.status_win.html_label.setText)
            self.worker.ini_progress.connect(self.status_win.ini_label.setText)
            self.worker.icon_progress.connect(self.status_win.icon_label.setText)
            self.worker.download_progress.connect(self.status_win.dl_label.setText)
        self.worker.finished.connect(self._on_init_done)
        self.worker.start()

    def _on_retry_init(self):
        self._start_init_worker()

    def _on_about_to_quit(self):
        if self.worker and self.worker.isRunning():
            self.worker.requestInterruption()
            self.worker.wait(2000)

    def _on_init_done(self, success: bool):
        self.db.reload()
        if self.status_win:
            if success:
                self.status_win.start_auto_close()
            else:
                self.status_win.show_failure()

    def _on_status_dismissed(self):
        self.status_win = None
        self._show_main()

    def _show_main(self):
        self.db.reload()
        self.hotkey_mgr = HotkeyManager(self.db, lambda: (False, 67, False), self.settings)
        self.main_win = MainWindow(
            self.data_dir, self.settings, self.db, self.hotkey_mgr
        )
        # Wire up the settings bridge properly now that main_win exists
        self.hotkey_mgr.get_settings = self.main_win.get_hotkey_settings
        self.main_win.show()
    
    def _check_for_updates_blocking(self):
        """Check GitHub for updates during startup before init window shown."""
        print(f"[updater] Starting update check (VERSION={VERSION}, frozen={getattr(sys, 'frozen', False)})")
        try:
            release = Updater.get_latest_release()
            if not release:
                print("[updater] No release info returned, skipping update check")
                return
            
            latest_version = release.get("tag_name", "")
            if not Updater.should_update(VERSION, latest_version):
                print("[updater] Already up to date")
                return
            
            print(f"[updater] Update available: {latest_version}")
            # Found an update - show dialog
            from PyQt6.QtWidgets import QMessageBox
            msg = QMessageBox()
            msg.setIcon(QMessageBox.Icon.Information)
            msg.setWindowTitle("Update Available")
            msg.setText(f"NumpadStrategems {latest_version} is available.")
            msg.setInformativeText("Would you like to update now?")
            msg.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            
            if msg.exec() == QMessageBox.StandardButton.Yes:
                asset = Updater.get_platform_asset(release)
                if asset:
                    print(f"[updater] Downloading: {asset['browser_download_url']}")
                    # Show progress dialog and pass a callback to the downloader
                    from PyQt6.QtWidgets import QProgressDialog
                    pd = QProgressDialog("Downloading update...", "Cancel", 0, 100)
                    pd.setWindowTitle("Updating")
                    pd.setWindowModality(Qt.WindowModality.ApplicationModal)
                    pd.setAutoClose(False)
                    pd.setMinimumDuration(0)
                    pd.setValue(0)

                    def progress_cb(downloaded, total):
                        if pd.wasCanceled():
                            return False
                        try:
                            if total and total > 0:
                                pct = int(downloaded * 100 / total)
                                pd.setMaximum(100)
                                pd.setValue(min(pct, 100))
                            else:
                                # Unknown size; show busy indicator
                                pd.setMaximum(0)
                        except Exception:
                            pass
                        QApplication.processEvents()
                        return True

                    try:
                        ok = Updater.download_and_replace(asset, latest_version, progress_callback=progress_cb)
                    finally:
                        pd.close()

                    if ok:
                        QMessageBox.information(
                            None,
                            "Update Complete",
                            f"Update to {latest_version} installed!\n\n"
                            "Please run the new binary to continue."
                        )
                        sys.exit(0)
                    else:
                        print("[updater] download_and_replace returned False")
                else:
                    print("[updater] No platform asset found")
                    QMessageBox.warning(None, "Update Failed", "Could not find binary for your platform.")
            else:
                print("[updater] User declined update")
        except Exception as e:
            import traceback
            print(f"[updater] Update check error: {e}")
            traceback.print_exc()


# ─── Entry point ────────────────────────────────────────────────────────────

def get_binary_hash() -> str:
    """Get SHA256 hash of the current executable/script."""
    try:
        exe_path = os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__)
        sha256 = hashlib.sha256()
        with open(exe_path, 'rb') as f:
            for chunk in iter(lambda: f.read(8192), b''):
                sha256.update(chunk)
        return sha256.hexdigest()
    except Exception as e:
        print(f"Failed to calculate binary hash: {e}")
        return ""

def cleanup_old_polkit_rules():
    """Remove old NumpadStrategems PolicyKit rules with different hashes."""
    rules_dir = Path("/etc/polkit-1/rules.d")
    if not rules_dir.exists():
        return
    
    current_hash = get_binary_hash()
    if not current_hash:
        return
    
    try:
        for rule_file in rules_dir.glob("99-numpadstrategems-*.rules"):
            # Extract hash from filename
            match = re.search(r'99-numpadstrategems-([a-f0-9]{8})\.rules', rule_file.name)
            if match:
                file_hash_prefix = match.group(1)
                if not current_hash.startswith(file_hash_prefix):
                    # Old rule, remove it
                    try:
                        subprocess.run(['pkexec', 'rm', str(rule_file)], 
                                     check=False, capture_output=True)
                        print(f"Cleaned up old PolicyKit rule: {rule_file.name}")
                    except Exception as e:
                        print(f"Failed to remove old rule {rule_file.name}: {e}")
    except Exception as e:
        print(f"Failed to cleanup old PolicyKit rules: {e}")

def setup_passwordless_elevation():
    """Create a PolicyKit rule to allow this binary to run without password."""
    binary_hash = get_binary_hash()
    if not binary_hash:
        return False
    
    # Use first 8 chars of hash for filename
    hash_prefix = binary_hash[:8]
    rule_file = f"/etc/polkit-1/rules.d/99-numpadstrategems-{hash_prefix}.rules"
    
    # Check if rule already exists
    if os.path.exists(rule_file):
        return True
    
    rule_content = f'''/* Allow NumpadStrategems (hash: {binary_hash}) to run without password */
polkit.addRule(function(action, subject) {{
    if (action.id == "org.freedesktop.policykit.exec" &&
        subject.isInGroup("wheel") || subject.isInGroup("sudo")) {{
        
        // Get the command being executed
        var program = action.lookup("program");
        if (!program) return polkit.Result.NOT_HANDLED;
        
        // Calculate hash of the program
        try {{
            var hash = GLib.compute_checksum_for_string(GLib.ChecksumType.SHA256, 
                       GLib.file_get_contents(program)[1], -1);
            
            // Allow if hash matches
            if (hash == "{binary_hash}") {{
                return polkit.Result.YES;
            }}
        }} catch(e) {{
            // Ignore errors
        }}
    }}
    return polkit.Result.NOT_HANDLED;
}});
'''
    
    # Create a temporary file with the rule
    import tempfile
    try:
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.rules') as f:
            f.write(rule_content)
            temp_file = f.name
        
        # Use pkexec to copy it to the system directory
        result = subprocess.run(
            ['pkexec', 'sh', '-c', 
             f'mkdir -p /etc/polkit-1/rules.d && cp {temp_file} {rule_file} && chmod 644 {rule_file}'],
            capture_output=True, text=True
        )
        
        os.unlink(temp_file)
        
        if result.returncode == 0:
            print(f"PolicyKit rule created: {rule_file}")
            # Reload PolicyKit
            subprocess.run(['pkexec', 'systemctl', 'restart', 'polkit'], 
                         check=False, capture_output=True)
            return True
        else:
            print(f"Failed to create PolicyKit rule: {result.stderr}")
            return False
            
    except Exception as e:
        print(f"Failed to setup passwordless elevation: {e}")
        return False

def ask_passwordless_setup():
    """Show dialog asking if user wants passwordless startup."""
    from PyQt6.QtWidgets import QMessageBox
    from PyQt6.QtCore import Qt
    
    msg = QMessageBox()
    msg.setIcon(QMessageBox.Icon.Question)
    msg.setWindowTitle("Enable Passwordless Startup?")
    msg.setText("NumpadStrategems needs elevated privileges to capture global hotkeys on Linux.")
    msg.setInformativeText(
        "Would you like to enable passwordless startup?\n\n"
        "This will create a PolicyKit rule that identifies this application by its "
        "binary hash (not path), so it works even if you move the binary.\n\n"
        "You'll need to enter your password once to set this up."
    )
    msg.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    msg.setDefaultButton(QMessageBox.StandardButton.Yes)
    
    return msg.exec() == QMessageBox.StandardButton.Yes

def check_and_elevate_if_needed():
    """On Linux, check if we need elevated privileges for evdev and relaunch with pkexec if needed."""
    if platform.system() != "Linux" or not HAS_EVDEV:
        return  # Not Linux or evdev not available
    
    # Check if we're already running as root
    if os.geteuid() == 0:
        return  # Already elevated
    
    # Check if we have permission to access input devices and uinput
    try:
        devices = evdev.list_devices()
        if not devices:
            return  # No devices to test
        
        has_accessible_dev = False
        for path in devices:
            try:
                test_dev = evdev.InputDevice(path)
                test_dev.close()
                has_accessible_dev = True
                break
            except PermissionError:
                continue
            except Exception:
                continue

        uinput_accessible = os.access("/dev/uinput", os.W_OK)

        if has_accessible_dev and uinput_accessible:
            return  # We have permissions, no need to elevate
    except (PermissionError, OSError):
        pass  # Need elevation
    
    # Check if pkexec is available
    if not shutil.which('pkexec'):
        # pkexec not available, app will show error later
        return
    
    # Check if this is the first elevation attempt (not a retry after setup)
    if '--skip-passwordless-prompt' not in sys.argv:
        # Initialize Qt for the dialog
        from PyQt6.QtWidgets import QApplication
        temp_app = QApplication.instance()
        if temp_app is None:
            temp_app = QApplication(sys.argv)
        
        # Ask if user wants passwordless setup
        if ask_passwordless_setup():
            # Clean up old rules first
            cleanup_old_polkit_rules()
            # Setup passwordless elevation
            if setup_passwordless_elevation():
                print("Passwordless elevation configured successfully!")
    
    # Relaunch with pkexec
    try:
        clean_args = [arg for arg in sys.argv[1:] if arg != '--skip-passwordless-prompt']
        if getattr(sys, 'frozen', False):
            args = [sys.executable, '--skip-passwordless-prompt'] + clean_args
        else:
            script_path = os.path.abspath(__file__)
            args = [sys.executable, script_path, '--skip-passwordless-prompt'] + clean_args
        
        # Use pkexec to relaunch with graphical password prompt
        os.execvp('pkexec', ['pkexec'] + args)
    except Exception as e:
        print(f"Failed to elevate privileges: {e}")
        # Continue anyway, will fall back to pynput or show error


def main():
    import signal
    check_and_elevate_if_needed()
    app = App()

    def _sig_handler(signum, frame):
        if hasattr(app, "main_win") and app.main_win:
            try:
                app.main_win.close()
            except Exception:
                pass
        sys.exit(0)

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _sig_handler)
        except Exception:
            pass

    sys.exit(app.run())


if __name__ == "__main__":
    main()
