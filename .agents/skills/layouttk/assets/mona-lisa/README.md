# 蒙娜丽莎 · Mona Lisa

从 JPEG 生成二维 NumPy 掩膜，将掩膜写入 OASIS，再逐像素核验。先安装 `layouttk[image]`（包含 NumPy 和 Pillow）。在一个空目录运行 `python /path/to/mona-lisa/image_to_oasis.py`。脚本从自身目录读取原图，将 `mona-lisa.oas` 和 `mona-lisa-mask.png` 写入当前目录。安装完成后可断网运行。在 KLayout 中可打开生成的 OASIS，查看顶层单元 `TOP` 的 `67/20` 层。

Turn the JPEG into a 2D NumPy mask, write it to OASIS, and verify it pixel by pixel. Install `layouttk[image]` first for NumPy and Pillow. From an empty folder, run `python /path/to/mona-lisa/image_to_oasis.py`. The script reads the JPEG alongside the script and writes `mona-lisa.oas` and `mona-lisa-mask.png` to your current folder. It works offline once the packages are installed. To view the OASIS in KLayout, open cell `TOP` and layer `67/20`.

输入图像 · Input image: Leonardo da Vinci, *Mona Lisa*. C2RMF reproduction, 330 × 492 thumbnail, marked public domain on [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Mona_Lisa,_by_Leonardo_da_Vinci,_from_C2RMF_retouched.jpg).

[在 KLayout 打开 mona-lisa.oas 的截图 · Screenshot of mona-lisa.oas open in KLayout](mona-lisa-klayout.png)
