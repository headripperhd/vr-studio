#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 headripperhd
"""VR Studio — convertit des vidéos VR en HEVC lisible par le Quest et gère un partage
Samba sur le réseau local.

Tout est local : rien ne sort sur internet. Les actions administrateur (smb.conf,
pare-feu, mot de passe Samba) ne se lancent que sur clic, via pkexec (fenêtre de
mot de passe du système).
"""
from __future__ import annotations

import getpass
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import (QObject, QProcess, QRunnable, QSettings, Qt,
                            QThreadPool, QTimer, Signal)
from PySide6.QtGui import QAction, QColor, QFont, QGuiApplication, QIcon
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                               QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMainWindow,
                               QMenu, QMessageBox, QProgressBar, QPushButton,
                               QScrollArea, QSizePolicy, QStackedWidget,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout,
                               QWidget)

APP = "VR Studio"
VERSION = "1.2"
HOME = Path.home()
USER = getpass.getuser()
HOST = socket.gethostname()
SMB_CONF = Path("/etc/samba/smb.conf")
UFW_RULES = Path("/etc/ufw/user.rules")
VIDEO_EXT = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v", ".ts"}


def _xdg_videos() -> Path:
    try:
        out = subprocess.run(["xdg-user-dir", "VIDEOS"], capture_output=True, text=True, timeout=3).stdout.strip()
        if out and Path(out) != HOME:
            return Path(out)
    except Exception:
        pass
    return HOME / "Videos"


DEFAULT_DEST = _xdg_videos() / "VR"

FORMATS = [  # (label, suffixe de nom de fichier reconnu par Skybox / Moon / DeoVR)
    ("180° côte à côte", "_180_LR"),
    ("180° haut / bas", "_180_TB"),
    ("360° mono", "_360"),
    ("360° côte à côte", "_360_LR"),
    ("360° haut / bas", "_360_TB"),
    ("Plat 3D côte à côte", "_3dh"),
    ("Plat 2D", ""),
]
TAG_RE = re.compile(r"(_(180|360)(_(LR|TB|SBS|OU))?|_3dh|_3dv|_LR|_TB|_SBS)$", re.I)

QUALITIES = [  # label, moyenne, max (Mb/s)
    ("Maximale · 40 Mb/s", 40, 55),
    ("Haute · 30 Mb/s", 30, 40),
    ("Équilibrée · 20 Mb/s", 20, 28),
    ("Légère · 12 Mb/s", 12, 18),
]
TARGETS = [  # label, largeur max
    ("Quest 2", 5760),
    ("Quest 3 / 3S / Pro", 8192),
    ("Aucune limite", 0),
]
ENCODERS = [("auto", "Automatique"), ("vaapi", "Carte graphique (VAAPI)"), ("x265", "Processeur (x265, lent)")]

C = dict(bg="#121419", card="#1b1e26", card2="#22262f", line="#2b303c",
         text="#e7e9ef", muted="#8d94a6", accent="#8aa4ff", accent2="#6f8cf5",
         ok="#5ad19a", warn="#f2c14e", bad="#f07a7a")

QSS = f"""
* {{ font-family: 'Noto Sans', 'Cantarell', 'Inter', sans-serif; color: {C['text']}; }}
QMainWindow, #root, QDialog {{ background: {C['bg']}; }}
QLabel#title {{ font-size: 20px; font-weight: 700; letter-spacing: .3px; }}
QLabel#subtitle {{ color: {C['muted']}; }}
QLabel#h2 {{ font-size: 14px; font-weight: 600; }}
QLabel#muted {{ color: {C['muted']}; }}
QLabel#small {{ color: {C['muted']}; font-size: 11px; }}
QFrame#card {{ background: {C['card']}; border: 1px solid {C['line']}; border-radius: 14px; }}
QFrame#row {{ background: {C['card2']}; border: 1px solid {C['line']}; border-radius: 12px; }}
QFrame#drop {{ background: {C['card']}; border: 1.5px dashed {C['line']}; border-radius: 14px; }}
QFrame#drop[hover="true"] {{ border-color: {C['accent']}; background: #1e2230; }}
QFrame#seg {{ background: {C['card']}; border: 1px solid {C['line']}; border-radius: 12px; }}
QFrame#banner {{ background: #2a2414; border: 1px solid #5a4a1c; border-radius: 12px; }}
QPushButton {{ background: {C['card2']}; border: 1px solid {C['line']}; border-radius: 10px;
               padding: 8px 14px; font-weight: 500; }}
QPushButton:hover {{ border-color: {C['accent']}; }}
QPushButton:disabled {{ color: #5b6172; border-color: {C['line']}; }}
QPushButton#primary {{ background: {C['accent2']}; border-color: {C['accent2']}; color: white; font-weight: 600; }}
QPushButton#primary:hover {{ background: {C['accent']}; }}
QPushButton#primary:disabled {{ background: #3a4260; border-color: #3a4260; color: #9aa3c0; }}
QPushButton#danger {{ color: {C['bad']}; }}
QPushButton#ghost {{ background: transparent; border: none; color: {C['muted']}; padding: 4px 8px; }}
QPushButton#ghost:hover {{ color: {C['text']}; }}
QPushButton#tab {{ background: transparent; border: none; border-radius: 9px; padding: 7px 18px; color: {C['muted']}; }}
QPushButton#tab:checked {{ background: {C['card2']}; color: {C['text']}; font-weight: 600; }}
QComboBox, QLineEdit {{ background: {C['card2']}; border: 1px solid {C['line']}; border-radius: 9px; padding: 6px 10px; }}
QComboBox:hover, QLineEdit:focus {{ border-color: {C['accent']}; }}
QComboBox::drop-down {{ border: none; width: 18px; }}
QComboBox QAbstractItemView {{ background: {C['card2']}; border: 1px solid {C['line']};
               selection-background-color: {C['accent2']}; outline: none; }}
QProgressBar {{ background: {C['line']}; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }}
QProgressBar::chunk {{ background: {C['accent']}; border-radius: 3px; }}
QProgressBar[state="done"]::chunk {{ background: {C['ok']}; }}
QProgressBar[state="error"]::chunk {{ background: {C['bad']}; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {C['line']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QTreeWidget {{ background: transparent; border: none; outline: none; }}
QTreeWidget::item {{ padding: 7px 4px; border-bottom: 1px solid {C['line']}; }}
QTreeWidget::item:selected {{ background: #262c3d; color: {C['text']}; }}
QHeaderView {{ background: transparent; border: none; }}
QHeaderView::section {{ background: transparent; color: {C['muted']}; border: none;
               border-bottom: 1px solid {C['line']}; padding: 6px 4px; font-weight: 600; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid {C['line']}; background: {C['card2']}; }}
QCheckBox::indicator:checked {{ background: {C['accent2']}; border-color: {C['accent2']}; }}
QMenu {{ background: {C['card2']}; border: 1px solid {C['line']}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {C['accent2']}; }}
QToolTip {{ background: {C['card2']}; color: {C['text']}; border: 1px solid {C['line']}; }}
"""


# ---------------------------------------------------------------- système
def run(cmd: list[str], timeout: float = 10) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(cmd, 127, "", str(e))


def distro() -> tuple[str, str]:
    """(id, famille) depuis /etc/os-release, ex. ('cachyos', 'arch')."""
    d = {}
    try:
        for line in Path("/etc/os-release").read_text().splitlines():
            k, _, v = line.partition("=")
            d[k] = v.strip().strip('"')
    except OSError:
        pass
    ident = d.get("ID", "linux")
    like = (d.get("ID_LIKE", "") + " " + ident).split()
    for fam in ("arch", "debian", "ubuntu", "fedora", "rhel", "suse", "opensuse"):
        if fam in like:
            return ident, {"ubuntu": "debian", "rhel": "fedora", "opensuse": "suse"}.get(fam, fam)
    return ident, ident


def install_cmd(*pkgs_by_family: dict) -> str:
    fam = distro()[1]
    pkgs = [p.get(fam) or p.get("*") for p in pkgs_by_family]
    pkgs = [p for p in pkgs if p]
    tool = {"arch": "sudo pacman -S --needed", "debian": "sudo apt install",
            "fedora": "sudo dnf install", "suse": "sudo zypper install"}.get(fam, "sudo <gestionnaire> install")
    return f"{tool} {' '.join(pkgs)}"


