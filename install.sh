#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 headripperhd
# VR Studio — installation pour l'utilisateur courant (aucun fichier système modifié).
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
dest="$HOME/.local/share/vr-studio"
apps="$HOME/.local/share/applications"

fam=""; . /etc/os-release 2>/dev/null || true
for f in ${ID_LIKE:-} ${ID:-}; do case $f in arch|debian|ubuntu|fedora|rhel|suse|opensuse*) fam=$f; break;; esac; done
case $fam in
  arch)            pm="sudo pacman -S --needed"; pyside=pyside6; va=libva-mesa-driver;;
  debian|ubuntu)   pm="sudo apt install";        pyside="python3-pyside6.qtwidgets python3-pyside6.qtgui python3-pyside6.qtcore"; va=mesa-va-drivers;;
  fedora|rhel)     pm="sudo dnf install";        pyside=python3-pyside6; va=mesa-va-drivers-freeworld;;
  suse|opensuse*)  pm="sudo zypper install";     pyside=python3-pyside6; va=libva-mesa-driver;;
  *)               pm="";;
esac

echo "== VR Studio : vérification des dépendances"
missing=()
command -v python3 >/dev/null || missing+=(python3)
python3 -c "import PySide6.QtWidgets" 2>/dev/null || missing+=($pyside)
command -v ffmpeg >/dev/null || missing+=(ffmpeg)
if command -v testparm >/dev/null; then :; else missing+=(samba); fi
if [ ${#missing[@]} -gt 0 ]; then
  echo "Manquant : ${missing[*]}"
  if [ -n "$pm" ]; then
    read -rp "Les installer maintenant avec « $pm ${missing[*]} » ? [o/N] " a
    if [[ $a =~ ^[oOyY] ]]; then $pm ${missing[@]}; else echo "OK, installe-les toi-même puis relance ce script."; fi
  else
    echo "Installe-les avec le gestionnaire de paquets de ta distro, puis relance ce script."
  fi
fi
python3 -c "import PySide6.QtWidgets" 2>/dev/null || { echo "PySide6 introuvable : installation arrêtée."; exit 1; }
command -v vainfo >/dev/null && ! vainfo 2>/dev/null | grep -q 'HEVC.*EncSlice' && \
  echo "Astuce : l'encodage HEVC par carte graphique n'est pas détecté. AMD/Intel : $pm $va (sinon l'app encode au processeur, plus lent)."

mkdir -p "$dest" "$apps"
if [ "$here" != "$dest" ]; then install -m 755 "$here/vr_studio.py" "$dest/vr_studio.py"; install -m 755 "$here/uninstall.sh" "$dest/uninstall.sh"; fi
cat > "$apps/vr-studio.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=VR Studio
Comment=Convertir des vidéos VR pour le casque et gérer le partage Samba
Exec=python3 $dest/vr_studio.py %F
Icon=video-x-generic
Terminal=false
Categories=AudioVideo;Video;
MimeType=video/mp4;video/x-matroska;video/webm;video/quicktime;
StartupWMClass=vr-studio
DESK
chmod +x "$apps/vr-studio.desktop"
desk="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
if [ -d "$desk" ]; then cp "$apps/vr-studio.desktop" "$desk/" && chmod +x "$desk/vr-studio.desktop"; fi
update-desktop-database "$apps" >/dev/null 2>&1 || true
echo "== Installé ✓  Lance « VR Studio » depuis le menu ou le bureau."
