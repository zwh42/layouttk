class Layouttk < Formula
  desc "GDSII and OASIS toolkit for offline layout processing"
  homepage "https://zwh42.github.io/layouttk/"
  version "0.4.1"
  license "MIT"

  on_macos do
    depends_on arch: :arm64
    depends_on macos: :big_sur
    url "https://github.com/zwh42/layouttk/releases/download/v0.4.1/layouttk-0.4.1-aarch64-apple-darwin.tar.gz"
    sha256 "94e6d9208784011398048815a2270bee0e6148aff86c5f25d50d9bcdc07ad2d3"
  end

  on_linux do
    depends_on arch: :x86_64
    url "https://github.com/zwh42/layouttk/releases/download/v0.4.1/layouttk-0.4.1-x86_64-unknown-linux-musl.tar.gz"
    sha256 "1fbe2c36c8c2f287fb74616f1287c0b0b9f1046f24e41213ca011cc30bd3f7c2"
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
    assert_path_exists share/"layouttk/skills/layouttk/SKILL.md"
  end
end