SAMBA_PKG = {"*": "samba"}
FFMPEG_PKG = {"*": "ffmpeg"}
VAAPI_PKG = {"arch": "libva-mesa-driver", "debian": "mesa-va-drivers", "fedora": "mesa-va-drivers-freeworld",
             "suse": "libva-mesa-driver"}


def lan_info() -> tuple[str, str]:
    """(IP locale, réseau CIDR) de l'interface qui porte la route par défaut."""
    ip = "?"
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 9))  # UDP connect : aucun paquet n'est envoyé
            ip = s.getsockname()[0]
    except OSError:
        pass
    r = run(["ip", "-j", "-4", "addr"])
    try:
        for iface in json.loads(r.stdout or "[]"):
            for a in iface.get("addr_info", []):
                if a.get("local") == ip:
                    return ip, str(ipaddress.ip_interface(f"{ip}/{a['prefixlen']}").network)
    except (ValueError, KeyError):
        pass
    if ip != "?":
        return ip, str(ipaddress.ip_interface(f"{ip}/24").network)
    return ip, ""


def is_private_net(cidr: str) -> bool:
    try:
        n = ipaddress.ip_network(cidr, strict=False)
        return n.is_private and n.prefixlen >= 8 and not n.is_loopback
    except ValueError:
        return False


def render_nodes() -> list[str]:
    return sorted(str(p) for p in Path("/dev/dri").glob("renderD*")) if Path("/dev/dri").is_dir() else []


def smb_service() -> str | None:
    r = run(["systemctl", "list-unit-files", "smb.service", "smbd.service", "--no-legend"])
    names = [l.split()[0] for l in r.stdout.splitlines() if l.strip()]
    for n in ("smb.service", "smbd.service"):
        if n in names:
            return n.removesuffix(".service")
    return None


def samba_installed() -> bool:
    return bool(shutil.which("testparm") and (shutil.which("smbd") or Path("/usr/sbin/smbd").exists()))


def firewall_kind() -> str | None:
    if run(["systemctl", "is-active", "--quiet", "firewalld"]).returncode == 0:
        return "firewalld"
    if shutil.which("ufw") or Path("/usr/sbin/ufw").exists():
        # ENABLED=yes dans ufw.conf est la seule source fiable : le service systemd ufw
        # reste « active » même quand le pare-feu est désactivé.
        try:
            if re.search(r"^ENABLED=yes", Path("/etc/ufw/ufw.conf").read_text(), re.M):
                return "ufw"
        except OSError:
            pass
    return None


def firewall_open(lan: str) -> bool | None:
    """True/False si on peut le savoir sans root, None sinon."""
    kind = firewall_kind()
    if kind is None:
        return True  # pas de pare-feu actif : rien ne bloque
    if kind == "ufw":
        try:
            txt = UFW_RULES.read_text()
        except OSError:
            return None
        return bool(re.search(r"^### tuple ### allow tcp 445 \S+ any " + re.escape(lan) + " in", txt, re.M))
    r = run(["firewall-cmd", "--permanent", "--list-rich-rules"])
    if r.returncode != 0:
        return None
    return f'source address="{lan}"' in r.stdout and 'port="445"' in r.stdout


_ENC_CACHE: dict[str, bool] = {}


def vaapi_works(node: str) -> bool:
    if node in _ENC_CACHE:
        return _ENC_CACHE[node]
    ok = False
    if node and Path(node).exists() and shutil.which("ffmpeg"):
        r = run(["ffmpeg", "-v", "error", "-nostdin", "-init_hw_device", f"vaapi=va:{node}", "-filter_hw_device", "va",
                 "-f", "lavfi", "-i", "color=c=gray:s=1280x720:r=30", "-frames:v", "5",
                 "-vf", "format=nv12,hwupload", "-c:v", "hevc_vaapi", "-f", "null", "-"], timeout=20)
        ok = r.returncode == 0
    _ENC_CACHE[node] = ok
    return ok


# ---------------------------------------------------------------- réglages
class Cfg:
    def __init__(self):
        self.s = QSettings("vr-studio", "vr-studio")

    def _get(self, k, d):
        v = self.s.value(k, d)
        return d if v in (None, "") else v

    def set(self, k, v):
        self.s.setValue(k, v)

    @property
    def dest(self) -> Path:
        return Path(self._get("dest", str(DEFAULT_DEST)))

    @property
    def src_dir(self) -> Path:
        return Path(self._get("src_dir", str(_xdg_videos())))

    @property
    def share_dir(self) -> Path:
        return Path(self._get("share_dir", str(self.dest)))

    @property
    def share_name(self) -> str:
        return str(self._get("share_name", "VR"))

    @property
    def lan(self) -> str:
        return str(self._get("lan", "")) or lan_info()[1]

    @property
    def render_node(self) -> str:
        n = str(self._get("render_node", ""))
        nodes = render_nodes()
        return n if n in nodes else (nodes[0] if nodes else "")

    @property
    def encoder(self) -> str:
        return str(self._get("encoder", "auto"))

    @property
    def target(self) -> int:
        return int(self._get("target", 0))

    @property
    def max_width(self) -> int:
        return TARGETS[min(self.target, len(TARGETS) - 1)][1]

    def effective_encoder(self) -> str:
        if self.encoder == "x265":
            return "x265"
        if self.encoder == "vaapi":
            return "vaapi"
        return "vaapi" if vaapi_works(self.render_node) else "x265"


# ---------------------------------------------------------------- utilitaires
def human_size(n: float) -> str:
    for unit in ("o", "Ko", "Mo", "Go", "To"):
        if n < 1024 or unit == "To":
            return f"{n:.1f} {unit}" if unit not in ("o", "Ko") else f"{n:.0f} {unit}"
        n /= 1024
    return ""


def human_time(s: float) -> str:
    s = int(max(0, s))
    h, r = divmod(s, 3600)
    m, s = divmod(r, 60)
    return f"{h} h {m:02d}" if h else f"{m} min {s:02d}" if m else f"{s} s"


def probe(path: Path) -> dict:
    r = run(["ffprobe", "-v", "error", "-show_entries",
             "stream=codec_type,codec_name,width,height,r_frame_rate,pix_fmt:format=duration,bit_rate",
             "-of", "json", str(path)], timeout=20)
    try:
        d = json.loads(r.stdout or "{}")
    except ValueError:
        return {}
    info: dict = {"duration": float(d.get("format", {}).get("duration") or 0),
                  "bitrate": int(d.get("format", {}).get("bit_rate") or 0)}
    for s in d.get("streams", []):
        if s.get("codec_type") == "video" and "vcodec" not in info:
            num, _, den = (s.get("r_frame_rate") or "0/1").partition("/")
            try:
                fps = round(float(num) / float(den or 1), 2)
            except (ValueError, ZeroDivisionError):
                fps = 0
            info.update(vcodec=s.get("codec_name", "?"), width=int(s.get("width") or 0),
                        height=int(s.get("height") or 0), pix_fmt=s.get("pix_fmt", ""), fps=fps)
        elif s.get("codec_type") == "audio" and "acodec" not in info:
            info["acodec"] = s.get("codec_name", "?")
    return info


def describe(info: dict) -> str:
    if not info.get("vcodec"):
        return "lecture des infos…"
    fps = info.get("fps") or 0
    parts = [info["vcodec"].upper(), f"{info['width']}×{info['height']}", f"{fps:g} i/s" if fps else "",
             human_time(info.get("duration", 0)), f"{info['bitrate'] / 1e6:.0f} Mb/s" if info.get("bitrate") else ""]
    return "  ·  ".join(p for p in parts if p)


def guess_format(name: str, info: dict) -> int:
    n = name.lower()
    for tag, idx in [("_180_tb", 1), ("_180_ou", 1), ("_360_lr", 3), ("_360_sbs", 3), ("_360_tb", 4),
                     ("_360_ou", 4), ("_360", 2), ("_3dh", 5), ("_180", 0), ("_lr", 0), ("_sbs", 0)]:
        if tag in n:
            return idx
    w, h = info.get("width", 0), info.get("height", 0)
    if w and h:
        r = w / h
        if 1.9 <= r <= 2.1:
            return 0
        if 0.95 <= r <= 1.05:
            return 1
        if r > 3.2:
            return 5
        return 6
    return 0


