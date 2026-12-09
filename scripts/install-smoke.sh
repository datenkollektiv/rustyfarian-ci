#!/usr/bin/env bash
set -euo pipefail
# install-smoke.sh — package the blink host binary like release-binaries.yml, or install such an archive
# Usage: scripts/install-smoke.sh package <dist>   build blink for this host; write the archive and .sha256 into <dist>
#        scripts/install-smoke.sh check <dist>     install from <dist> with install.sh; a wrong checksum must be refused

usage="usage: scripts/install-smoke.sh <package|check> <dist>"
mode="${1:?$usage}"
dist="${2:?$usage}"
cd "$(dirname "${BASH_SOURCE[0]}")/.."
target="$(scripts/install.sh --target)"

case "$mode" in
    package)
        # Named after install.sh's target for this host; on glibc Linux the binary inside is not musl.
        version="$(cargo metadata --no-deps --format-version 1 |
            jq -r '.packages[] | select(.name == "blink") | .version')"
        stem="blink-v$version-$target"
        cargo build --release --locked --package blink --bin blink
        # <dist> is the caller's directory: stage in a temp dir and replace only this host's blink archives.
        stage="$(mktemp -d)"
        trap 'rm -rf "$stage"' EXIT
        mkdir "$stage/$stem"
        cp target/release/blink README.md LICENSE "$stage/$stem/"
        mkdir -p "$dist"
        dist="$(cd "$dist" && pwd)"
        rm -f "$dist"/blink-v*-"$target".tar.gz "$dist"/blink-v*-"$target".tar.gz.sha256
        COPYFILE_DISABLE=1 tar -czf "$dist/$stem.tar.gz" -C "$stage" "$stem"
        cd "$dist"
        shasum -a 256 "$stem.tar.gz" >"$stem.tar.gz.sha256"
        ;;
    check)
        dist="$(cd "$dist" && pwd)"
        archive="$(basename "$dist"/blink-v*-"$target".tar.gz)"
        tag="${archive#blink-}"
        tag="${tag%%-*}"
        tmp="$(mktemp -d)"
        trap 'rm -rf "$tmp"' EXIT

        RUSTYFARIAN_INSTALL_BASE_URL="file://$dist" RUSTYFARIAN_INSTALL_DIR="$tmp/bin" \
            scripts/install.sh blink "$tag"
        [ "$("$tmp/bin/blink" --version)" = "blink ${tag#v}" ]

        mkdir "$tmp/bad"
        cp "$dist/$archive" "$tmp/bad/"
        printf '%064d  %s\n' 0 "$archive" >"$tmp/bad/$archive.sha256"
        if RUSTYFARIAN_INSTALL_BASE_URL="file://$tmp/bad" RUSTYFARIAN_INSTALL_DIR="$tmp/bad-bin" \
            scripts/install.sh blink "$tag"; then
            echo "install-smoke: a wrong checksum was accepted" >&2
            exit 1
        fi
        [ ! -e "$tmp/bad-bin/blink" ]
        echo "install-smoke: $archive installed, wrong checksum refused"
        ;;
    *)
        echo "$usage" >&2
        exit 2
        ;;
esac
