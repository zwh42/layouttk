class Layouttk < Formula
  desc "GDSII and OASIS toolkit for offline layout processing"
  homepage "https://layouttk.readthedocs.io/"
  version "0.8.0"
  license "MIT"

  on_macos do
    depends_on arch: :arm64
    depends_on macos: :big_sur
    url "https://github.com/nanoOPC/layouttk/releases/download/v0.8.0/layouttk-0.8.0-aarch64-apple-darwin.tar.gz"
    sha256 "5bcfa6b6373fd5f04e9868bcc53f90553f6e66ae8899533f8f24ef3c922c3cc4"
  end

  on_linux do
    depends_on arch: :x86_64
    url "https://github.com/nanoOPC/layouttk/releases/download/v0.8.0/layouttk-0.8.0-x86_64-unknown-linux-musl.tar.gz"
    sha256 "3bc3e622de345581baedf935ad93b6943068914329cc7d3a52240eaa1c307a1f"
  end

  def install
    bin.install "layouttk"
    (share/"layouttk").install "docs", "skills"
    (share/"licenses/layouttk").install "LICENSE", "NOTICE", "THIRD-PARTY-LICENSES.txt", "licenses"
  end

  test do
    assert_equal "layouttk #{version}\n", shell_output("#{bin}/layouttk --version")
    assert_match "offset", shell_output("#{bin}/layouttk describe --json geometry offset")
    assert_match "Extract one layer", shell_output("#{bin}/layouttk guide --lang en")
    assert_match "JSONL", shell_output("#{bin}/layouttk batch --help")
    assert_match "--summary", shell_output("#{bin}/layouttk inventory --help")
    assert_path_exists share/"layouttk/skills/layouttk/SKILL.md"
  end
end
