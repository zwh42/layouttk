Check a layout handoff
======================

Use ``layouttk.handoff`` to check a GDSII or OASIS file against an explicit
process checklist. The receipt records the SHA-256 of the exact file bytes,
the grid, top cells and layer/type pairs. A complete receipt means that
the supplied checklist was satisfied. Foundry signoff remains external.

Install the package with ``python -m pip install --find-links https://github.com/zwh42/layouttk/releases/expanded_assets/v0.12.0 "layouttk==0.12.0"`` on
Python 3.11 or later. Run this synthetic example in an empty directory.
It creates a small layout and models a failed external check.

.. code-block:: python

   import hashlib
   import json
   from layouttk import Layer, Layout, Region, handoff

   mask = Layout("DEMO", dbu_nm=1)
   mask.add_cell("TOP").add_region(Region.box((0, 0), (100, 50)), layer=Layer(7))
   mask.write("demo.oas")
   policy = dict(
       process="Demo", pdk_revision="A",
       top="TOP", dbu_nm=1, allowed_layers=[(7, 0)],
       checks={"DRC": "D1", "LVS": None},
   )
   initial = handoff.manifest("demo.oas", **policy)
   assert initial["checks"] == {"DRC": "missing", "LVS": "not_applicable"}

   result = handoff.Evidence(
       top="TOP", layout_sha256=initial["layout"]["sha256"],
       rule_revision="D1", status="failed",
       report_sha256=hashlib.sha256(b"Demo report: width violation").hexdigest(),
   )
   receipt = handoff.manifest("demo.oas", **policy, evidence={"DRC": result})
   assert receipt["checks"]["DRC"] == "failed"
   assert not handoff.verify("demo.oas", json.loads(json.dumps(receipt)))

Reading the receipt
-------------------

* ``manifest`` reads the whole layout with the Rust decoder and hashes the
  file separately. Use a stable file. Missing files and decoding errors
  raise exceptions. ``top`` must be a root. ``dbu_nm`` is nanometres per DBU
  with relative tolerance 10⁻¹². The allowed pairs cover every cell in
  the file, including text layers and other roots. Inspect ``problems`` and
  ``unexpected_layers`` when the file differs from the policy.
* Supply a nonempty mapping of check names to required rule revisions.
  Use ``None`` only when the receiving process explicitly excludes a check.
  Missing evidence yields ``missing``. A different top, layout digest or rule
  revision yields ``stale``. Matching evidence carries its declared ``passed``
  or ``failed`` status. Only ``passed`` and ``not_applicable`` satisfy a check.
* For real reports, obtain the input layout digest, top and revision from
  the original verification run. Supply both SHA-256 digests as lowercase
  hex. ``verify(path, receipt)`` recomputes a trusted receipt and returns
  false for an incomplete checklist or changed file. It does not execute
  verification tools, authenticate the receipt, or read external reports.
  Independently validate the policy and compare each attached report's
  digest with its ``report_sha256`` before accepting the delivery.
