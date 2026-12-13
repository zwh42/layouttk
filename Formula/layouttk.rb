class Layouttk < Formula
  desc "GDSII and OASIS toolkit for offline layout processing"
  homepage "https://layouttk.readthedocs.io/"
  version "0.6.0"
  license "MIT"

  on_macos do
    depends_on arch: :arm64
    depends_on macos: :big_sur
    url "https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-0.6.0-aarch64-apple-darwin.tar.gz"
    sha256 "d18002817e2ddcdd5dfbdf0aa823552fea5cdfffcdfc54e9f5b4106ecb4cdd32"
  end

  on_linux do
    depends_on arch: :x86_64
    url "https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-0.6.0-x86_64-unknown-linux-musl.tar.gz"
    sha256 "c6f2f9ae07697c506cd30b67957a88281387f3c15483c3ef8e832adc4afc4056"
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
