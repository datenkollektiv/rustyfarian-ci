#!/usr/bin/env bash
set -euo pipefail
# install.sh — install a pinned family release binary into ~/.local/bin, checksum-verified
# Usage: scripts/install.sh <bin> <vX.Y.Z>   install the release of datenkollektiv/<bin>
#        scripts/install.sh --target         print the release target of this host
# Environment:
#   RUSTYFARIAN_INSTALL_DIR       install directory (default ~/.local/bin)
#   RUSTYFARIAN_INSTALL_REPO      GitHub repo (default datenkollektiv/<bin>)
#   RUSTYFARIAN_INSTALL_BASE_URL  directory URL holding the assets (mirrors, tests; may be file://)
# Assets come from release-binaries.yml: <bin>-vX.Y.Z-<target>.tar.gz and its .sha256.
# Run a pinned copy from a just recipe; never pipe a download of this script into a shell.

die() {
    echo "install: $*" >&2
    exit 1
}

host_target() {
    case "$(uname -s)-$(uname -m)" in
        Darwin-arm64) echo aarch64-apple-darwin ;;
        Linux-x86_64) echo x86_64-unknown-linux-musl ;;
        Linux-aarch64 | Linux-arm64) echo aarch64-unknown-linux-musl ;;
        *) die "no release binary for $(uname -s) $(uname -m); use cargo install --git … --tag <tag> --locked" ;;
    esac
}

sha256_of() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$1" | cut -d' ' -f1
    else
        shasum -a 256 "$1" | cut -d' ' -f1
    fi
}

if [ "${1:-}" = --target ]; then
    host_target
    exit 0
fi

usage="usage: scripts/install.sh <bin> <vX.Y.Z>"
bin="${1:?$usage}"
tag="${2:?$usage}"
[[ "$bin" =~ ^[A-Za-z0-9][A-Za-z0-9_-]*$ ]] || die "invalid binary name '$bin'"
# A pinned release only: never the moving major tag (v1), a branch or 'latest'.
[[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "tag must be vX.Y.Z (got '$tag')"

target="$(host_target)"
repo="${RUSTYFARIAN_INSTALL_REPO:-datenkollektiv/$bin}"
dir="${RUSTYFARIAN_INSTALL_DIR:-$HOME/.local/bin}"
stem="$bin-$tag-$target"
asset="$stem.tar.gz"
if [ -n "${RUSTYFARIAN_INSTALL_BASE_URL:-}" ]; then
    base="${RUSTYFARIAN_INSTALL_BASE_URL%/}"
    protocols="=https,file"
else
    base="https://github.com/$repo/releases/download/$tag"
    protocols="=https"
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

fetch() {
    curl --fail --silent --show-error --location --retry 3 \
        --proto "$protocols" --proto-redir "$protocols" \
        --output "$tmp/$1" "$base/$1" || die "download failed: $base/$1"
}
fetch "$asset"
fetch "$asset.sha256"

read -r expected _ <"$tmp/$asset.sha256" || true
[[ "${expected:-}" =~ ^[0-9a-f]{64}$ ]] || die "$asset.sha256 holds no SHA-256 checksum"
actual="$(sha256_of "$tmp/$asset")"
if [ "$actual" != "$expected" ]; then
    die "checksum mismatch for $asset: expected $expected, got $actual; nothing installed"
fi

# Extract the one member we install; nothing else in the archive touches the disk.
mkdir "$tmp/unpacked"
tar -xzf "$tmp/$asset" -C "$tmp/unpacked" "$stem/$bin" || die "$asset holds no $stem/$bin"

# Copy next to the destination, then rename: replaces a running binary without a torn file.
mkdir -p "$dir"
cp "$tmp/unpacked/$stem/$bin" "$dir/.$bin.install.$$"
chmod 755 "$dir/.$bin.install.$$"
mv -f "$dir/.$bin.install.$$" "$dir/$bin"

echo "install: $bin $tag ($target) -> $dir/$bin"
case ":$PATH:" in
    *":$dir:"*) ;;
    *) echo "install: $dir is not on PATH" >&2 ;;
esac
