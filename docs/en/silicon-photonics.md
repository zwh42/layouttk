# Silicon photonics layout and handoff

This review traces practical issues from GDSFactory, KFactory, SiEPIC, KLayout, a public foundry submission guide and Tidy3D to the layout data that a Python or batch workflow needs. The cases were selected for a described workflow, discrepancy or exchange requirement. They are examples of failure modes, with no estimate of how frequently the failures occur.

## Port semantics survive only where the source encodes them

GDSFactory users asked how to recover ports from a file, reported missing ports on all-angle components, and found a taper whose geometry ended at a width different from the declared output port. SiEPIC documents a different contract in which PinRec paths and labels carry optical recognition and DevRec bounds the device. An optical port needs name, position, orientation, width and layer or cross-section identity. A valid mask XOR can coexist with corrupted or lost port information. [Port metadata](https://github.com/gdsfactory/gdsfactory/discussions/3379) · [All-angle ports](https://github.com/gdsfactory/gdsfactory/issues/4783) · [Taper width report](https://github.com/gdsfactory/gdsfactory/issues/4899) · [SiEPIC component conventions](https://github.com/SiEPIC/SiEPIC-Tools/wiki/Component-and-PCell-Layout)

For layouttk, preserve source text and representable properties in hierarchy-preserving extraction. Include pin recognition layers explicitly alongside mask layers. Keep a separate check for port geometry and metadata. A future adapter should declare the source convention and report unresolved ports. Acceptance covers a reflected taper and a non-cardinal placement, with a known expected port center, orientation and terminal width. Check the endpoints as well as the independent per-layer XOR. [Photonic exchange example](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/python-workflows.md)

## Quantization is visible at narrow gaps and angled joins

GDSFactory documents virtual cells and off-grid connections at arbitrary angles. SiEPIC has a reported S-bend failure. Optical layout workflows need to preserve both tightly spaced geometry and a continuous interface across a bend-to-straight or taper join. Coordinate snap and curve chord tolerance can affect those two checks differently. GDSII/OASIS coordinates, the foundry manufacturing grid and the design sampling tolerance are separate input settings. [Off-grid geometry](https://gdsfactory.com/plus/build-pdk/non_manhattan/) · [SiEPIC S-bend report](https://github.com/SiEPIC/SiEPIC-Tools/issues/242) · [Photonic design workflow](https://doi.org/10.1002/lpor.201700237)

Use the existing integer-grid Clipper2 operations for mask algebra. Keep the analytic or draft geometry through the design transforms and set an explicit tolerance when sampling. The regression target is a ring and a coupler with a known gap in DBU, a thin slot or hole, and a waveguide join at a non-cardinal angle. Measure the final gap, width and join after independent read-back, and check that export Fracture and OASIS compression preserve the intended mask. Use a case-specific tolerance for analytic curves. [Clipper2 geometry](https://www.angusj.com/clipper2/Docs/Overview.htm)

## Device simulation needs a layer stack in addition to a layout

GDSFactory defines process layers and stack geometry separately. Tidy3D's GDS import selects a layer and datatype and needs extrusion bounds, with additional options such as sidewall angle. A simulation-ready extraction must carry dimensions, the top and ROI, the layer mapping, and the corresponding process definition supplied by the caller. A two-dimensional stream file alone cannot supply those process parameters. [GDSFactory layer stack](https://gdsfactory.github.io/gdsfactory/notebooks/03_layer_stack/) · [Tidy3D GDS import](https://docs.flexcompute.com/projects/tidy3d/en/stable/api/_autosummary/tidy3d.Geometry.from_gds.html)

A practical handoff is a small, independently verified multi-layer taper or ring clip with a sidecar from the user's PDK or simulator. Check the same two etch layers, source grid, simulation units and interface position. Existing file clipping returns filled material. Deliver port data through a separate source convention or a source-preserving extraction.

## Reticle delivery and optical test add constraints

Fiber-array routing can change after an automatic taper insertion. SiEPIC users have asked for multiple fiber targets per component. The CORNERSTONE Ge-on-Si MPW-6 guide illustrates that die placement and edge interfaces depend on submission-specific rules. Preserve measurement labels and optical references during hierarchy-preserving output. Keep the reticle and die coordinate frames explicit for window operations. Apply design rules using the foundry's designated deck. [Fiber array report](https://github.com/gdsfactory/gdsfactory/issues/4066) · [Multiple fiber targets](https://github.com/SiEPIC/SiEPIC-Tools/issues/159) · [CORNERSTONE submission guide](https://www.cornerstone.sotonfab.co.uk/wp-content/uploads/2025/07/CORNERSTONE-GeonSi-MPW-6-Design-Guidelines.pdf)

| Priority | layouttk deliverable | Independent check |
| --- | --- | --- |
| First | Same-grid inventory, extraction and verification of a hierarchical taper or test cell | Check mask XOR, hierarchy, label direction and typed properties separately. |
| Next | File-window crop for a multi-layer device and a dense grating, with source frame and DBU in the handoff | Compare each selected layer to a KLayout clip, including a gap, an empty window and a slit crossing a boundary. |
| After adoption | Explicit adapters for a selected PinRec or port metadata contract and a process-stack sidecar | Round-trip names, type, width, orientation and layer identity in the originating tool. |
| Evidence needed | Dedicated layout-driven connectivity, foundry-specific rule checks or native curvilinear exchange | Require a versioned source contract and independently generated validation samples. |
