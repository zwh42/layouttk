class Layouttk < Formula
  desc "GDSII and OASIS toolkit for offline layout processing"
  homepage "https://layouttk.readthedocs.io/"
  version "0.9.0"
  license "MIT"

  on_macos do
    depends_on arch: :arm64
    depends_on macos: :big_sur
    url "https://github.com/nanoOPC/layouttk/releases/download/v0.9.0/layouttk-0.9.0-aarch64-apple-darwin.tar.gz"
    sha256 "1e9378c05bb0e998ff6fe6aadf472b8c7ab6b73a8a4a5e6d7b324d754b2f6a3c"
  end

  on_linux do
    depends_on arch: :x86_64
    url "https://github.com/nanoOPC/layouttk/releases/download/v0.9.0/layouttk-0.9.0-x86_64-unknown-linux-musl.tar.gz"
    sha256 "3c6a92c4a943bc40cf846d1c5c448dba6e0a7f263f974f202e6992ce3d1e382f"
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
