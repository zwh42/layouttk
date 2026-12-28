class Layouttk < Formula
  desc "GDSII and OASIS toolkit for offline layout processing"
  homepage "https://layouttk.readthedocs.io/"
  version "0.10.0"
  license "MIT"

  on_macos do
    depends_on macos: :big_sur

    on_arm do
      url "https://github.com/zwh42/layouttk/releases/download/v0.10.0/layouttk-0.10.0-aarch64-apple-darwin.tar.gz"
      sha256 "3af861eb95cec3b124b79324206474d5bd560c993a28bae7791fc5b3331e86df"
    end

    on_intel do
      url "https://github.com/zwh42/layouttk/releases/download/v0.10.0/layouttk-0.10.0-x86_64-apple-darwin.tar.gz"
      sha256 "7c0211dcfab512110322b9785d939670aa677dd5589c5e04dee7544c1e648273"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/zwh42/layouttk/releases/download/v0.10.0/layouttk-0.10.0-aarch64-unknown-linux-musl.tar.gz"
      sha256 "c184b9fdc5213fedaaee4334af1475d5de6552bf863e83d5a9b9334f41b5c267"
    end

    on_intel do
      url "https://github.com/zwh42/layouttk/releases/download/v0.10.0/layouttk-0.10.0-x86_64-unknown-linux-musl.tar.gz"
      sha256 "70059273f661d56ea85a1515f1dc0c7d8e00dd2a279629d8bffca306d080f96f"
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
