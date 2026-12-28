#!/usr/bin/env bash
# Download the pinned package builder into the ephemeral CI workspace only.
set -euo pipefail
case "$(uname -m)" in
    x86_64) arch=x86_64; digest=494554fc9105c0bcea5c5e8e6cb9b4ac155ff5b22f27501c9e9e8d8803ca1c15 ;;
    aarch64) arch=arm64; digest=c8fbda66464c76d0dff238ac6edbca5d818c14b333a10611f7dd9a492b7cefde ;;
    *) echo 'Unsupported packaging architecture' >&2; exit 1 ;;
esac
work="$(mktemp -d "$RUNNER_TEMP/nfpm.XXXXXX")"
cd "$work"
artifact="nfpm_2.49.2_Linux_$arch.tar.gz"
curl --retry 3 -fsSL "https://github.com/goreleaser/nfpm/releases/download/v2.49.2/$artifact" -o "$artifact"
echo "$digest  $artifact" | sha256sum -c -
tar -xzf "$artifact" nfpm
echo "$work" >> "$GITHUB_PATH"
