#!/usr/bin/env bash
# The primary tag pins the complete manifest before any files are downloaded.
set -euo pipefail
api="repos/${GITHUB_REPOSITORY:?}/releases"
tag=${GITHUB_REF_NAME:?}
stem=layouttk-${tag#v}
[[ ${MANIFEST:?} =~ ^[0-9a-f]{64}$ ]]
# Looking up a tag directly can miss unpublished drafts.
gh api "$api?per_page=100" | jq -e --arg tag "$tag" '
  map(select(.tag_name == $tag and (.prerelease | not))) |
  if length == 1 then .[0] else error("Expected one staged release") end
' > release.json
jq -e '.assets | length == 31' release.json
jq -r .id release.json > release-id
mkdir dist registry
jq -r '.assets[] | [.id, .name] | @tsv' release.json > assets.tsv
while IFS=$'\t' read -r id filename; do
  [[ "$filename" =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]+$ ]]
  gh api "$api/assets/$id" -H 'Accept: application/octet-stream' > "dist/$filename"
done < assets.tsv
python3 scripts/stage_release.py dist --check
(
  cd dist
  echo "$MANIFEST  SHA256SUMS" | sha256sum --check -
  # Compare the entire manifest, rejecting missing or extra files.
  sort SHA256SUMS > ../expected
  sha256sum -- *.whl *.tar.gz *.zip *.crate *.deb *.rpm *.dmg *.pkg *.exe *.tgz *.mcpb server.json | sort | cmp - ../expected
  [[ $(find . -type f | wc -l) == 31 ]]
  for file in "$stem"-{aarch64-apple-darwin.tar.gz,x86_64-unknown-linux-musl.tar.gz,x86_64-pc-windows-msvc.zip} \
              layouttk-desktop-{linux-x86_64.tar.gz,linux-el8-x86_64.tar.gz,macos-arm64.zip,windows-x64.zip}; do
    test -s "$file"
  done
)
cmp "tested/$stem.crate" "dist/$stem.crate"
python3 scripts/release.py crate "dist/$stem.crate" | grep -x 'exists=true'
cp dist/*.whl "dist/$stem.tar.gz" registry/
python3 scripts/release.py distributions registry
python3 scripts/release.py audit-pypi registry
# Detect changes made to the draft while checking the registries.
gh api "$api/$(cat release-id)" | jq -S '{tag_name, prerelease, assets: [.assets[] | {id, name, digest}]}' > current.json
jq -S '{tag_name, prerelease, assets: [.assets[] | {id, name, digest}]}' release.json | cmp - current.json
