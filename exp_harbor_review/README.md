# 星火 · 河港实验 C

**结论为保留新版远景，另取作业机位。** 现有画面可跑一趟，但新版装船完成时只剩 10 × 3 像素外框中的 20 个显著箱体像素。旧清底镜头承担当前作业对照。

## 从这里复看

1. [技术报告 PDF](REPORT.pdf) · [含可点击证据的 Markdown](REPORT.md) · [交接 PDF](HANDOFF_D.pdf) · [交接源文](HANDOFF_D.md) · [制作与返工](COST.md)
2. [单文件演示](Harbor.html) 内嵌运行资产。建议先播放 [新版](movies/final/new-job.mp4) 和 [旧清底](movies/final/old-job.mp4) 两段 10 秒整屏作业，暂时忽略演示左侧的局部放大窗。再放 [新版硬切](movies/final/new-cut.mp4) 和 [旧清底硬切](movies/final/old-cut.mp4)。这四段均为最终版。
3. 在演示中点击「装船」后按 F，空格暂停，左右键逐帧，N/O 切换同一时刻的新旧景。Esc 退出纯画面。首次泊位保留 C2，局部校正使用最终 C3c，另外两个检查层显示水线与落脚或故意关掉遮挡。演示可本地独立运行，不依赖 CDN 或仓库。云端浏览器禁止直接导航到 file URL，本次用下述 HTTP 方式验证。
4. [原尺寸新图](shots/new-still.png) · [原尺寸旧清底](shots/old-still.png) · [进出图板](shots/film-cut.png) · [作业图板](shots/film-job.png) · [货箱差分](shots/proof.png) · [前后顺序](shots/order.png) · [四组误判](shots/counter.png) · [地标表](records/landmarks.csv)
5. [C3b 失败版](records/C3b/Harbor.html) 与 movies 根下四段为穿模反例，已单独保留。[中间版三轮复看](records/playback.json) 是该版本的日志。[最终三轮复看](records/final-playback.json) 和 [补测](records/repeat-new-cut.json) 对应 movies/final。PDF 供阅读，原图与日志链接以 Markdown 为准。

从包含本目录的父目录启动仅绑定回环地址的服务，访问 [本地演示](http://127.0.0.1:8765/exp_harbor_review/Harbor.html)。也可在浏览器允许时直接打开单文件。完整包无需联网复看。

```bash
python3 -m http.server 8765 --bind 127.0.0.1
```

## 重现

重算原始证据需要 [固定提交](https://github.com/nancun1145/starfire/tree/bfa48f37605fdc0bfb2b61490c8955d09084d2de) 的完整工作树，演示和视频复看无需克隆。命令在仓库根运行，把交付目录作为其直接子目录。复制到另一个空工作树再重跑，以保留归档版本。输出只写本实验的 cache、records、shots、movies/final 和文档。历史页面基于仓库根服务。端口更改时设置环境变量 HARBOR_ROOT 为本地服务的根 URL。

依赖为 Python 3.12、Pillow、NumPy、SciPy、Playwright Python、PATH 中的 chromium、ffmpeg、ffprobe。仅排版用 pandoc 和 Noto CJK。各依赖本次已预装。精确版本见 [environment.json](records/environment.json)。没有使用 OpenCV、Blender、新生图、联网付费服务或 GPU 硬件。

```bash
git rev-parse HEAD
git status --short
C=exp_harbor_review
python3 "$C/src/browser.py"
python3 "$C/src/blind.py"
python3 "$C/src/static.py"
python3 "$C/src/geometry.py"
python3 "$C/src/bake.py"
python3 "$C/src/build.py"
python3 "$C/src/look.py"
python3 "$C/src/geometry.py" -fix
python3 "$C/src/bake.py" -fix
python3 "$C/src/build.py" --fixed
python3 "$C/src/shots.py"
python3 "$C/src/inspect_local.py"
python3 "$C/src/collision.py"
python3 "$C/src/ablate.py"
python3 "$C/src/record.py"
python3 "$C/src/feet.py"
python3 "$C/src/boards.py"
python3 "$C/src/replay.py"
python3 "$C/src/replay.py" --spot
python3 "$C/src/paper.py"
```

- 仅需重新组合本包现有缓存时，直接运行 build.py --fixed。完整重算前先检查版本。补跑 C3b 穿模反例可在另一个副本使用 bake.py -fix --first，随后再运行 build.py --fixed 和 collision.py。只复查既有错误无需重做。
- [首次读点](data/first.json) 和 [遮名复读](data/repeat.json) 为人工输入。blind.py 固定种子只输出检查窗与窗中心映射，不能产生新的人类意见。static.py 核对 [锁定哈希](records/lock.sha256) 后评分。无证据证明手标轮廓能自动泛化到别的机位。
- [几何](records/geometry-fix.json) 和 [接触序列](records/new-contacts-fix.json) 由原相机和画面标注导出，另查 [图像哨点](records/crosscheck.json)、[网格](records/collision.json)、[最终去箱](records/ablation.json) 及 [时序](records/video.json)。屏幕坐标均在 1344 × 756 原图中。颜色变化按解码后的画布计，绝对差图不加增益。画面导出与软渲染耗时不等于设备帧率。
- 归档包含独立 QA 脚本和输入标识，未复制整个仓库或未授权模型。完整包的 SHA256SUMS 覆盖除自身与解释器临时缓存以外的文件。使用 `cd exp_harbor_review && sha256sum -c SHA256SUMS` 校验原包，重跑后图形驱动和视频编码版本差异可能改变二进制哈希。