def scaled_height(info: dict, max_w: int) -> int:
    return round(info["height"] * max_w / info["width"] / 2) * 2


def trash(path: Path) -> bool:
    if shutil.which("gio"):
        return run(["gio", "trash", str(path)]).returncode == 0
    if shutil.which("kioclient"):
        return run(["kioclient", "move", str(path), "trash:/"]).returncode == 0
    return False


def open_path(path: Path):
    subprocess.Popen(["xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class _Emitter(QObject):
    done = Signal(object, dict)


def verify_video(path: Path, duration: float) -> int:
    """Décode quelques secondes à plusieurs endroits ; renvoie le nombre d'erreurs du décodeur."""
    errs = 0
    points = sorted({0.0, *(duration * k for k in (0.25, 0.5, 0.75))}) if duration > 8 else [0.0]
    for t in points:
        r = run(["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{max(0.0, t - 0):.1f}", "-t", "3",
                 "-i", str(path), "-map", "0:v:0", "-f", "null", "-"], timeout=120)
        errs += len([l for l in r.stderr.splitlines() if l.strip()]) + (1 if r.returncode else 0)
    return errs


class VerifyJob(QRunnable):
    def __init__(self, key, path: Path, duration: float, emitter: _Emitter):
        super().__init__()
        self.key, self.path, self.duration, self.emitter = key, path, duration, emitter

    def run(self):
        n = verify_video(self.path, self.duration)
        try:
            self.emitter.done.emit(self.key, {"errors": n})
        except RuntimeError:
            pass


class ProbeJob(QRunnable):
    def __init__(self, key, path: Path, emitter: _Emitter):
        super().__init__()
        self.key, self.path, self.emitter = key, path, emitter

    def run(self):
        info = probe(self.path)
        try:
            self.emitter.done.emit(self.key, info)
        except RuntimeError:
            pass  # la fenêtre a été fermée pendant la lecture des infos


def section_title(text: str) -> QLabel:
    l = QLabel(text)
    l.setObjectName("h2")
    return l


def muted(text: str, small: bool = False) -> QLabel:
    l = QLabel(text)
    l.setObjectName("small" if small else "muted")
    l.setWordWrap(True)
    return l


# ---------------------------------------------------------------- conversion
@dataclass
class Job:
    src: Path
    info: dict = field(default_factory=dict)
    fmt: int = 0
    state: str = "waiting"   # waiting | running | done | error | skipped | cancelled
    out: Path | None = None
    fallback: bool = False


class JobRow(QFrame):
    removed = Signal(object)

    def __init__(self, job: Job, cfg: Cfg):
        super().__init__()
        self.job, self.cfg = job, cfg
        self.setObjectName("row")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 10, 10)
        lay.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(10)
        self.name = QLabel()
        self.name.setObjectName("h2")
        self.name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.name.setToolTip(str(job.src))
        self.fmt = QComboBox()
        for label, _ in FORMATS:
            self.fmt.addItem(label)
        self.fmt.setToolTip("Format VR — ajouté au nom du fichier pour que le lecteur le reconnaisse")
        self.fmt.currentIndexChanged.connect(lambda i: setattr(self.job, "fmt", i))
        self.status = QLabel("En attente")
        self.status.setObjectName("muted")
        self.status.setMinimumWidth(150)
        self.status.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.rm = QPushButton("✕")
        self.rm.setObjectName("ghost")
        self.rm.setToolTip("Retirer de la liste")
        self.rm.clicked.connect(lambda: self.removed.emit(self))
        top.addWidget(self.name, 1)
        top.addWidget(self.fmt)
        top.addWidget(self.status)
        top.addWidget(self.rm)
        self.meta = muted("lecture des infos…", small=True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        lay.addLayout(top)
        lay.addWidget(self.meta)
        lay.addWidget(self.bar)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        fm = self.name.fontMetrics()
        self.name.setText(fm.elidedText(self.job.src.name, Qt.ElideMiddle, max(80, self.name.width())))

    def set_info(self, info: dict):
        self.job.info = info
        self.job.fmt = guess_format(self.job.src.name, info)
        self.fmt.setCurrentIndex(self.job.fmt)
        self.update_meta()

    def update_meta(self):
        info = self.job.info
        if not info.get("vcodec"):
            self.meta.setText("Fichier illisible" if info is not None and self.job.state == "error" else "lecture des infos…")
            return
        text = describe(info)
        mw = self.cfg.max_width
        if mw and info.get("width", 0) > mw:
            text += f"   →  réduit à {mw}×{scaled_height(info, mw)} ({TARGETS[self.cfg.target][0]})"
        self.meta.setText(text)

    def set_state(self, state: str, text: str = "", progress: float | None = None):
        self.job.state = state
        if text:
            self.status.setText(text)
        colors = {"done": C["ok"], "error": C["bad"], "running": C["accent"], "skipped": C["warn"]}
        self.status.setStyleSheet(f"color: {colors.get(state, C['muted'])};")
        if progress is not None:
            self.bar.setValue(int(progress * 1000))
        self.bar.setProperty("state", state)
        self.bar.style().unpolish(self.bar)
        self.bar.style().polish(self.bar)
        self.fmt.setEnabled(state in ("waiting", "error", "cancelled", "skipped"))
        self.rm.setEnabled(state != "running")


class DropZone(QFrame):
    files = Signal(list)

    def __init__(self, cfg: Cfg):
        super().__init__()
        self.cfg = cfg
        self.setObjectName("drop")
        self.setAcceptDrops(True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(20, 16, 16, 16)
        txt = QVBoxLayout()
        txt.addWidget(section_title("Glisse tes vidéos ici"))
        txt.addWidget(muted("Fichiers ou dossiers · AV1, H.264, HEVC… → HEVC lisible par le casque"))
        self.browse = QPushButton("Parcourir…")
        self.browse.clicked.connect(self._pick)
        lay.addLayout(txt, 1)
        lay.addWidget(self.browse)

    def _pick(self):
        start = self.cfg.src_dir if self.cfg.src_dir.is_dir() else HOME
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Choisir des vidéos", str(start),
            "Vidéos (" + " ".join(f"*{e}" for e in sorted(VIDEO_EXT)) + ")")
        if paths:
            self.cfg.set("src_dir", str(Path(paths[0]).parent))
            self.files.emit([Path(p) for p in paths])

    def _hover(self, on: bool):
        self.setProperty("hover", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._hover(True)

    def dragLeaveEvent(self, e):
        self._hover(False)

    def dropEvent(self, e):
        self._hover(False)
        out = []
        for u in e.mimeData().urls():
            p = Path(u.toLocalFile())
            if p.is_dir():
                out += sorted(x for x in p.iterdir() if x.suffix.lower() in VIDEO_EXT)
            elif p.suffix.lower() in VIDEO_EXT:
                out.append(p)
        if out:
            self.files.emit(out)


class ConvertPage(QWidget):
    def __init__(self, cfg: Cfg):
        super().__init__()
        self.cfg = cfg
        self.rows: list[JobRow] = []
        self.proc: QProcess | None = None
        self.current: JobRow | None = None
        self.stopping = False
        self._err = b""
        self.pool = QThreadPool.globalInstance()
        self.emitter = _Emitter()
        self.emitter.done.connect(self._probed)
        self.verifier = _Emitter()
        self.verifier.done.connect(self._verified)
        self._verifying: tuple | None = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)

        self.banner = QFrame()
        self.banner.setObjectName("banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(14, 10, 14, 10)
        self.banner_lbl = QLabel()
        self.banner_lbl.setWordWrap(True)
        self.banner_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        bl.addWidget(self.banner_lbl)
        lay.addWidget(self.banner)

        self.drop = DropZone(cfg)
        self.drop.files.connect(self.add_files)
        lay.addWidget(self.drop)

        opts = QFrame()
        opts.setObjectName("card")
        ol = QHBoxLayout(opts)
        ol.setContentsMargins(16, 12, 16, 12)
        ol.setSpacing(12)
        ol.addWidget(muted("Qualité"))
        self.quality = QComboBox()
        for label, *_ in QUALITIES:
            self.quality.addItem(label)
        self.quality.setCurrentIndex(int(cfg._get("quality", 1)))
        self.quality.setToolTip("Débit moyen visé. Une source AV1 à ~8 Mb/s ≈ HEVC 25–30 Mb/s à l'œil.")
        self.quality.currentIndexChanged.connect(lambda i: cfg.set("quality", i))
        ol.addWidget(self.quality)
        ol.addSpacing(10)
        ol.addWidget(muted("Destination"))
        self.dest_btn = QPushButton()
        self.dest_btn.setToolTip("Dossier de sortie (idéalement le dossier partagé)")
        self.dest_btn.clicked.connect(self._pick_dest)
        ol.addWidget(self.dest_btn, 1)
        lay.addWidget(opts)

        head = QHBoxLayout()
        self.count = muted("File d'attente vide")
        clear = QPushButton("Vider les terminées")
        clear.setObjectName("ghost")
        clear.clicked.connect(self._clear_done)
        head.addWidget(self.count, 1)
        head.addWidget(clear)
        lay.addLayout(head)

        self.list_host = QWidget()
        self.list_lay = QVBoxLayout(self.list_host)
        self.list_lay.setContentsMargins(0, 0, 4, 0)
        self.list_lay.setSpacing(8)
        self.empty = muted("Ajoute des vidéos pour commencer.")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setMinimumHeight(120)
        self.list_lay.addWidget(self.empty)
        self.list_lay.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.list_host)
        lay.addWidget(scroll, 1)

        foot = QHBoxLayout()
        self.summary = muted("")
        self.stop_btn = QPushButton("Arrêter")
        self.stop_btn.setObjectName("danger")
        self.stop_btn.clicked.connect(self.stop)
        self.start_btn = QPushButton("Convertir")
        self.start_btn.setObjectName("primary")
        self.start_btn.setMinimumWidth(140)
        self.start_btn.clicked.connect(self.start)
        foot.addWidget(self.summary, 1)
        foot.addWidget(self.stop_btn)
        foot.addWidget(self.start_btn)
        lay.addLayout(foot)
        self.reload_settings()

    def reload_settings(self):
        self.dest_btn.setText(str(self.cfg.dest).replace(str(HOME), "~"))
        missing = [t for t in ("ffmpeg", "ffprobe") if not shutil.which(t)]
        if missing:
            self.banner_lbl.setText(f"<b>ffmpeg n'est pas installé.</b> Installe-le puis relance l'app :<br>"
                                    f"<code>{install_cmd(FFMPEG_PKG)}</code>")
            self.banner.show()
        else:
            self.banner.hide()
        for r in self.rows:
            r.update_meta()
        self._refresh()

    def _pick_dest(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier de sortie", str(self.cfg.dest))
        if d:
            self.cfg.set("dest", d)
            self.reload_settings()

    def add_files(self, paths: list[Path]):
        known = {r.job.src.resolve() for r in self.rows}
        for p in paths:
            if p.resolve() in known or p.name.endswith(".part.mp4"):
                continue
            row = JobRow(Job(src=p), self.cfg)
            row.removed.connect(self._remove)
            self.rows.append(row)
            self.list_lay.insertWidget(self.list_lay.count() - 1, row)
            self.pool.start(ProbeJob(row, p, self.emitter))
        self._refresh()

    def _probed(self, row, info):
        if row in self.rows:
            if not info.get("vcodec"):
                row.set_state("error", "Illisible")
            row.set_info(info)
            self._refresh()

    def _remove(self, row: JobRow):
        if row.job.state == "running":
            return
        self.rows.remove(row)
        row.deleteLater()
        self._refresh()

    def _clear_done(self):
        for r in [r for r in self.rows if r.job.state in ("done", "skipped")]:
            self._remove(r)

    def _pending(self):
        return [r for r in self.rows if r.job.state in ("waiting", "cancelled", "error") and r.job.info.get("vcodec")]

    def _refresh(self):
        self.empty.setVisible(not self.rows)
        waiting = self._pending()
        done = sum(r.job.state == "done" for r in self.rows)
        n = len(self.rows)
        self.count.setText(f"{n} vidéo{'s' if n > 1 else ''} · {done} terminée{'s' if done > 1 else ''}"
                           if n else "File d'attente vide")
        running = self.busy()
        self.start_btn.setEnabled(bool(waiting) and not running and bool(shutil.which("ffmpeg")))
        self.stop_btn.setVisible(running)
        if running:
            enc = "carte graphique" if self.cfg.effective_encoder() == "vaapi" else "processeur"
            self.summary.setText(f"Conversion en cours ({enc})… garde l'app ouverte.")
        else:
            total = sum(r.job.info.get("duration", 0) for r in waiting)
            self.summary.setText(f"À convertir : {len(waiting)} · {human_time(total)} de vidéo" if waiting else "")

    def start(self):
        self.stopping = False
        try:
            self.cfg.dest.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            QMessageBox.warning(self, APP, f"Impossible de créer le dossier de sortie :\n{e}")
            return
        self.summary.setText("Vérification de l'encodeur…")
        QApplication.processEvents()
        self._next()

    def stop(self):
        self.stopping = True
        if self.proc:
            self.proc.kill()

    def _out_path(self, job: Job) -> Path:
        base = TAG_RE.sub("", job.src.stem) + FORMATS[job.fmt][1]
        out = self.cfg.dest / f"{base}.mp4"
        if out.resolve() == job.src.resolve():
            out = out.with_name(out.stem + "_hevc.mp4")
        return out

    def _args(self, job: Job, part: Path, encoder: str) -> list[str]:
        _, avg, mx = QUALITIES[self.quality.currentIndex()]
        info, mw = job.info, self.cfg.max_width
        scale = mw and info.get("width", 0) > mw
        h = scaled_height(info, mw) if scale else 0
        audio = ["-c:a", "copy"] if info.get("acodec") in ("aac", "mp3") else ["-c:a", "aac", "-b:a", "192k"]
        rate = ["-b:v", f"{avg}M", "-maxrate", f"{mx}M", "-bufsize", f"{mx * 2}M"]
        # Pas de « -tag:v hvc1 » : avec hevc_vaapi (Mesa) il produit un flux HEVC corrompu (image verte).
        common_tail = ["-g", "120", *audio, "-map_metadata", "0",
                       "-movflags", "+faststart", "-progress", "pipe:1", "-nostats", str(part)]
        if encoder == "vaapi":
            node = self.cfg.render_node
            vf = "format=nv12|p010|vaapi,hwupload,scale_vaapi=" + (f"w={mw}:h={h}:" if scale else "") + "format=nv12"
            return ["-v", "error", "-nostdin", "-y",
                    "-init_hw_device", f"vaapi=va:{node}", "-filter_hw_device", "va",
                    "-hwaccel", "vaapi", "-hwaccel_device", "va", "-hwaccel_output_format", "vaapi",
                    "-i", str(job.src), "-map", "0:v:0", "-map", "0:a:0?",
                    "-vf", vf, "-c:v", "hevc_vaapi", "-profile:v", "main", "-rc_mode", "VBR", *rate, *common_tail]
        vf = (f"scale={mw}:{h}," if scale else "") + "format=yuv420p"
        return ["-v", "error", "-nostdin", "-y", "-i", str(job.src), "-map", "0:v:0", "-map", "0:a:0?",
                "-vf", vf, "-c:v", "libx265", "-preset", "fast", "-x265-params", "log-level=error",
                "-profile:v", "main", *rate, *common_tail]

    def _next(self):
        row = next((r for r in self._pending()), None)
        if row is None or self.stopping:
            self.proc = None
            self.current = None
            self._refresh()
            if row is None and any(r.job.state == "done" for r in self.rows):
                self.summary.setText("Terminé ✓  Les fichiers sont dans " + str(self.cfg.dest).replace(str(HOME), "~"))
            return
        job = row.job
        out = self._out_path(job)
        job.out = out
        if out.exists():
            row.set_state("skipped", "Existe déjà", 1)
            QTimer.singleShot(0, self._next)
            return
        part = out.with_name(out.stem + ".part.mp4")
        if part.exists():
            row.set_state("skipped", "Déjà en cours ailleurs", 0)
            QTimer.singleShot(0, self._next)
            return
        encoder = "x265" if job.fallback else self.cfg.effective_encoder()
        self.current = row
        self._err = b""
        self.proc = QProcess(self)
        self.proc.setProgram("ffmpeg")
        self.proc.setArguments(self._args(job, part, encoder))
        self.proc.readyReadStandardOutput.connect(self._progress)
        self.proc.readyReadStandardError.connect(self._stderr)
        self.proc.finished.connect(lambda code, _st, r=row, p=part, o=out, e=encoder: self._finished(r, p, o, code, e))
        row.set_state("running", "Démarrage…", 0)
        self.proc.start()
        self._refresh()

    def _stderr(self):
        if self.proc:
            self._err = (self._err + bytes(self.proc.readAllStandardError()))[-2000:]

    def _progress(self):
        row = self.current
        if not row or not self.proc:
            return
        data = bytes(self.proc.readAllStandardOutput()).decode(errors="ignore")
        kv = dict(l.split("=", 1) for l in data.splitlines() if "=" in l)
        dur = row.job.info.get("duration") or 0
        try:
            t = int(kv.get("out_time_us", "0")) / 1e6
        except ValueError:
            t = 0
        try:
            spd = float((kv.get("speed") or "").rstrip("x").strip())
        except ValueError:
            spd = 0
        if dur and t:
            frac = min(1.0, t / dur)
            text = f"{frac * 100:.0f} %"
            if spd:
                text += f"  ·  {spd:.1f}×  ·  reste {human_time((dur - t) / spd)}"
            row.set_state("running", text, frac)

    def _finished(self, row: JobRow, part: Path, out: Path, code: int, encoder: str):
        self.proc = None
        if self.stopping or code != 0:
            part.unlink(missing_ok=True)
            if self.stopping:
                row.set_state("cancelled", "Arrêtée", 0)
            elif encoder == "vaapi" and not row.job.fallback:
                # la carte graphique a refusé (ex. trop grand pour son encodeur) → on réessaie au processeur
                row.job.fallback = True
                row.set_state("waiting", "Nouvel essai au processeur…", 0)
            else:
                msg = self._err.decode(errors="ignore").strip().splitlines()
                row.set_state("error", "Erreur", 0)
                row.setToolTip(msg[-1] if msg else "ffmpeg a échoué")
        else:
            # vérifie que le fichier se décode vraiment avant de le déclarer terminé
            self._verifying = (row, part, out, encoder)
            row.set_state("running", "Vérification…", 1)
            self.pool.start(VerifyJob(row, part, row.job.info.get("duration", 0), self.verifier))
            self._refresh()
            return
        QTimer.singleShot(0, self._next)

    def _verified(self, row, result):
        if not self._verifying or self._verifying[0] is not row:
            return
        _, part, out, encoder = self._verifying
        self._verifying = None
        if self.stopping:
            part.unlink(missing_ok=True)
            row.set_state("cancelled", "Arrêtée", 0)
        elif result.get("errors", 1) == 0:
            part.rename(out)
            note = " (processeur)" if encoder == "x265" else ""
            row.set_state("done", f"Terminée ✓ · {human_size(out.stat().st_size)}{note}", 1)
            row.setToolTip(str(out))
        else:
            part.unlink(missing_ok=True)
            if encoder == "vaapi" and not row.job.fallback:
                row.job.fallback = True
                row.set_state("waiting", "Fichier abîmé → nouvel essai au processeur…", 0)
            else:
                row.set_state("error", "Fichier abîmé", 0)
                row.setToolTip("La vidéo convertie ne se décode pas correctement ; rien n'a été gardé.")
        QTimer.singleShot(0, self._next)

    def busy(self) -> bool:
        return self.proc is not None or self._verifying is not None


# ---------------------------------------------------------------- partage Samba
DEFAULT_GLOBAL = """[global]
   workgroup = WORKGROUP
   server string = %h
   security = user
   map to guest = never
   server min protocol = SMB2
"""

# Lancé par pkexec. Arguments : action, fichier smb.conf préparé, réseau local, service Samba.
ROOT_SCRIPT = r"""
set -eu
action="$1"; conf="$2"; lan="$3"; svc="$4"
testparm -s "$conf" >/dev/null 2>&1 || { echo "configuration Samba invalide, rien n'a été changé" >&2; exit 3; }
mkdir -p /etc/samba
if [ -f /etc/samba/smb.conf ]; then
  cp -a /etc/samba/smb.conf "/etc/samba/smb.conf.bak-vrstudio-$(date +%Y%m%d-%H%M%S)"
fi
install -m 644 -o root -g root "$conf" /etc/samba/smb.conf
if [ "$action" = enable ]; then
  systemctl enable --now "$svc" >/dev/null 2>&1 || true
  systemctl reload "$svc" 2>/dev/null || systemctl restart "$svc"
else
  systemctl reload "$svc" 2>/dev/null || true
fi
fw=none
if systemctl is-active --quiet firewalld 2>/dev/null; then fw=firewalld
elif command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q "Status: active"; then fw=ufw; fi
rule="rule family=\"ipv4\" source address=\"$lan\" port port=\"445\" protocol=\"tcp\" accept"
if [ "$action" = enable ]; then
  case $fw in
    ufw) ufw allow proto tcp from "$lan" to any port 445 comment 'VR Studio SMB (LAN)' >/dev/null ;;
    firewalld) firewall-cmd -q --permanent --add-rich-rule="$rule" && firewall-cmd -q --reload ;;
  esac
else
  case $fw in
    ufw) ufw delete allow proto tcp from "$lan" to any port 445 >/dev/null 2>&1 || true ;;
    firewalld) firewall-cmd -q --permanent --remove-rich-rule="$rule" 2>/dev/null || true; firewall-cmd -q --reload ;;
  esac
fi
echo "ok $fw"
"""


def read_conf() -> str:
    try:
        return SMB_CONF.read_text()
    except OSError:
        return ""


def split_share(conf: str, name: str) -> tuple[str, dict | None]:
    """(conf sans la section [name], section analysée ou None)."""
    out, section, cur = [], None, None
    for line in conf.splitlines(keepends=True):
        m = re.match(r"\s*\[([^\]]+)\]", line)
        if m:
            cur = m.group(1).strip()
            if cur.lower() == name.lower():
                section = {}
                continue
        if cur and cur.lower() == name.lower():
            kv = re.match(r"\s*([^#;=][^=]*?)\s*=\s*(.*?)\s*$", line)
            if kv and section is not None:
                section[kv.group(1).lower()] = kv.group(2)
            continue
        out.append(line)
    return "".join(out), section


def other_shares(conf: str, name: str) -> list[str]:
    skip = {"global", "homes", "printers", "print$", name.lower()}
    return [s for s in re.findall(r"^\s*\[([^\]]+)\]", conf, re.M) if s.strip().lower() not in skip]


def truthy(v: str | None, default=True) -> bool:
    return default if v is None else v.strip().lower() in ("yes", "true", "1")


class Pill(QLabel):
    def set(self, ok: bool | None, text: str):
        color = C["ok"] if ok else (C["muted"] if ok is None else C["warn"])
        self.setText(f"●  {text}")
        self.setStyleSheet(f"color: {color}; font-weight: 600;")


class PasswordDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Mot de passe Samba")
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(10)
        lay.addWidget(section_title(f"Mot de passe Samba pour « {USER} »"))
        lay.addWidget(muted("C'est celui que tu taperas dans le casque. Il est séparé du mot de passe de ta session "
                            "(tu peux mettre le même). Il n'est jamais affiché ni enregistré par l'app."))
        self.p1 = QLineEdit()
        self.p1.setEchoMode(QLineEdit.Password)
        self.p1.setPlaceholderText("Nouveau mot de passe")
        self.p2 = QLineEdit()
        self.p2.setEchoMode(QLineEdit.Password)
        self.p2.setPlaceholderText("Confirmer")
        self.err = QLabel("")
        self.err.setStyleSheet(f"color: {C['bad']};")
        lay.addWidget(self.p1)
        lay.addWidget(self.p2)
        lay.addWidget(self.err)
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton("Annuler")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Enregistrer")
        ok.setObjectName("primary")
        ok.clicked.connect(self._ok)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        lay.addLayout(btns)

    def _ok(self):
        a, b = self.p1.text(), self.p2.text()
        if len(a) < 4:
            self.err.setText("Au moins 4 caractères.")
        elif a != b:
            self.err.setText("Les deux mots de passe ne sont pas identiques.")
        elif "\n" in a:
            self.err.setText("Caractère non permis.")
        else:
            self.accept()

    def password(self) -> str:
        return self.p1.text()

    def wipe(self):
        self.p1.clear()
        self.p2.clear()


class SharePage(QWidget):
    def __init__(self, cfg: Cfg):
        super().__init__()
        self.cfg = cfg
        self.active = False
        self.pool = QThreadPool.globalInstance()
        self.emitter = _Emitter()
        self.emitter.done.connect(self._probed)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)

        self.banner = QFrame()
        self.banner.setObjectName("banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(14, 10, 14, 10)
        self.banner_lbl = QLabel()
        self.banner_lbl.setWordWrap(True)
        self.banner_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        copy_cmd = QPushButton("Copier la commande")
        copy_cmd.setObjectName("ghost")
        copy_cmd.clicked.connect(lambda: QGuiApplication.clipboard().setText(install_cmd(SAMBA_PKG)))
        bl.addWidget(self.banner_lbl, 1)
        bl.addWidget(copy_cmd)
        lay.addWidget(self.banner)

        card = QFrame()
        card.setObjectName("card")
        cl = QHBoxLayout(card)
        cl.setContentsMargins(18, 16, 18, 16)
        cl.setSpacing(24)
        left = QVBoxLayout()
        left.setSpacing(6)
        left.addWidget(section_title("Partage réseau local"))
        self.p_share, self.p_fw, self.p_smb = Pill(), Pill(), Pill()
        for w in (self.p_share, self.p_fw, self.p_smb):
            left.addWidget(w)
        left.addStretch(1)
        cl.addLayout(left, 1)
        right = QVBoxLayout()
        right.setSpacing(8)
        self.toggle = QPushButton()
        self.toggle.setMinimumWidth(230)
        self.toggle.clicked.connect(self._toggle)
        self.folder_btn = QPushButton()
        self.folder_btn.setToolTip("Dossier partagé")
        self.folder_btn.clicked.connect(self._pick_folder)
        self.ro = QCheckBox("Lecture seule (recommandé)")
        self.ro.setChecked(cfg._get("readonly", "true") == "true")
        self.ro.toggled.connect(lambda v: cfg.set("readonly", "true" if v else "false"))
        right.addWidget(self.toggle)
        right.addWidget(self.folder_btn)
        right.addWidget(self.ro)
        cl.addLayout(right)
        lay.addWidget(card)

        qc = QFrame()
        qc.setObjectName("card")
        ql = QHBoxLayout(qc)
        ql.setContentsMargins(18, 12, 18, 12)
        self.conn = QLabel()
        self.conn.setTextInteractionFlags(Qt.TextSelectableByMouse)
        copy = QPushButton("Copier l'adresse")
        copy.setObjectName("ghost")
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(f"smb://{lan_info()[0]}/{self.cfg.share_name}"))
        self.pw = QPushButton("Mot de passe Samba…")
        self.pw.setObjectName("ghost")
        self.pw.setToolTip("Créer ou changer ton mot de passe Samba (celui à taper dans le casque)")
        self.pw.clicked.connect(self._smbpasswd)
        ql.addWidget(self.conn, 1)
        ql.addWidget(copy)
        ql.addWidget(self.pw)
        lay.addWidget(qc)

        head = QHBoxLayout()
        self.files_lbl = muted("")
        openf = QPushButton("Ouvrir le dossier")
        openf.setObjectName("ghost")
        openf.clicked.connect(lambda: open_path(self.folder))
        refresh = QPushButton("Actualiser")
        refresh.setObjectName("ghost")
        refresh.clicked.connect(self.refresh)
        head.addWidget(self.files_lbl, 1)
        head.addWidget(openf)
        head.addWidget(refresh)
        lay.addLayout(head)

        fcard = QFrame()
        fcard.setObjectName("card")
        fl = QVBoxLayout(fcard)
        fl.setContentsMargins(10, 6, 10, 10)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Fichier", "Format", "Vidéo", "Taille"])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.itemDoubleClicked.connect(lambda it, _c: open_path(Path(it.data(0, Qt.UserRole))))
        hdr = self.tree.header()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        for i in (1, 2, 3):
            hdr.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        fl.addWidget(self.tree)
        lay.addWidget(fcard, 1)
        lay.addWidget(muted("Clic droit sur un fichier : changer son format VR, l'ouvrir, ou le mettre à la corbeille.", small=True))
        self.folder = cfg.share_dir

    # ---- état
    def refresh(self):
        installed = samba_installed()
        self.banner.setVisible(not installed)
        if not installed:
            self.banner_lbl.setText(f"<b>Samba n'est pas installé.</b> Installe-le, puis clique « Actualiser » :<br>"
                                    f"<code>{install_cmd(SAMBA_PKG)}</code>")
        conf = read_conf()
        _, sec = split_share(conf, self.cfg.share_name)
        lan = self.cfg.lan
        fw = firewall_open(lan) if lan else None
        svc = smb_service()
        smb_on = bool(svc) and run(["systemctl", "is-active", "--quiet", svc]).returncode == 0
        self.folder = Path(sec["path"]) if sec and sec.get("path") else self.cfg.share_dir
        if sec:
            self.ro.setChecked(truthy(sec.get("read only"), True))
        self.active = bool(sec) and fw is not False   # partage présent mais port fermé → « Activer » répare
        if sec:
            mode = "lecture seule" if truthy(sec.get("read only"), True) else "lecture/écriture"
            self.p_share.set(True, f"Partage « {self.cfg.share_name} » actif · {mode}")
        else:
            self.p_share.set(False, f"Partage « {self.cfg.share_name} » pas encore créé")
        kind = firewall_kind()
        if kind is None:
            self.p_fw.set(True, "Aucun pare-feu actif")
        elif fw:
            self.p_fw.set(True, f"Port 445 ouvert au réseau local seulement ({kind})")
        elif fw is False:
            self.p_fw.set(False, f"Port 445 fermé ({kind})")
        else:
            self.p_fw.set(None, f"Pare-feu {kind} : état illisible sans droits admin")
        if not installed:
            self.p_smb.set(False, "Samba pas installé")
        else:
            self.p_smb.set(smb_on, "Service Samba en marche" if smb_on else "Service Samba arrêté (démarré à l'activation)")
        self.toggle.setObjectName("danger" if self.active else "primary")
        self.toggle.setText("Désactiver le partage" if self.active else "Activer le partage")
        self.toggle.setEnabled(installed and bool(svc))
        self.toggle.style().unpolish(self.toggle)
        self.toggle.style().polish(self.toggle)
        self.pw.setEnabled(installed)
        self.folder_btn.setText("📁  " + str(self.folder).replace(str(HOME), "~"))
        self.folder_btn.setEnabled(not self.active)
        self.folder_btn.setToolTip("Désactive le partage pour changer de dossier" if self.active else "Dossier partagé")
        ip = lan_info()[0]
        self.conn.setText(
            f"<span style='color:{C['muted']}'>Dans le casque (Skybox → Networks → SMB)</span><br>"
            f"Serveur <b>{ip}</b>  ·  Partage <b>{self.cfg.share_name}</b>  ·  Utilisateur <b>{USER}</b>")
        self._load_files()

    def _load_files(self):
        self.tree.clear()
        files = []
        if self.folder.is_dir():
            files = sorted((p for p in self.folder.iterdir()
                            if p.suffix.lower() in VIDEO_EXT and not p.name.endswith(".part.mp4")),
                           key=lambda p: p.name.lower())
        total = 0
        for p in files:
            st = p.stat()
            total += st.st_size
            fmt = FORMATS[guess_format(p.name, {})][0] if TAG_RE.search(p.stem) else "non indiqué"
            it = QTreeWidgetItem([p.name, fmt, "…", human_size(st.st_size)])
            it.setData(0, Qt.UserRole, str(p))
            it.setToolTip(0, p.name)
            self.tree.addTopLevelItem(it)
            self.pool.start(ProbeJob(str(p), p, self.emitter))
        n = len(files)
        self.files_lbl.setText(f"{n} vidéo{'s' if n > 1 else ''} · {human_size(total)}" if n else
                               "Aucune vidéo dans ce dossier pour l'instant")

    def _probed(self, key, info):
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            if it.data(0, Qt.UserRole) == key:
                if info.get("vcodec"):
                    it.setText(2, f"{info['vcodec'].upper()} {info['width']}×{info['height']}")
                    mw = self.cfg.max_width
                    ok = (info["vcodec"] == "hevc" and (not mw or info["width"] <= mw)) or \
                         (info["vcodec"] == "h264" and info["width"] <= 4096)
                    if not ok:
                        it.setForeground(2, QColor(C["warn"]))
                        it.setText(2, it.text(2) + "  ⚠")
                        it.setToolTip(2, "Risque de saccades dans le casque — convertis-la en HEVC.")
                break

    # ---- actions
    def _pick_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier à partager", str(self.folder))
        if d:
            self.cfg.set("share_dir", d)
            self.folder = Path(d)
            self.refresh()

    def _toggle(self):
        enable = not self.active
        name, lan, svc = self.cfg.share_name, self.cfg.lan, smb_service()
        if not svc:
            QMessageBox.warning(self, APP, "Service Samba introuvable.")
            return
        if not is_private_net(lan):
            QMessageBox.warning(self, APP, f"Le réseau « {lan or '?'} » n'est pas un réseau local privé.\n"
                                           "Corrige-le dans Réglages → Réseau local autorisé.")
            return
        conf = read_conf() or DEFAULT_GLOBAL
        base, _ = split_share(conf, name)
        path = str(self.folder)
        if enable:
            if not self.folder.is_dir() or any(c in path for c in "\n[]"):
                QMessageBox.warning(self, APP, "Choisis un dossier existant.")
                return
            ro = "yes" if self.ro.isChecked() else "no"
            base = base.rstrip("\n") + "\n\n" + (
                f"[{name}]\n"
                f"   comment = Videos VR (VR Studio)\n"
                f"   path = {path}\n"
                f"   browseable = yes\n"
                f"   read only = {ro}\n"
                f"   valid users = {USER}\n"
                f"   hosts allow = {lan} 127.0.0.1\n"
                f"   hosts deny = 0.0.0.0/0\n")
            others = other_shares(conf, name)
            fwk = firewall_kind()
            lines = [f"Créer le partage « {name} » sur", path, "",
                     f"• accès : ton compte « {USER} » seulement, " + ("lecture seule" if ro == "yes" else "lecture/écriture"),
                     f"• réseau autorisé : {lan} (rien sur internet)"]
            if fwk:
                lines.append(f"• pare-feu ({fwk}) : ouvrir le port 445/tcp pour {lan} seulement")
            lines.append("• une copie de smb.conf est gardée avant le changement")
            if others:
                lines += ["", "Note : " + ", ".join(f"« {o} »" for o in others) +
                          (" sera aussi joignable" if len(others) == 1 else " seront aussi joignables") +
                          " sur le réseau local (toujours avec mot de passe)."]
            q = "\n".join(lines)
        else:
            q = (f"Retirer le partage « {name} » et refermer le port 445 au réseau local ?\n\n"
                 "Les vidéos ne sont pas touchées.")
        if QMessageBox.question(self, APP, q) != QMessageBox.Yes:
            return
        fd, tmp = tempfile.mkstemp(prefix="vrstudio-smb-", suffix=".conf")
        with os.fdopen(fd, "w") as f:
            f.write(base)
        os.chmod(tmp, 0o644)
        if run(["testparm", "-s", tmp]).returncode != 0:
            os.unlink(tmp)
            QMessageBox.warning(self, APP, "La configuration générée est invalide, rien n'a été changé.")
            return
        self.toggle.setEnabled(False)
        self.toggle.setText("Autorisation…")
        p = QProcess(self)
        p.setProgram("pkexec")
        p.setArguments(["/bin/sh", "-c", ROOT_SCRIPT, "vrstudio", "enable" if enable else "disable", tmp, lan, svc])

        def done(code, _st):
            os.unlink(tmp)
            if code in (126, 127):
                QMessageBox.information(self, APP, "Action annulée, rien n'a été changé.")
            elif code != 0:
                err = bytes(p.readAllStandardError()).decode(errors="ignore").strip()
                QMessageBox.warning(self, APP, f"Échec : {err or 'code ' + str(code)}")
            elif enable:
                QMessageBox.information(self, APP, "Partage activé ✓\n\nSi tu n'as jamais défini de mot de passe Samba, "
                                                   "clique « Mot de passe Samba… » avant d'essayer depuis le casque.")
            self.refresh()
        p.finished.connect(done)
        p.start()

    def _smbpasswd(self):
        smbpasswd = shutil.which("smbpasswd") or "/usr/bin/smbpasswd"
        dlg = PasswordDialog(self)
        if dlg.exec() != QDialog.Accepted:
            return
        pw = dlg.password()
        dlg.wipe()
        p = QProcess(self)
        p.setProgram("pkexec")
        p.setArguments([smbpasswd, "-s", "-a", USER])   # -s : lit le mot de passe sur l'entrée standard
        p.start()
        if not p.waitForStarted(5000):
            QMessageBox.warning(self, APP, "Impossible de lancer pkexec.")
            return
        p.write(f"{pw}\n{pw}\n".encode())
        p.closeWriteChannel()
        pw = ""
        self.pw.setEnabled(False)

        def done(code, _st):
            self.pw.setEnabled(True)
            if code in (126, 127):
                QMessageBox.information(self, APP, "Action annulée.")
            elif code != 0:
                QMessageBox.warning(self, APP, "Le mot de passe n'a pas pu être enregistré.")
            else:
                QMessageBox.information(self, APP, "Mot de passe Samba enregistré ✓")
        p.finished.connect(done)

    def _menu(self, pos):
        it = self.tree.itemAt(pos)
        if not it:
            return
        path = Path(it.data(0, Qt.UserRole))
        m = QMenu(self)
        m.addAction("Ouvrir", lambda: open_path(path))
        sub = m.addMenu("Format VR")
        for label, suffix in FORMATS:
            a = QAction(label, sub)
            a.triggered.connect(lambda _=False, s=suffix: self._retag(path, s))
            sub.addAction(a)
        m.addSeparator()
        m.addAction("Mettre à la corbeille…", lambda: self._trash(path))
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def _retag(self, path: Path, suffix: str):
        new = path.with_name(TAG_RE.sub("", path.stem) + suffix + path.suffix)
        if new == path:
            return
        if new.exists():
            QMessageBox.warning(self, APP, f"Un fichier nommé\n{new.name}\nexiste déjà.")
            return
        path.rename(new)
        self._load_files()

    def _trash(self, path: Path):
        if QMessageBox.question(self, APP, f"Mettre à la corbeille ?\n\n{path}") == QMessageBox.Yes:
            if not trash(path):
                QMessageBox.warning(self, APP, "Impossible de le mettre à la corbeille.")
            self._load_files()


# ---------------------------------------------------------------- réglages
class SettingsPage(QWidget):
    changed = Signal()

    def __init__(self, cfg: Cfg):
        super().__init__()
        self.cfg = cfg
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(14)

        card = QFrame()
        card.setObjectName("card")
        g = QGridLayout(card)
        g.setContentsMargins(20, 18, 20, 18)
        g.setHorizontalSpacing(18)
        g.setVerticalSpacing(12)
        g.setColumnStretch(1, 1)
        r = 0

        def row(label, widget, hint=""):
            nonlocal r
            g.addWidget(muted(label), r, 0, Qt.AlignTop)
            box = QVBoxLayout()
            box.setSpacing(3)
            box.addWidget(widget)
            if hint:
                box.addWidget(muted(hint, small=True))
            g.addLayout(box, r, 1)
            r += 1

        g.addWidget(section_title("Conversion"), r, 0, 1, 2)
        r += 1
        self.target = QComboBox()
        for label, w in TARGETS:
            self.target.addItem(label + (f"  (max {w} px de large)" if w else ""))
        self.target.currentIndexChanged.connect(lambda i: self._save("target", i))
        row("Casque", self.target, "Les vidéos plus larges sont réduites pour rester fluides.")
        self.encoder = QComboBox()
        for key, label in ENCODERS:
            self.encoder.addItem(label, key)
        self.encoder.currentIndexChanged.connect(lambda i: self._save("encoder", self.encoder.itemData(i)))
        self.enc_hint = muted("", small=True)
        box = QVBoxLayout()
        box.addWidget(self.encoder)
        box.addWidget(self.enc_hint)
        g.addWidget(muted("Encodeur"), r, 0, Qt.AlignTop)
        g.addLayout(box, r, 1)
        r += 1
        self.node = QComboBox()
        self.node.currentIndexChanged.connect(lambda i: self._save("render_node", self.node.itemData(i) or ""))
        row("Carte graphique", self.node, "Utile seulement si le PC a plusieurs cartes graphiques.")
        self.src = QPushButton()
        self.src.clicked.connect(lambda: self._pick("src_dir", "Dossier source par défaut"))
        row("Dossier source", self.src, "Où « Parcourir… » s'ouvre en premier.")
        self.dest = QPushButton()
        self.dest.clicked.connect(lambda: self._pick("dest", "Dossier de sortie"))
        row("Dossier de sortie", self.dest)

        g.addWidget(section_title("Partage"), r, 0, 1, 2)
        r += 1
        self.share_name = QLineEdit()
        self.share_name.setMaxLength(32)
        self.share_name.editingFinished.connect(self._save_name)
        row("Nom du partage", self.share_name, "Lettres, chiffres, - et _ seulement. Change-le avant d'activer le partage.")
        self.lan = QLineEdit()
        self.lan.setPlaceholderText("détection automatique")
        self.lan.editingFinished.connect(self._save_lan)
        self.lan_hint = muted("", small=True)
        box = QVBoxLayout()
        box.addWidget(self.lan)
        box.addWidget(self.lan_hint)
        g.addWidget(muted("Réseau local autorisé"), r, 0, Qt.AlignTop)
        g.addLayout(box, r, 1)
        r += 1
        outer.addWidget(card)

        foot = QHBoxLayout()
        foot.addWidget(muted(f"{APP} {VERSION} · {distro()[0]} · réglages dans ~/.config/vr-studio/", small=True), 1)
        reset = QPushButton("Réglages par défaut")
        reset.setObjectName("ghost")
        reset.clicked.connect(self._reset)
        foot.addWidget(reset)
        outer.addLayout(foot)
        outer.addStretch(1)
        self.load()

    def load(self):
        widgets = (self.target, self.encoder, self.node)
        for w in widgets:
            w.blockSignals(True)
        self.target.setCurrentIndex(self.cfg.target)
        self.encoder.setCurrentIndex(max(0, [k for k, _ in ENCODERS].index(self.cfg.encoder)
                                         if self.cfg.encoder in [k for k, _ in ENCODERS] else 0))
        self.node.clear()
        nodes = render_nodes()
        if not nodes:
            self.node.addItem("Aucune trouvée", "")
        for n in nodes:
            self.node.addItem(n, n)
        if self.cfg.render_node in nodes:
            self.node.setCurrentIndex(nodes.index(self.cfg.render_node))
        for w in widgets:
            w.blockSignals(False)
        self.src.setText(str(self.cfg.src_dir).replace(str(HOME), "~"))
        self.dest.setText(str(self.cfg.dest).replace(str(HOME), "~"))
        self.share_name.setText(self.cfg.share_name)
        self.lan.setText(str(self.cfg._get("lan", "")))
        ip, auto = lan_info()
        self.lan_hint.setText(f"Détecté : {auto or '?'} (ton IP : {ip}). Laisse vide pour la détection automatique.")
        self._enc_hint()

    def _enc_hint(self):
        ok = vaapi_works(self.cfg.render_node)
        if ok:
            self.enc_hint.setText("✓ Encodage HEVC par la carte graphique disponible (rapide).")
        else:
            self.enc_hint.setText("Carte graphique non utilisable → encodage au processeur (plus lent). "
                                  f"Pour AMD/Intel : {install_cmd(VAAPI_PKG)}")

    def _save(self, k, v):
        self.cfg.set(k, v)
        if k == "render_node":
            self._enc_hint()
        self.changed.emit()

    def _save_name(self):
        t = self.share_name.text().strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", t):
            QMessageBox.warning(self, APP, "Nom invalide : lettres, chiffres, - et _ seulement.")
            self.share_name.setText(self.cfg.share_name)
            return
        if t != self.cfg.share_name:
            if split_share(read_conf(), self.cfg.share_name)[1] is not None:
                QMessageBox.warning(self, APP, "Désactive d'abord le partage actuel, puis change son nom.")
                self.share_name.setText(self.cfg.share_name)
                return
            self._save("share_name", t)

    def _save_lan(self):
        t = self.lan.text().strip()
        if t and not is_private_net(t):
            QMessageBox.warning(self, APP, "Entre un réseau local privé, ex. 192.168.1.0/24 (ou laisse vide).")
            self.lan.setText(str(self.cfg._get("lan", "")))
            return
        if t:
            t = str(ipaddress.ip_network(t, strict=False))
            self.lan.setText(t)
        self._save("lan", t)

    def _pick(self, key, title):
        cur = getattr(self.cfg, key)
        d = QFileDialog.getExistingDirectory(self, title, str(cur))
        if d:
            self._save(key, d)
            self.load()

    def _reset(self):
        if QMessageBox.question(self, APP, "Remettre tous les réglages par défaut ?") == QMessageBox.Yes:
            self.cfg.s.clear()
            self.load()
            self.changed.emit()


# ---------------------------------------------------------------- fenêtre
class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = Cfg()
        self.setWindowTitle(APP)
        self.setWindowIcon(QIcon.fromTheme("video-x-generic"))
        self.resize(940, 700)
        self.setMinimumSize(780, 580)
        root = QWidget()
        root.setObjectName("root")
        lay = QVBoxLayout(root)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(18)

        header = QHBoxLayout()
        tl = QVBoxLayout()
        tl.setSpacing(2)
        title = QLabel(APP)
        title.setObjectName("title")
        sub = QLabel(f"Vidéos VR pour ton casque, en streaming depuis {HOST}")
        sub.setObjectName("subtitle")
        tl.addWidget(title)
        tl.addWidget(sub)
        header.addLayout(tl, 1)
        seg = QFrame()
        seg.setObjectName("seg")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(4, 4, 4, 4)
        sl.setSpacing(4)
        self.tabs = []
        for i, name in enumerate(("Conversion", "Partage", "Réglages")):
            b = QPushButton(name)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, i=i: self.show_page(i))
            sl.addWidget(b)
            self.tabs.append(b)
        header.addWidget(seg, 0, Qt.AlignTop)
        lay.addLayout(header)

        self.stack = QStackedWidget()
        self.convert = ConvertPage(self.cfg)
        self.share = SharePage(self.cfg)
        self.settings = SettingsPage(self.cfg)
        self.settings.changed.connect(self.convert.reload_settings)
        for w in (self.convert, self.share, self.settings):
            self.stack.addWidget(w)
        lay.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.show_page(int(self.cfg._get("page", 0)))

    def show_page(self, i):
        self.stack.setCurrentIndex(i)
        for j, b in enumerate(self.tabs):
            b.setChecked(i == j)
        self.cfg.set("page", i)
        if i == 1:
            self.share.refresh()
        elif i == 2:
            self.settings.load()

    def closeEvent(self, e):
        if self.convert.busy():
            if QMessageBox.question(self, APP, "Une conversion est en cours. L'arrêter et quitter ?") != QMessageBox.Yes:
                e.ignore()
                return
            self.convert.stop()
            if self.convert.proc:
                self.convert.proc.waitForFinished(3000)
        e.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP)
    app.setDesktopFileName("vr-studio")
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    app.setFont(QFont("Noto Sans", 10))
    w = Main()
    for a in sys.argv[1:]:
        p = Path(a)
        if p.is_file():
            w.convert.add_files([p])
        elif p.is_dir():
            w.convert.add_files(sorted(x for x in p.iterdir() if x.suffix.lower() in VIDEO_EXT))
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
