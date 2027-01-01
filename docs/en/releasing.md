# Release and recovery

layouttk takes its version from Cargo.toml. A version tag runs the full test matrix. Its release notes determine the distribution channels. Ordinary branch CI builds artifacts for review. PyPI displays the English package README. The searchable [Read the Docs manual](https://layouttk.readthedocs.io/) and versioned docs.rs guides use the same Markdown sources. The GitHub landing page also contains Simplified Chinese navigation.

## Select distribution channels

Before pushing a tag, run `python3 scripts/release.py tag v0.13.0 --targets` with the proposed version. The first line of `docs/release-notes/v<VERSION>.md` can be `<!-- release-targets: github -->` to publish the full GitHub download set only. The default without a marker, or with `<!-- release-targets: all -->`, also publishes to crates.io, PyPI and the MCP Registry. Check the scope against the intended destinations before pushing the tag.

A GitHub-only release keeps the platform tests, package dry run, local Rust documentation checks, homepage audit and SHA-256 validation. It skips registry uploads, registry audits and the online docs.rs check. Use the GitHub tag for versioned source and guides. The MCPB contains the five verified wheels. Its uv project resolves layouttk exclusively from the bundled directory. Other dependencies still use the configured index.

Test the extracted CLI and the shipped Rust engine with `python3 scripts/check_native_deps.py PATH_TO_BINARY` on the build host. The check reads all macOS slices, the Windows DLL import table or the Linux program headers and dynamic section. Run `python3 scripts/test_native_deps.py` to test the dependency rules.

## Prepare a version

1. Update Cargo.toml and Cargo.lock, the version in the public documentation URLs, and the English project metadata. Preserve attribution when updating dependencies or adapted material. Regenerate license notices with `python scripts/license_notices.py` when the locked dependency set changes.
2. Build the guides with `cargo doc --locked --no-deps` and run `python3 scripts/check_docs.py`. For Read the Docs, install `docs/requirements.txt`, run `python -m sphinx -W -b html docs/en target/sphinx`, then run `python scripts/build_chinese_docs.py target/sphinx` to add the Chinese manual. Install the release wheel and test the tutorial and recipes. Check the long description with `python -m twine check --strict dist/*`.
3. Require the five platform wheels, the source distribution, the Rust tests at the minimum supported version, the native desktop checks and the packaging dry run to pass on the release commit. Validate the proposed tag with `python3 scripts/release.py tag v0.13.0`, substituting the new version.
4. Push an annotated `v<VERSION>` tag for the verified commit. The tag runs the matrix again. For a full release, after all five standalone CLI packages and the native applications pass their checks, the Rust publish job compares its archive with the CI archive byte for byte before publishing. The Python publish job uses the wheels and sdist from that same run. It waits for the public guide links on docs.rs to serve the released documentation.
5. After the checks for the selected destinations pass, `audit-homepage` checks the live Python and CLI examples, canonical URLs, and language alternates on both homepage editions. Run `python3 scripts/check_docs.py --homepage` to check them locally. If they differ, check the site deployment and rerun the job after it completes. The `github-release` job attaches the verified Python wheels, source archives, standalone CLI packages, desktop archives, installers, offline kit, Skill, MCPB, server.json, npm tarball and SHA-256 manifest. It publishes notes from `docs/release-notes/v<VERSION>.md` when supplied. A rerun reuses assets with matching SHA-256 digests. Confirm the Read the Docs `stable` build, its English and Simplified Chinese entry points, and the live homepage copy and `llms.txt` links. [Read the Docs](https://layouttk.readthedocs.io/)

Before tagging, review both READMEs and both language editions for changes to installation, public APIs, CLI flags, limitations and examples. CI builds both HTML manuals and runs the English and Simplified Chinese introductory Python examples against the built wheel. Update the project homepage and `llms.txt` in the website repository when their copy or links are affected. The homepage uses the Python and CLI examples from the Simplified Chinese quick start. [Project homepage](https://zwh42.github.io/layouttk/) · [Website repository](https://github.com/zwh42/zwh42.github.io)

After the CLI archives appear, use their SHA-256 digests to update the project's Homebrew formula on the default branch. Verify the installed CLI version from the tap. To add CLI archives to an existing release, run the **Attach CLI to an existing release** workflow for its published version tag.

## Registry authentication

Both registries use GitHub OIDC for subsequent versions. The publisher registration uses repository `zwh42/layouttk`, workflow `release.yml`, and the appropriate GitHub environment (`pypi` or `crates-io`). The environments allow release tags. Only the publish jobs request write access to an ID token. A new PyPI name can be registered through a pending publisher. A crate needs an initial upload before its owner can register its trusted publisher. [PyPI publisher setup](https://docs.pypi.org/trusted-publishers/adding-a-publisher/) · [crates.io trusted publishing](https://blog.rust-lang.org/2025/07/11/crates-io-development-update-2025-07/)

Publish from `zwh42/layouttk` only. Before pushing a release tag, verify both trusted publisher registrations and the target commit. Keep existing release tags unchanged.

## Recover a partial publication

Check the first failing job and the registry's version-specific file list. After fixing an environment or registry configuration, rerun failed jobs in the original tagged run. The workflow accepts an existing crate only if the published digest matches the staged archive. PyPI can receive missing artifacts, and the final audit compares every expected SHA-256 with the registry. A different digest or a yanked file requires investigation. To change a public artifact or its README, increment the version. Rebuilding files for an existing version can produce a different digest. [Cargo publishing](https://doc.rust-lang.org/cargo/reference/publishing.html) · [PyPI file metadata](https://docs.pypi.org/api/json/) · [GitHub rerun behavior](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)

## Check the offline viewer

After changing the viewer, install the new wheel in a clean environment and
build the release CLI. With Playwright and its test browsers installed, run
`node scripts/check_viewer.cjs target/release/layouttk` from the repository
root. Repeat with `BROWSER=webkit`. The test opens local files, disables
clipboard access and checks that the copied layer pairs and DBU window work
in a real SVG export. It also checks small cells beyond 2⁵³ DBU. These tools
are only needed for testing.

For the optional Windows screenshot check, set `LAYOUTTK_UI_CAPTURE` to a
new empty folder before running `--smoke-test` on a bundled sample.
Each image contains the open layout. Use only public fixtures in CI.

## Check the offline kit and MCP release

Run `python scripts/package_skill.py --check` before packaging. The CLI and wheel both embed the same archive. After CI, download the tested desktop, CLI, wheel, sdist and crate artifacts into a fresh directory. On a host with Git, npm, uv, the matching wheel with its MCP extra, and both manuals built, run `python scripts/stage_release.py dist --docs target/sphinx`. The script checks the input set, tests a local npm install without network access, verifies the CLI's Skill, starts the read-only MCPB with the installed SDK and builds the offline ZIP. Run `python scripts/stage_release.py dist --check` on the final 30 assets. Verify `SHA256SUMS` separately.

After the GitHub release, the `mcp-registry` job verifies the public extension hash and registers `io.github.zwh42/layouttk` through GitHub OIDC. It can retry an identical active release. Run `python -I scripts/check_mcp.py dist/*.mcpb` after public PyPI availability, without `--wheels`. Check server discovery, version and permissions from an empty environment. The npm registry approval below remains separate from the downloadable tarball.

## Publish the npm CLI

Use the `layouttk-<version>.tgz` attachment from the release when available. Verify it against `SHA256SUMS`, set `archive` to its filename and start at `npm exec` below. Before approval, use `npm stage download STAGE_ID` in an empty directory and compare the bytes to the verified tarball.

To rebuild the tarball, place all five CLI archives and the verified `SHA256SUMS` from the GitHub release in `dist/cli`. Run these commands at the repository root with a fresh output directory. The script reads the version from Cargo.toml.

```sh
python3 scripts/package_npm.py dist/cli dist/npm
cd dist
archive=$(npm pack ./npm --ignore-scripts)
npm exec --yes --package="./$archive" -- layouttk --version
npm stage publish "./$archive" --access public
npm stage list
```

After validation, run `npm stage view STAGE_ID` with the returned stage ID. Check the version, tag and digest, then run `npm stage approve STAGE_ID` and complete two-factor authentication. Verify the public version and digest with `npm view layouttk version dist.shasum` and test `npx layouttk --version` in an empty directory.

## Verify uploads and reclaim build space

1. Record the release tag, commit and workflow run. Match the published versions and digests on GitHub Releases, crates.io, PyPI, npm and the MCP Registry. Check the installed Homebrew CLI, the Skill archive, both languages on the website and the stable manuals. Keep local builds if any required upload is pending, failed or unverified.
2. After all destinations match, identify this project's outputs from the build settings and the upload manifest. Check for tracked and open files first. Remove superseded installers, verified download copies, intermediate builds and project-only build caches. Keep source, signing material, shared caches, active files and any archives or debug symbols still needed for rollback or investigation.
3. Recheck free space and record the files skipped and why. For requested GitHub Actions cleanup, identify each artifact by repository, run, name and ID. Keep active runs' files and the latest successful build for each target. Preserve workflow history, tags and published Release files.
