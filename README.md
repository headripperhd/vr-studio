# VR Studio

> **English summary** — VR Studio is a small Linux desktop app (PySide6) for watching your VR videos on a Meta Quest 2 / 3 by **streaming them over your local network from your PC**, with nothing copied to the headset.
>
> - It converts videos (AV1, H.264, HEVC…) to HEVC that the Quest decodes smoothly. It uses the GPU (VAAPI, AMD/Intel) and falls back to the CPU (x265).
> - It tags each file name with its VR format (`_180_LR`, `_360`…) so players like Skybox detect it automatically.
> - It can create a **LAN-only** Samba (SMB) share in one click.
>
> No telemetry, no internet access: everything stays on your machine and your local network. The share button modifies `smb.conf` and your firewall, so read the warning below. The interface is in French. MIT licensed.

---

| Conversion | Partage | Réglages |
|---|---|---|
| [![Conversion](docs/screenshots/conversion.png)](docs/screenshots/conversion.png) | [![Partage](docs/screenshots/partage.png)](docs/screenshots/partage.png) | [![Réglages](docs/screenshots/reglages.png)](docs/screenshots/reglages.png) |

<sub>Captures faites avec des vidéos de démonstration et des valeurs fictives (adresse, utilisateur, nom du PC).</sub>

## C'est quoi ?

**VR Studio** sert à regarder tes vidéos VR (180°, 360°, 3D côte à côte…) dans un **Meta Quest 2 ou Quest 3/3S**. Les vidéos restent sur ton **PC Linux** et sont lues **en streaming sur ton réseau local** : rien n'est copié dans le casque.

Elle fait deux choses :

1. **Conversion.** Le Quest 2 ne décode pas l'AV1, et il décode mal le H.264 au-delà de 4096 px de large. VR Studio convertit tes vidéos en **HEVC (H.265)**, un format fluide dans le casque.
   - L'encodage se fait par la carte graphique (VAAPI) quand c'est possible, sinon par le processeur.
   - Les vidéos trop larges pour le casque choisi sont réduites automatiquement.
   - Le format VR est ajouté au nom du fichier (`_180_LR`, `_360_TB`…), pour que le lecteur du casque le reconnaisse tout seul.
2. **Partage.** Un bouton crée un partage réseau **Samba (SMB)** limité à ton réseau local. Le lecteur du casque (Skybox, par exemple) peut ensuite l'ouvrir directement.

Un onglet **Réglages** permet de choisir le casque visé, l'encodeur, la carte graphique, les dossiers, le nom du partage et le réseau local autorisé.

**Aucune télémétrie.** L'app ne contacte aucun serveur. Tout se passe sur ton PC et ton réseau local.

## Prérequis

- Un PC Linux avec un bureau (KDE, GNOME…). Python 3.10 ou plus récent.
- **PySide6**, **ffmpeg** (avec `ffprobe`) et **Samba** (seulement pour le partage).
- Recommandé : une carte graphique AMD ou Intel avec le pilote VAAPI, pour un encodage HEVC rapide.
- `pkexec` (polkit), déjà présent sur presque tous les bureaux. L'app l'utilise pour les actions administrateur.

| Distro | Commande |
|---|---|
| Arch / CachyOS / Manjaro | `sudo pacman -S --needed pyside6 ffmpeg samba libva-mesa-driver` |
| Debian 12+ / Ubuntu 24.04+ | `sudo apt install python3-pyside6.qtwidgets python3-pyside6.qtgui python3-pyside6.qtcore ffmpeg samba mesa-va-drivers` |
| Fedora | `sudo dnf install python3-pyside6 ffmpeg samba` — active d'abord RPM Fusion : le `ffmpeg` complet et `mesa-va-drivers-freeworld` sont nécessaires pour l'encodage HEVC par la carte graphique |
| openSUSE | `sudo zypper install python3-pyside6 ffmpeg samba libva-mesa-driver` |

Si ta distro n'a pas de paquet PySide6, `pip install --user PySide6` fonctionne aussi (ou un environnement virtuel).

## Installation

```bash
git clone https://github.com/headripperhd/vr-studio.git
cd vr-studio
./install.sh
```

`install.sh` fonctionne **sans droits administrateur** et ne touche qu'à ton dossier personnel :

- il vérifie les dépendances et, si quelque chose manque, propose de lancer la commande de ta distro (il demande avant) ;
- il copie l'app dans `~/.local/share/vr-studio/` ;
- il ajoute **VR Studio** au menu des applications et sur le bureau.

Pour mettre à jour : `git pull && ./install.sh`.

## Utilisation

### 1. Conversion

1. Glisse tes vidéos (ou un dossier) dans la fenêtre, ou clique **Parcourir…**.
2. Vérifie le **format VR** de chaque vidéo : 180° côte à côte, 180° haut/bas, 360°, plat… L'app le devine d'après le nom et les proportions de l'image.
3. Choisis la **qualité**. « Haute · 30 Mb/s » est un bon point de départ.
4. Clique **Convertir**. Les fichiers vont dans `~/Vidéos/VR` par défaut (modifiable).

