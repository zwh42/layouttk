#!/usr/bin/env bash
# Attach the complete staged set to an existing GitHub Release.
set -euo pipefail

tag=$1
cd "$2"
shopt -s nullglob
files=(*.whl *.tar.gz *.zip *.crate *.deb *.rpm *.dmg *.pkg *.exe *.tgz *.mcpb)
if [[ -f server.json ]]; then files+=(server.json); fi
if (( ${#files[@]} == 0 )); then
  echo "No release assets were staged" >&2
  exit 1
fi
LC_ALL=C sha256sum -- "${files[@]}" > SHA256SUMS
assets=$(gh api "repos/$GITHUB_REPOSITORY/releases/tags/$tag" \
  --jq '.assets[] | [.name, (.digest // "missing")] | @tsv')
for file in "${files[@]}" SHA256SUMS; do
  existing=$(awk -F '\t' -v filename="$file" '$1 == filename { print $2 }' <<< "$assets")
  if [[ -n "$existing" ]]; then
    sha=$(sha256sum "$file")
    if [[ "$existing" != "sha256:${sha%% *}" ]]; then
      echo "Existing GitHub release asset differs from the staged file: $file" >&2
      exit 1
    fi
  fi
done
for file in "${files[@]}" SHA256SUMS; do
  if ! awk -F '\t' -v filename="$file" '$1 == filename { found = 1 } END { exit !found }' <<< "$assets"; then
    asset=$file
    if [[ "$file" == *-x86_64-unknown-linux-musl.tar.gz ]]; then
      asset="$file#Linux x86_64 baseline (static musl) tar.gz"
    fi
    gh release upload "$tag" "$asset" --repo "$GITHUB_REPOSITORY"
  fi
done
