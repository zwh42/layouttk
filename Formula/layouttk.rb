class Layouttk < Formula
  desc "GDSII and OASIS toolkit for offline layout processing"
  homepage "https://layouttk.readthedocs.io/"
  version "0.12.0"
  license "MIT"

  on_macos do
    depends_on macos: :big_sur

    on_arm do
      url "https://github.com/zwh42/layouttk/releases/download/v0.12.0/layouttk-0.12.0-aarch64-apple-darwin.tar.gz"
      sha256 "426195f3815791935f5cf116f2b3924970adc46986d1923bd8f0caec8df7d27f"
    end

    on_intel do
      url "https://github.com/zwh42/layouttk/releases/download/v0.12.0/layouttk-0.12.0-x86_64-apple-darwin.tar.gz"
      sha256 "38c445a5cb254e6e9d088fc5ead9264e00b5006f115557be8e9dddeeb7f137c3"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/zwh42/layouttk/releases/download/v0.12.0/layouttk-0.12.0-aarch64-unknown-linux-musl.tar.gz"
      sha256 "e51828da5ba7d6592d489793c17e1d10295ab565fa52a44ede4f1a94b9bc3ba8"
    end

    on_intel do
      url "https://github.com/zwh42/layouttk/releases/download/v0.12.0/layouttk-0.12.0-x86_64-unknown-linux-musl.tar.gz"
      sha256 "d5704d1110da4af64c85b3f256d34910ecf9107924ae92bc9b87d194873ca264"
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
  end
end
