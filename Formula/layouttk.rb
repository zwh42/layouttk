class Layouttk < Formula
  desc "GDSII and OASIS toolkit for offline layout processing"
  homepage "https://layouttk.readthedocs.io/"
  version "0.13.0"
  license "MIT"

  on_macos do
    depends_on macos: :big_sur

    on_arm do
      url "https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-aarch64-apple-darwin.tar.gz"
      sha256 "a52d1e36ec62045166c47ecc2822f5648b280d617fae17b4f92de40bf4a5bf00"
    end

    on_intel do
      url "https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-x86_64-apple-darwin.tar.gz"
      sha256 "346512808515b7a733bd0dde9a51ea952d7a5a4d927851b3864f24a78b6e21a0"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-aarch64-unknown-linux-musl.tar.gz"
      sha256 "bc4836b85c62e150bbdcf651dd0aaff0f0bf4ff81f8e58d4c86980f3f75211cb"
    end

    on_intel do
      url "https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-x86_64-unknown-linux-musl.tar.gz"
      sha256 "e81543b48489d64f6fdbc5b65ec8cba4eb3396981c0a4155b14dd74544fd9a39"
    end
  end

  def install
    bin.install "layouttk"
    (share/"layouttk").install "docs", "skills", "tests", "START.md"
    (share/"licenses/layouttk").install "LICENSE", "NOTICE", "THIRD-PARTY-LICENSES.txt", "licenses"
  end

  test do
    assert_equal "layouttk #{version}\n", shell_output("#{bin}/layouttk --version")
    assert_match "offset", shell_output("#{bin}/layouttk describe --json geometry offset")
    assert_match "Extract one layer", shell_output("#{bin}/layouttk guide --lang en")
    assert_match "JSONL", shell_output("#{bin}/layouttk batch --help")
    assert_match "--summary", shell_output("#{bin}/layouttk inventory --help")
    assert_path_exists share/"layouttk/skills/layouttk/SKILL.md"
    prompt = "3x2 rectangles on layer 7/0, size 80x40 nm, pitch 200x120 nm"
    assert_match(/"placed_shapes":\s*6\b/, shell_output("#{bin}/layouttk generate --prompt '#{prompt}'"))
    assets = share/"layouttk/skills/layouttk/assets"
    system bin/"layouttk", "generate", assets/"image-array.json",
           "--image", assets/"mona-lisa/mona-lisa.jpg", "-o", "portrait.oas"
    assert_path_exists testpath/"portrait.oas"
    system bin/"layouttk", "skill", "agent.zip"
    assert_path_exists testpath/"agent.zip"
    sample = share/"layouttk/tests/fixtures/public_layouts/openebl-mzi.oas"
    assert_match "EBeam_LukasChrostowski_MZI", shell_output("#{bin}/layouttk view scan #{sample} --format json")
    system bin/"layouttk", "view", "svg", sample, "splitter.svg", "--cell", "EBeam_LukasChrostowski_MZI",
           "--window=53000,121000,108000,151000", "--layer", "1/0", "--layer", "1/10", "--layer", "1/99", "--read-layers"
    assert_equal (share/"layouttk/docs/downloads/splitter/splitter.svg").read, (testpath/"splitter.svg").read
    system bin/"layouttk", "view", "3d", sample, "interferometer.html", "--layer", "1/0", "--read-layers"
    assert_match 'id="model"', (testpath/"interferometer.html").read
    assert_path_exists share/"layouttk/docs/en/_extra/asap7-3d.html"
  end
end
