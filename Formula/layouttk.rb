class Layouttk < Formula
  desc "GDSII and OASIS toolkit for extraction, verification, and clipping"
  homepage "https://zwh42.github.io/layouttk/"
  version "0.2.0"
  license "BSL-1.0"

  on_macos do
    depends_on arch: :arm64
    depends_on macos: :big_sur
    url "https://github.com/zwh42/layouttk/releases/download/v0.2.0/layouttk-0.2.0-aarch64-apple-darwin.tar.gz"
    sha256 "245d4726c0275106ae412d1c909893ff0a5c0d611cf3d724bde2b0a4d5dc250d"
  end

  on_linux do
    depends_on arch: :x86_64
    url "https://github.com/zwh42/layouttk/releases/download/v0.2.0/layouttk-0.2.0-x86_64-unknown-linux-musl.tar.gz"
    sha256 "b2d68f91ff42db432a74266be2a72c46a7f0b583df5081404646b0ae89ebbbcd"
  end

  def install
    bin.install "layouttk"
    (share/"licenses/layouttk").install "LICENSE", "NOTICE", "THIRD-PARTY-LICENSES.txt", "licenses"
  end

  test do
    assert_equal "layouttk #{version}\n", shell_output("#{bin}/layouttk --version")
  end
end
