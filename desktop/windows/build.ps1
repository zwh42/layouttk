[CmdletBinding()]
param(
    [switch] $Run,
    [string] $Path
)

$ErrorActionPreference = 'Stop'
$root = Resolve-Path (Join-Path $PSScriptRoot '../..')
if ($Path) { $Path = (Resolve-Path -LiteralPath $Path).Path }
$env:DOTNET_GENERATE_ASPNET_CERTIFICATE = 'false'
$env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'
Push-Location $root
try {
    cargo build --locked --release --manifest-path desktop/engine/Cargo.toml
    if ($LASTEXITCODE -ne 0) { throw 'The Rust engine build failed.' }
    if (!(Test-Path desktop/engine/target/release/layouttk-engine.exe)) {
        throw 'Expected the native Windows Rust engine in desktop/engine/target/release. Check CARGO_TARGET_DIR.'
    }
    $metadata = cargo metadata --no-deps --locked --format-version 1 | ConvertFrom-Json
    $version = ($metadata.packages | Where-Object { $_.name -eq 'layouttk' }).version
    if (!$version) { throw 'Cannot determine layouttk version from Cargo.toml.' }
    dotnet publish desktop/windows/Layouttk.csproj -c Release -r win-x64 --self-contained true -o target/windows -warnaserror "-p:Version=$version"
    if ($LASTEXITCODE -ne 0) { throw 'The Windows application build failed.' }
    $dest = Join-Path $root 'target/windows'
    if (!(Test-Path "$dest/layouttk-engine.exe")) { throw 'The published engine is missing.' }
    New-Item -ItemType Directory -Force -Path "$dest/examples/licenses" | Out-Null
    Copy-Item tests/fixtures/public_layouts/openebl-mzi.oas "$dest/examples"
    Copy-Item tests/fixtures/public_layouts/licenses/SiEPIC-MIT.txt "$dest/examples/licenses"
    Copy-Item tests/fixtures/public_layouts/sky130-inv.gds "$dest/examples"
    Copy-Item tests/fixtures/public_layouts/licenses/SKY130-Apache-2.0.txt "$dest/examples/licenses"
    Copy-Item docs/downloads/vertex/change.lyrdb,docs/downloads/vertex/CHANGES.txt,docs/downloads/splitter/ports.lyp "$dest/examples"
    Copy-Item docs/en/layout-exchange.md "$dest/layout-exchange.en.md"
    Copy-Item docs/zh-CN/layout-exchange.md "$dest/layout-exchange.zh-CN.md"
    Copy-Item tests/fixtures/public_layouts/README.md "$dest/examples"
    Copy-Item LICENSE,NOTICE,THIRD-PARTY-LICENSES.txt $dest
    New-Item -ItemType Directory -Force -Path "$dest/licenses" | Out-Null
    Copy-Item licenses/* "$dest/licenses"
    if ($Run) {
        if ($Path) { & "$dest/Layouttk.exe" $Path }
        else { & "$dest/Layouttk.exe" }
    }
} finally {
    Pop-Location
}
