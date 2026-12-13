class Layouttk < Formula
  desc "GDSII and OASIS toolkit for offline layout processing"
  homepage "https://layouttk.readthedocs.io/"
  version "0.7.0"
  license "MIT"

  on_macos do
    depends_on arch: :arm64
    depends_on macos: :big_sur
    url "https://github.com/nanoOPC/layouttk/releases/download/v0.7.0/layouttk-0.7.0-aarch64-apple-darwin.tar.gz"
    sha256 "dca721bc4e56173621e6bb4c0a934eb274308d8be071b53cd9148ecef1c0692e"
  end

  on_linux do
    depends_on arch: :x86_64
    url "https://github.com/nanoOPC/layouttk/releases/download/v0.7.0/layouttk-0.7.0-x86_64-unknown-linux-musl.tar.gz"
    sha256 "976e57cce51deb0e5ffd46d99f36297ec70fcbb9fab02a10df4611bf46e83f1c"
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
