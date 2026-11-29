class Layouttk < Formula
  desc "GDSII and OASIS toolkit for offline layout processing"
  homepage "https://zwh42.github.io/layouttk/"
  version "0.3.0"
  license "BSL-1.0"

  on_macos do
    depends_on arch: :arm64
    depends_on macos: :big_sur
    url "https://github.com/zwh42/layouttk/releases/download/v0.3.0/layouttk-0.3.0-aarch64-apple-darwin.tar.gz"
    sha256 "08f94ef5b30a1dc47723ff664de176fcb5225883a7afcf4eb0264229c9fa4256"
  end

  on_linux do
    depends_on arch: :x86_64
    url "https://github.com/zwh42/layouttk/releases/download/v0.3.0/layouttk-0.3.0-x86_64-unknown-linux-musl.tar.gz"
    sha256 "cc552960aea72901c325d14a923d1ccc873921e0fcc8c426113ee606005d5df5"
  end

  def install
    bin.install "layouttk"
    (share/"layouttk").install "docs", "skills"
    (share/"licenses/layouttk").install "LICENSE", "NOTICE", "THIRD-PARTY-LICENSES.txt", "licenses"
  end

  test do
    assert_equal "layouttk #{version}\n", shell_output("#{bin}/layouttk --version")
    assert_match "geometry", shell_output("#{bin}/layouttk describe --json")
    assert_path_exists share/"layouttk/skills/layouttk/SKILL.md"
  end
end
