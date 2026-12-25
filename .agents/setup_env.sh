#!/usr/bin/env bash
set -euo pipefail

# Remote Linux (Ubuntu x86_64) environment setup for Neon Bus: Hong Kong.
# Installs Blender 5.2 LTS, Godot 4.6.1, Mesa Vulkan (Lavapipe) + headless X11/CJK/ffmpeg
# dependencies, the .venv-city Python environment, Git LFS assets, and extracted LandsD sheets.

if [[ "$(uname -s)" != "Linux" || "$(uname -m)" != "x86_64" ]]; then
  echo "setup_env.sh targets Linux x86_64 (detected $(uname -s)/$(uname -m)); skipping Linux binary install." >&2
  exit 0
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOCAL_OPT="$HOME/.local/opt"
LOCAL_BIN="$HOME/.local/bin"
mkdir -p "$LOCAL_OPT" "$LOCAL_BIN"

# 1. System libraries & tools (git-lfs, ffmpeg, Vulkan/Lavapipe, Xvfb/X11/OpenGL, CJK fonts)
APT_PKGS=(
  git-lfs ffmpeg unzip xz-utils
  mesa-vulkan-drivers libvulkan1 vulkan-tools
  libegl1 libgl1 libgbm1 libglx-mesa0
  libx11-6 libxcursor1 libxinerama1 libxi6 libxrandr2 libxrender1
  libxxf86vm1 libxfixes3 libxkbcommon0 libsm6 libice6
  libasound2t64 libfontconfig1 libwayland-client0
  xvfb fonts-noto-cjk
)

MISSING_PKGS=()
for pkg in "${APT_PKGS[@]}"; do
  if ! dpkg -s "$pkg" >/dev/null 2>&1; then
    MISSING_PKGS+=("$pkg")
  fi
done

if (( ${#MISSING_PKGS[@]} > 0 )); then
  sudo DEBIAN_FRONTEND=noninteractive apt-get update -qq
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends "${MISSING_PKGS[@]}"
fi

# 2. Blender 5.2 LTS
BLENDER_VERSION="5.2.6"
BLENDER_DIR="$LOCAL_OPT/blender-${BLENDER_VERSION}-linux-x64"
if [[ ! -x "$BLENDER_DIR/blender" ]]; then
  tmp_blender="$(mktemp /tmp/blender-XXXXXX.tar.xz)"
  trap 'rm -f "${tmp_blender:-}" "${tmp_godot:-}"' EXIT
  curl -fLsS --retry 3 -o "$tmp_blender" \
    "https://download.blender.org/release/Blender5.2/blender-${BLENDER_VERSION}-linux-x64.tar.xz"
  rm -rf "$BLENDER_DIR"
  tar -xJf "$tmp_blender" -C "$LOCAL_OPT"
  rm -f "$tmp_blender"
fi
ln -sfn "$BLENDER_DIR/blender" "$LOCAL_BIN/blender"
ln -sfn "$BLENDER_DIR/blender" "$LOCAL_BIN/Blender"

# 3. Godot 4.6.1 stable
GODOT_VERSION="4.6.1"
GODOT_DIR="$LOCAL_OPT/godot-${GODOT_VERSION}"
GODOT_EXE="$GODOT_DIR/Godot_v${GODOT_VERSION}-stable_linux.x86_64"
if [[ ! -x "$GODOT_EXE" ]]; then
  tmp_godot="$(mktemp /tmp/godot-XXXXXX.zip)"
  trap 'rm -f "${tmp_blender:-}" "${tmp_godot:-}"' EXIT
  curl -fLsS --retry 3 -o "$tmp_godot" \
    "https://github.com/godotengine/godot-builds/releases/download/${GODOT_VERSION}-stable/Godot_v${GODOT_VERSION}-stable_linux.x86_64.zip"
  rm -rf "$GODOT_DIR"
  mkdir -p "$GODOT_DIR"
  python3 -m zipfile -e "$tmp_godot" "$GODOT_DIR"
  chmod +x "$GODOT_EXE"
  rm -f "$tmp_godot"
fi
ln -sfn "$GODOT_EXE" "$LOCAL_BIN/godot"
ln -sfn "$GODOT_EXE" "$LOCAL_BIN/godot4"
ln -sfn "$GODOT_EXE" "$LOCAL_BIN/Godot"

# 4. Persist PATH and tool variables for non-interactive shells
touch "$HOME/.bashrc"
sed -i '/case \$- in/,/esac/d' "$HOME/.bashrc" 2>/dev/null || true
grep -qxF 'export PATH="$HOME/.local/bin:$PATH"' "$HOME/.bashrc" \
  || echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.bashrc"
grep -qxF 'export GODOT_BIN="$HOME/.local/bin/godot"' "$HOME/.bashrc" \
  || echo 'export GODOT_BIN="$HOME/.local/bin/godot"' >> "$HOME/.bashrc"
grep -qxF 'export BLENDER_BIN="$HOME/.local/bin/blender"' "$HOME/.bashrc" \
  || echo 'export BLENDER_BIN="$HOME/.local/bin/blender"' >> "$HOME/.bashrc"

export PATH="$LOCAL_BIN:$PATH"
export GODOT_BIN="$LOCAL_BIN/godot"
export BLENDER_BIN="$LOCAL_BIN/blender"

# 5. Python city virtual environment (.venv-city beside the shared .git dir)
GIT_COMMON_PARENT="$(dirname "$(git -C "$REPO_ROOT" rev-parse --path-format=absolute --git-common-dir)")"
VENV_DIR="$GIT_COMMON_PARENT/.venv-city"
if [[ ! -x "$VENV_DIR/bin/python" ]]; then
  python3 -m venv "$VENV_DIR"
fi
if ! "$VENV_DIR/bin/python" -c "import shapely, PIL, numpy, scipy" >/dev/null 2>&1; then
  "$VENV_DIR/bin/pip" install --quiet --no-input -r "$REPO_ROOT/tools/city/requirements.txt" scipy
fi

# 6. Git LFS assets & extracted LandsD survey sheets
git -C "$REPO_ROOT" lfs install --local >/dev/null
if [[ -f "$REPO_ROOT/assets/map_data/district.json" ]] \
   && head -n 1 "$REPO_ROOT/assets/map_data/district.json" 2>/dev/null | grep -q '^version https://git-lfs.github.com/spec/v1'; then
  git -C "$REPO_ROOT" lfs pull
fi

if [[ -d "$REPO_ROOT/tools/map_source/landsd/raw" ]]; then
  python3 -c '
import sys
sys.path.insert(0, sys.argv[1])
import landsd_index as li
for sheet in li.SHEETS:
    li.ensure_extracted(sheet)
' "$REPO_ROOT/tools/city"
fi

echo "Environment ready: $(blender --version | head -n 1) | Godot $(godot --version)"
