#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 headripperhd
# Retire VR Studio (l'app et ses raccourcis). Tes vidéos et le partage Samba ne sont pas touchés :
# désactive d'abord le partage dans l'app si tu n'en veux plus.
set -eu
desk="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
rm -f "$HOME/.local/share/applications/vr-studio.desktop" "$desk/vr-studio.desktop"
rm -rf "$HOME/.local/share/vr-studio" "$HOME/.config/vr-studio"
echo "VR Studio retiré."
