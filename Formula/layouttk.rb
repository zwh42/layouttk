class Layouttk < Formula
  desc "GDSII and OASIS toolkit for offline layout processing"
  homepage "https://zwh42.github.io/layouttk/"
  version "0.5.0"
  license "MIT"

  on_macos do
    depends_on arch: :arm64
    depends_on macos: :big_sur
    url "https://github.com/zwh42/layouttk/releases/download/v0.5.0/layouttk-0.5.0-aarch64-apple-darwin.tar.gz"
    sha256 "becbbc29042dda9bf2fec9e7b0af08b3c1769eed14e12be8dda4772dc1327111"
  end

  on_linux do
    depends_on arch: :x86_64
    url "https://github.com/zwh42/layouttk/releases/download/v0.5.0/layouttk-0.5.0-x86_64-unknown-linux-musl.tar.gz"
    sha256 "fcef471ff60a4ad884b18d4c11443e885d85dc790070e0e9094f970fc5fae378"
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