Tes fichiers d'origine ne sont jamais modifiés. Une vidéo déjà convertie est sautée.

### 2. Partage

1. Onglet **Partage**, puis **Activer le partage**. L'app affiche exactement ce qu'elle va changer, puis le système demande ton mot de passe.
2. Clique **Mot de passe Samba…** pour choisir le mot de passe à taper dans le casque. Il est séparé de celui de ta session. L'app ne l'affiche ni ne l'enregistre jamais : elle le transmet directement à `smbpasswd`.
3. Le bloc « Dans le casque » indique l'adresse de ton PC, le nom du partage et ton nom d'utilisateur.

### 3. Dans le casque (Skybox VR Player)

1. Installe **Skybox VR Player** depuis le store Meta (gratuit).
2. Ouvre **Networks**, puis **+ Add**, puis **SMB**.
3. Entre l'adresse de ton PC, ton nom d'utilisateur et ton mot de passe Samba.
4. Ouvre le partage **VR**, puis lance une vidéo. Grâce au suffixe du nom, le format est reconnu tout seul.
5. Si l'image est doublée ou déformée, change le format pendant la lecture (bouton 3D/format).

D'autres lecteurs qui lisent le SMB et reconnaissent ces suffixes (Moon VR Player, DeoVR…) fonctionnent aussi.

### Pour une lecture fluide

- Branche le PC en **filaire** si possible, et mets le casque en **Wi-Fi 5 GHz** sur le même réseau.
- Un réseau Wi-Fi « invité » isole souvent les appareils entre eux : le casque ne verra alors pas le PC.
- Si une vidéo saccade, reconvertis-la en qualité « Équilibrée ».

## ⚠️ Avertissement : le bouton « Activer le partage »

Ce bouton **modifie la configuration de ton système** avec les droits administrateur (via `pkexec`, après ton mot de passe). Voici ce qu'il fait :

- il **ajoute une section `[VR]` dans `/etc/samba/smb.conf`**, ou crée un `smb.conf` minimal s'il n'existe pas. Une copie de l'ancien fichier est gardée (`/etc/samba/smb.conf.bak-vrstudio-<date>`) ;
- il **active et démarre le service Samba** (`smb` ou `smbd` selon la distro) ;
- il **ouvre le port 445/tcp dans ton pare-feu** (ufw ou firewalld, s'il y en a un d'actif), **pour ton réseau local seulement**, par exemple `192.168.1.0/24`.

Le partage est limité à **ton compte**, en **lecture seule** par défaut, et réservé à **ton réseau local** (`hosts allow`). L'app refuse tout réseau qui n'est pas privé. **Rien n'est exposé sur internet par VR Studio.** Par contre, si ton routeur redirige déjà le port 445 vers ton PC, corrige-le : SMB ne doit jamais être joignable depuis internet.

Si d'autres partages existent déjà dans ton `smb.conf`, ils deviennent eux aussi joignables sur ton réseau local une fois le port ouvert. L'app te les nomme avant de continuer.

**Désactiver le partage** retire la section `[VR]` et referme le port. Tes vidéos ne sont pas touchées. Le service Samba, lui, reste actif.

**Tu utilises ce bouton à tes risques.** Lis la fenêtre de confirmation avant d'accepter. Si tu préfères tout configurer toi-même, ignore simplement l'onglet Partage.

## Limites connues

- **Fedora (SELinux actif).** Samba ne peut pas lire ton dossier personnel sans ce réglage :
  ```bash
  sudo setsebool -P samba_enable_home_dirs on
  ```
  Si le dossier partagé est ailleurs que dans ton dossier personnel, utilise plutôt :
  ```bash
  sudo chcon -R -t samba_share_t <dossier>
  ```
- **Ubuntu.** L'état du pare-feu peut s'afficher comme « illisible », parce que les règles ufw ne sont lisibles que par root. L'activation du partage fonctionne quand même.
- **Encodeur.** L'encodage par carte graphique passe par **VAAPI**, donc il fonctionne avec AMD et Intel (pilotes Mesa / intel-media-driver). Les cartes NVIDIA (NVENC) ne sont pas encore prises en charge.
- **Repli processeur.** Sans VAAPI utilisable, ou si la carte refuse une vidéo (une définition trop grande pour son encodeur, par exemple), l'app réessaie automatiquement avec **x265 au processeur**. Le résultat est le même, mais c'est nettement plus lent.
- **Quest 2.** Les vidéos de plus de 5760 px de large sont réduites. Les vidéos 10 bits sont converties en 8 bits.
- **Plateformes.** L'app fonctionne sur Linux seulement. Elle n'est pas prévue pour Windows ni macOS.

## Désinstallation

1. Dans l'app, clique **Désactiver le partage** si tu l'avais activé.
2. Lance :
   ```bash
   ~/.local/share/vr-studio/uninstall.sh
   ```

Ce script retire l'app, ses raccourcis et ses réglages (`~/.config/vr-studio/`). Il ne touche pas à tes vidéos.

## Licence

[MIT](LICENSE) © 2026 headripperhd
