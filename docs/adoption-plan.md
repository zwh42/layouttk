# Introducing layouttk to its first users

Start with engineers who already have a GDSII or OASIS file and need a small, independently verifiable result. The first demonstration should take a layer out of a hierarchical design, retain its references, and open the output in KLayout. A prospective user can assess the result without rewriting a design flow.

| Audience | Demonstration | Evidence the reader can reproduce | Proposed channel |
| --- | --- | --- | --- |
| Mask data and chip integration engineers | Extract layer 1/0 from the pinned IHP I/O library | Input SHA-256, retained polygon and reference counts, gdstk comparison and peak RSS | A worked technical note for KLayout users interested in selective reading. [User discussion](https://www.klayout.de/forum/discussion/2861/reading-huge-oasis-oom) |
| Photonics designers maintaining gdspy scripts | Port one taper with directional labels and check a reflected instance | Cell factory, port positions, port angles and recursive layer XOR | A migration example for the gdsfactory community, with a request for a small, sharable edge case. [Community channels](https://github.com/gdsfactory/gdsfactory#community) |
| Python and Rust users building analysis pipelines | Transfer packed integer contours between NumPy, PyTorch and a Rust-backed layout | Shapes, dtype, copy policy and a test that mutating the tensor leaves the inserted shape intact | A short Python cookbook entry and a Rust example linked from the respective package descriptions. [Python workflows](en/python-workflows.md) |

## First month

1. **Week one — make the first run reproducible.** Use the public, versioned beginner guide and the PyPI wheel. Ask three volunteers with different operating systems to reach the first visible rectangle from a clean environment. Record the failed step, exact command and time to first verified output.
2. **Week two — publish one reproducible measurement.** Use the 71 MB public IHP file for the main walkthrough. Report input and output counts, machine and independent check. Put the 1 GiB synthetic result in a separate section with its generator and retained fraction. Both sides of that timing comparison run layouttk. [Benchmark protocol](en/benchmarks.md)
3. **Week three — seek feedback on a specific workflow.** The maintainer can share a suitable example in one community that already discusses the problem. Prefer a technical discussion with a reusable answer. Ask for a redistributable minimal layout, expected units, cell and layer, and an independently observed discrepancy. Credit upstream maintainers and contributors.
4. **Week four — use the findings to choose the next recipe.** Proposed pilot targets are three completed first runs, two independent reproductions of an extraction, and one external workload with a verifiable result. Track unanswered installation failures separately. Registry download counts include automated traffic and cannot establish successful use.

## Access and support

The repository is currently private. For outreach, use the public package, English docs.rs guides, and the versioned source distribution containing the benchmark script. Before inviting issues or pull requests, provide a feedback address or discussion venue that the maintainer has chosen to monitor. A change to repository visibility is a separate maintainer decision. No public account, announcement or solicitation is required for the pilot materials themselves.
