class Layouttk < Formula
  desc "GDSII and OASIS toolkit for offline layout processing"
  homepage "https://zwh42.github.io/layouttk/"
  version "0.3.1"
  license "BSL-1.0" # License of the v0.3.1 archives pinned below.

  on_macos do
    depends_on arch: :arm64
    depends_on macos: :big_sur
    url "https://github.com/zwh42/layouttk/releases/download/v0.3.1/layouttk-0.3.1-aarch64-apple-darwin.tar.gz"
    sha256 "479726dd8aa2b6e11e37f479645de931562ef73dae37308c8b102bd71bbffc14"
  end

  on_linux do
    depends_on arch: :x86_64
    url "https://github.com/zwh42/layouttk/releases/download/v0.3.1/layouttk-0.3.1-x86_64-unknown-linux-musl.tar.gz"
    sha256 "f5e3356132b744398946d17774364fe3de67c027735be07eeb48dd63c1dc3613"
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
    assert_path_exists share/"layouttk/skills/layouttk/SKILL.md"
  end
end
