核对版图交付清单
================

用 ``layouttk.handoff`` 按指定工艺的检查项核对 GDSII 或 OASIS 文件。
清单记录原文件字节的 SHA-256、物理网格、顶层单元和图层用途对。
``complete`` 为真只表示满足所给清单的要求。流片签核仍由外部流程完成。

在 Python 3.11 或更高版本中运行 ``python -m pip install "layouttk==0.6.0"``，然后在空目录中运行以下示例。示例生成一份微型版图，模拟一次外部检查失败。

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

如何判断结果
------------

* ``manifest`` 用 Rust 解码器读入全部版图，再单独计算摘要。检查期间请保持文件稳定。
  文件不存在或解码失败会抛出异常。``top`` 必须是根单元。
  ``dbu_nm`` 为每个 DBU 对应的纳米数，比较时采用 10⁻¹² 的相对容差。
  允许的层号和用途号覆盖文件中所有单元，包括文字层和其他顶层使用的图层。
  文件不符合要求时，查看 ``problems`` 和 ``unexpected_layers``。
* ``checks`` 至少列出一项，键为检查名称，值为所需的规则版本。
  只有接收方明确规定某项不适用时才填 ``None``。未提供证据时显示 ``missing``。
  顶层、版图摘要或规则版本不匹配时显示 ``stale``。
  匹配时保留报告声明的 ``passed`` 或 ``failed``。
  只有 ``passed`` 和 ``not_applicable`` 满足对应的检查要求。
* 实际交付时，从原始验证任务取得输入版图摘要、顶层和规则版本。
  两个 SHA-256 摘要均用小写十六进制填写。
  ``verify(path, receipt)`` 根据可信清单重新核对，检查项未满足或文件改变时返回假。
  它不会运行外部验证程序、鉴别清单真伪或读取外部报告。
  接收前请独立复核工艺要求，并检查所附报告的摘要是否与各项 ``report_sha256`` 一致。

核对报告附件（开发分支）
--------------------------

从 ``codex/desktop-editing`` 构建 Python 包后，接收方可单独提供交付要求和各项报告的文件路径。
接着上例，模拟重新运行 DRC 并获得一份通过报告，再替换报告内容。

.. code-block:: python

   from dataclasses import replace
   from pathlib import Path

   report = Path("demo.drc")
   report.write_bytes(b"Demo DRC passed")
   passed = replace(result, status="passed",
                    report_sha256=hashlib.sha256(report.read_bytes()).hexdigest())
   receipt = handoff.manifest("demo.oas", **policy, evidence={"DRC": passed})

   def receive():
       return handoff.verify_delivery(
           "demo.oas", receipt, reports={"DRC": report}, **policy
       )

   assert receive()["complete"]
   report.write_bytes(b"Different report")
   assert receive()["reports"] == {"DRC": "mismatch"}
   assert not receive()["complete"]

请使用可信清单，按接收方要求独立填写 ``policy``。函数仅打开调用方指定的路径。
``policy_matches`` 表示工艺和检查要求一致，``receipt_matches`` 表示按这些要求重新生成的整份清单一致。
判断总体结果请看 ``complete``，它还会核对各项检查状态和实际报告的文件摘要。

必需附件会显示为 ``matched``（摘要匹配）、``mismatch``（摘要不同）、
``missing``（未提供路径或文件不存在）或 ``no_digest``（有附件但缺少证据记录）。
多余的附件或证据标为 ``unexpected``。只有 ``matched`` 满足对应的附件要求。
输入格式有误、文件不可读或核对期间文件发生变化可能引发异常。摘要核对无法确认报告签发方身份或判断报告内容。
