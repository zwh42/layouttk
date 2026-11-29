# Public layout fixtures · 公开版图测试数据

These inputs are byte-for-byte upstream layouts after decompression. The SHA-256 values are for the uncompressed layout streams. The links point to the exact source revisions and the accompanying license texts are reproduced in [licenses/](licenses/). Tests use these files offline.

解压后，这些文件与上游版图逐字节一致。SHA-256 对应解压后的版图流。下表链接固定到具体上游提交，[licenses/](licenses/) 收录对应许可。测试可离线运行。

| Local file / 本地文件 | Upstream file / 上游文件 | License / 许可 |
| --- | --- | --- |
| `openebl-mzi.oas` | [Lukas Chrostowski's SiEPIC openEBL 2024-10 Mach–Zehnder interferometer](https://github.com/SiEPIC/openEBL-2024-10/blob/090cd97ceaf7805570ad756166686133b5eefe04/submissions/EBeam_LukasChrostowski_MZI.oas) | [MIT](licenses/SiEPIC-MIT.txt) |
| `asap7-stdcell.gds.gz` | [ASU/Arm ASAP7 7.5-track regular-Vt standard cells, version 28](https://github.com/The-OpenROAD-Project/asap7sc7p5t_28/blob/97f13d43256d3c43e76688d90e6d4f708669351c/GDS/asap7sc7p5t_28_R_220121a.gds) | [BSD-3-Clause](licenses/ASAP7-BSD-3-Clause.txt) |
| `sky130-inv.gds` | [Google/SkyWater SKY130 high-density inverter](https://github.com/google/skywater-pdk-libs-sky130_fd_sc_hd/blob/ac7fb61f06e6470b94e8afdf7c25268f62fbd7b1/cells/inv/sky130_fd_sc_hd__inv_1.gds) | [Apache-2.0](licenses/SKY130-Apache-2.0.txt) |
| `ihp-stdcell.gds.gz` | [IHP SG13G2 standard-cell library](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13g2/libs.ref/sg13g2_stdcell/gds/sg13g2_stdcell.gds) | [Apache-2.0](licenses/IHP-Apache-2.0.txt) |
| `caravel-wrapper.gds.gz` | [Efabless Caravel empty user-project wrapper for SKY130](https://github.com/efabless/caravel/blob/27cbe49c90ba5362ad52c9968dd98e035c30c74f/gds/user_project_wrapper_empty.gds.gz) | [Apache-2.0](licenses/Caravel-Apache-2.0.txt) |

```text
36bc5e6a23e9fbc09bb954877cb412f35b7960de0d886365bfd3a794c5ed474c  openebl-mzi.oas
7f547af43228a2da54bfa66753425bf2edcc6a4aad24a9187f86cef4bdb21a5e  asap7-stdcell.gds
18a9cfa399957c7c7b5fc75175e03fc921d56ecc6b8de8fae34ba301bb7914c4  sky130-inv.gds
ab9f2802c78935d4463093c24860f9d3f244057a839179fb19fc0243a18cf3f4  ihp-stdcell.gds
d1efa06b6bf13523b9efc363e4c5f1789db12c5d114ad1bcf54cc3466e342333  caravel-wrapper.gds
```

The [rendered MZI preview](../../../docs/images/openebl-mzi-1-0.png) is a layouttk raster of layer `1/0` from the SiEPIC input, copyright (c) 2024 SiEPIC. / [MZI 预览图](../../../docs/images/openebl-mzi-1-0.png) 由 layouttk 对 SiEPIC 样本的 `1/0` 层栅格化生成，版权归 SiEPIC 所有（2024）。
