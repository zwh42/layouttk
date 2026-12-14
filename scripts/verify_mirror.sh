#!/usr/bin/env bash
# The primary tag pins the complete manifest before any files are downloaded.
set -euo pipefail
source_repo=zwh42/layouttk
tag=${GITHUB_REF_NAME:?}
stem=layouttk-${tag#v}
[[ ${MANIFEST:?} =~ ^[0-9a-f]{64}$ ]]
[[ $(gh api "repos/$source_repo/commits/$tag" --jq .sha) == "${GITHUB_SHA:?}" ]]
mkdir dist registry
gh release download "$tag" --repo "$source_repo" --dir dist
(
  cd dist
  echo "$MANIFEST  SHA256SUMS" | sha256sum --check -
  # Compare the entire manifest, rejecting missing or extra files.
  sort SHA256SUMS > ../expected
  sha256sum -- *.whl *.tar.gz *.zip *.crate | sort | cmp - ../expected
  [[ $(find . -type f | wc -l) == 13 ]]
  for file in "$stem"-{aarch64-apple-darwin.tar.gz,x86_64-unknown-linux-musl.tar.gz,x86_64-pc-windows-msvc.zip}; do
    test -s "$file"
  done
)
cmp "tested/$stem.crate" "dist/$stem.crate"
python3 scripts/release.py crate "dist/$stem.crate" | grep -x 'exists=true'
cp dist/*.whl "dist/$stem.tar.gz" registry/
python3 scripts/release.py distributions registry
python3 scripts/release.py audit-pypi registry
