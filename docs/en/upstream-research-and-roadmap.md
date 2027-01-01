# Upstream research and development roadmap

This study records the initial milestones. The [product roadmap](https://layouttk.readthedocs.io/en/latest/roadmap.html) covers the 0.5.1 baseline, remaining gaps and acceptance criteria for future work.

A common layout exchange task is to extract one cell and a few layers from a large design, then hand the result to another tool. A file can open successfully even if a port label has rotated, an array now overlaps itself, or a property has lost its type. That distinction shaped the layouttk acceptance tests. Each test checks the geometry, the cell hierarchy, and the metadata relevant to its use case.

This study uses gdspy 1.6.13, gdstk 1.0.2 and KLayout 0.30.14 as reference implementations. The observations and measurements below date to November 28, 2026. The roadmap distinguishes features delivered in the 0.1 series from experiments that still require evidence.

## What each upstream project contributed

| Project | Capabilities relevant to layouttk | Design consequence |
| --- | --- | --- |
| gdspy | Cell factories, polygon sets, variable-width paths, references, GDSII streaming, raw binary cells and an interactive viewer. | Preserve these workflows through explicit layout ownership. Distinguish polygon lettering from text labels and construction paths from GDSII PATH records. |
| gdstk | Efficient GDSII and OASIS I/O, repetitions on geometry and placements, native clipping, raw GDSII cells and typed OASIS properties. | Keep repetitions compact. Re-encode raw cells when a change of name, units or format invalidates their original context. |
| KLayout | A mature database API, hierarchical shape iteration, integer geometry, region operations and independent readers for both formats. | Use layer/datatype pairs and explicit traversal depth. Verify geometry with per-layer XOR and check metadata separately. |

The implementation references are gdspy’s library, polygon and path modules, gdstk’s layout reader, OASIS primitives and clipping code, and KLayout’s database documentation. The bundled vector glyphs derive from gdspy.Text. The Hobby spline implementation adapts the equations used by gdspy. Both upstream projects use the Boost Software License 1.0. [gdspy source](https://github.com/heitzmann/gdspy/tree/v1.6.13/gdspy) · [gdstk source](https://github.com/heitzmann/gdstk/tree/v1.0.2/src) · [KLayout database API](https://www.klayout.de/doc/programming/database_api.html)

## Migration decisions

- **Coordinates and rounding.** Stored coordinates use signed integer database units (DBU). The source DBU travels with the layout. Polygon drafts can retain fractional coordinates through several edits. Grid conversion has an explicit rounding policy.
- **Transforms and arrays.** gdspy reference rotations use degrees. gdstk reference rotations use radians. layouttk names degree-valued arguments `angle_deg`; the path construction language uses radians. Regular array step vectors and explicit placement offsets are expressed in the parent coordinate system.
- **Ownership.** A gdspy cell can register itself in a global current library. In layouttk the caller creates a named cell in a specific layout. Copying a definition, placing another instance, and importing a dependency tree are separate operations.
- **Queries and properties.** A bounded traversal can end at an unresolved placement. The caller chooses whether to obtain its bounds, descend further, or keep the reference. OASIS properties retain scope, order, value types, duplicate names and table identities where these affect meaning.

A real gdsfactory migration touched 125 files and included changes to label positions, arrays and inheritance. The public Python examples cover a parameterized cell, a photonic taper with directional ports, and a layer extraction that keeps dependencies. [gdsfactory migration](https://github.com/gdsfactory/gdsfactory/pull/833) · [Python workflows](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/python-workflows.md)

## Three discrepancies reproduced in upstream tools

| Experiment | Observation | Consequence for testing |
| --- | --- | --- |
| Write a rectangle spanning −2.5 to +2.5 DBU with the user unit and precision both set to 1 nm. Read the GDSII XY integers directly. | gdspy produced x coordinates −2 and +2; gdstk produced −3 and +3. The stored widths were 4 and 6 DBU. | Test positive and negative half-grid ties. Inspect stored coordinates when exact rounding matters. |
| Place six rectangles in a rotated 3 × 2 array. Add an OASIS named property and layer name. Convert GDSII to OASIS and back. | KLayout found two cells and six placements in each file. The per-layer XOR was empty and the area was 2,880,000 DBU². The named property and layer name survived in OASIS and disappeared on the upstream conversion back to GDSII. | Assert geometry, graph and metadata independently. Check representability before replacing the destination file. |
| Round-trip a 2-DBU-wide path from (3279, 5584) to (3280, 5584). Repeat the test at x = 0. | For the translated OASIS case, gdstk 1.0.2 reduced the two-point spine to one point during writing. KLayout rejected the output. The origin control and the GDSII cases passed. | Test one-DBU segments at several origins, verify the in-memory object after writing, and open the result with an independent reader. |

The same environment passed 99 upstream gdspy tests and 355 gdstk tests. Five Windows-specific cases were skipped on macOS. [gdspy rounding implementation](https://github.com/heitzmann/gdspy/blob/v1.6.13/gdspy/polygon.py#L193-L234) · [gdstk short-path report](https://github.com/heitzmann/gdstk/issues/277) · [gdstk test suite](https://github.com/heitzmann/gdstk/tree/v1.0.2/tests)

## Whole-library baseline

The SKY130 high-density standard-cell library contains 437 cells. Its GDSII input is 4,182,250 bytes with SHA-256 `15240e34c50e42419336c0f3f498aaeac1e1e403c62134c0eee088225b69dc13`. gdstk generated a 442,947-byte OASIS file at compression level 6. The measurements used an Apple M4, CPython 3.11.15 and NumPy 1.26.4. Each tool ran once to warm the cache, followed by seven fresh processes. Time covers reading into a complete in-memory model. Peak RSS includes the interpreter and imported modules. [Pinned SKY130 input](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/blob/8ba54e723175036fbe1a3541c7a1141cfc4f83b9/flow/platforms/sky130hd/gds/sky130_fd_sc_hd.gds)

| Reader | GDSII median time / peak RSS | OASIS median time / peak RSS |
| --- | ---: | ---: |
| gdspy 1.6.13 | 616.25 ms / 83.16 MiB | No OASIS reader |
| gdstk 1.0.2 | 46.98 ms / 50.20 MiB | 13.70 ms / 49.44 MiB |
| KLayout 0.30.14 | 12.27 ms / 60.89 MiB | 23.26 ms / 61.22 MiB |

Use the separate layer-filtering benchmark for multi-gigabyte workloads. It specifies the selected output, input distribution, compression, elapsed time and peak RSS. [Filtering benchmark](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/benchmarks.md)

## Format and implementation boundaries

**Sequential reading.** An OASIS reader updates modal fields, relative coordinates and repetition state before deciding whether to retain a shape. Name references can precede definitions. A CBLOCK has its own compressed extent; an ordinary byte offset cannot address an arbitrary shape inside it. Top-cell extraction retains the referenced definitions after decoding. [Upstream filtering discussion](https://github.com/heitzmann/gdstk/issues/280#issuecomment-2498940220)

**File representation.** GDSII output checks the signed 32-bit coordinate range, absolute path widths, text presentation and array endpoints. An AREF endpoint uses the count multiplied by the pitch. The last occupied position is one pitch earlier. OASIS path widths use integer half-widths, so a 3-DBU full width needs a finer grid for exact output. Geometry conversion, reinterpreting a DBU and resampling onto a new grid each have distinct semantics. [GDSII stream manual](https://bitsavers.trailing-edge.com/pdf/calma/GDS_II_Stream_Format_Manual_6.0_Feb87.pdf) · [Upstream AREF fix](https://github.com/heitzmann/gdstk/pull/334) · [Width regression](https://github.com/heitzmann/gdstk/pull/336)

**Hierarchy and editing.** A placement carries a target, transform and optional repetition. Figures and text can also repeat in OASIS. Compact arrays support efficient bounds and area queries. Flattening requires an explicit choice about instance properties that would lose their owner. Unsupported conversions report the affected field. File writes complete in a temporary file before replacement.

**Validation.** Compare filled material by layer, definitions and placements by structure, and labels and attributes by value and type. Raw GDSII fragments have a separate byte-level contract. Negative cases include truncated records, invalid lengths, cyclic references, missing modals, signature mismatches and resource limits. [KLayout XOR](https://www.klayout.de/doc/manual/xor.html) · [KLayout structure comparison](https://www.klayout.de/doc/manual/diff.html) · [OASIS reference corpus](https://github.com/KLayout/klayout/tree/a3319d37ba8b169c68d96a1dbf062480e832b934/testdata/oasis)

## Milestones and acceptance criteria

| Stage | Delivered scope or remaining condition |
| --- | --- |
| M0 · Reference cases | Fixed upstream versions, independent readers, half-grid and short-path regressions, rotated arrays and metadata loss cases. |
| M1 · GDSII and Python | Rust and Python readers and writers, unit inspection, binary cells, streaming writes, stored attributes and platform wheels. Tests cover widths, long polygons, text and arrays. |
| M2 · OASIS and filtered reads | Common geometry and placements, CBLOCK, name tables, properties, compact regular and irregular repetitions, modal reuse and signature validation. Filtered results are compared with a full read followed by selection. |
| M3 · Distribution and extraction | Rust crate and CLI, three Python wheel platforms, physical grid conversion, diagnostics, hierarchy-preserving extraction and measured large-file filtering. |
| M4 · Geometry and construction | Booleans, offsets, slicing, point containment, fracture, paths, curve interpolation, hierarchy queries and packed NumPy/PyTorch exchange. Grid-exact cases use per-layer XOR. Sampled curves require a stated tolerance. |
| M5 · Experimental MULTIGON | Deferred. Implementation requires an accessible, identified revision of SEMI P49 and an independently generated sample with known interpretation. |

For M5, verification would begin with control points, connectivity and closure, followed by independent native read/write tests. Polygon export would require a caller-specified error bound and a measurement of deviation on the destination grid. A vendor viewer’s support for displaying curves does not specify the wire format. [SEMI P49 catalogue](https://store-us.semi.org/products/p04900-semi-p49-specification-for-experimental-curvilinear-multigon-extension-to-semi-p39) · [KLayout curvilinear format discussion](https://www.klayout.de/forum/discussion/2193/curvilinear-oasis-format)

Priorities after the initial release are driven by reproducible inputs. A proposed optimization should report the input size, number of stored and logical objects, retained result, peak memory and comparison method. User reports behind these decisions are collected in the [community requirements](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/community-needs.md).
