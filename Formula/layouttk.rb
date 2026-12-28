class Layouttk < Formula
  desc "GDSII and OASIS toolkit for offline layout processing"
  homepage "https://layouttk.readthedocs.io/"
  version "0.11.0"
  license "MIT"

  on_macos do
    depends_on macos: :big_sur

    on_arm do
      url "https://github.com/zwh42/layouttk/releases/download/v0.11.0/layouttk-0.11.0-aarch64-apple-darwin.tar.gz"
      sha256 "f2d41c277136965aa7b422dd5b783ef56e3b7cc1aaa6dae59535d3d6a0cf4b4d"
    end

    on_intel do
      url "https://github.com/zwh42/layouttk/releases/download/v0.11.0/layouttk-0.11.0-x86_64-apple-darwin.tar.gz"
      sha256 "4e2243c7ffd959ebc90894f2408e15057bb5bf6732b2feeca5acafc276d13e25"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/zwh42/layouttk/releases/download/v0.11.0/layouttk-0.11.0-aarch64-unknown-linux-musl.tar.gz"
      sha256 "1d7b552b8f1cf9c3f827523c76e470a99e1020ba1dc87a00cc404099c19df00c"
    end

    on_intel do
      url "https://github.com/zwh42/layouttk/releases/download/v0.11.0/layouttk-0.11.0-x86_64-unknown-linux-musl.tar.gz"
      sha256 "34827fd72d4c1ad39e986349924a6bf240f6f24526ffe53e684e21f6cf11f8dc"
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
    system bin/"layouttk", "skill", "agent.zip"
    assert_path_exists testpath/"agent.zip"
    sample = share/"layouttk/tests/fixtures/public_layouts/openebl-mzi.oas"
    assert_match "EBeam_LukasChrostowski_MZI", shell_output("#{bin}/layouttk view scan #{sample} --format json")
    system bin/"layouttk", "view", "svg", sample, "splitter.svg", "--cell", "EBeam_LukasChrostowski_MZI",
           "--window=53000,121000,108000,151000", "--layer", "1/0", "--layer", "1/10", "--layer", "1/99", "--read-layers"
    assert_equal (share/"layouttk/docs/downloads/splitter/splitter.svg").read, (testpath/"splitter.svg").read
  end
end
