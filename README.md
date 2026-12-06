# 星火 · 史前时代 (Era 0: Prehistoric)

基于《Evolve》启发设计的硬科幻文明演化增量网页游戏（第 0 阶段：史前海洋起源）。

## 目录结构

- `index.html`：GitHub Pages 部署入口页（精简无内嵌编码）
- `.nojekyll`：GitHub Pages 静态资源直出标记文件
- `css/style.css`：界面与像素视窗样式表
- `js/assets_manifest.js`：地图与生物精灵相对路径清单
- `js/game.js`：核心数值逻辑、7 阶段细胞进化与 416×234 像素渲染引擎
- `assets/maps/`：5 大地质演化纪元 + 2 大全球危机像素底图（`.webp`）
- `assets/sprites/`：早期四足鱼、紫晶洞、噬菌体、寒武纪海洋生物与 12 个可选上岸种族精灵（`.webp`）
- `assets/hd_masters/`：未降采样的高清原始分层母版素材备份
- `tools/`：`PixelOE` 对比度扩边、有序抖动与 `1px` 选色描边像素化处理脚本
- `reference/`：从官方 `Evolve` 源码解析整理的种族、特质与地形参考数据
- `reference/evolve/`：Evolve 完整源码快照（MPL-2.0，未修改，仅供参考，说明见 `SOURCE_NOTE.md`）
- `standalone/starfire_prehistoric_singlefile.html`：单文件离线独立版（双击即可玩）

## 部署到 GitHub Pages

1. 在 GitHub 新建一个公开（Public）仓库。
2. 将解压后的根目录文件（`index.html`、`.nojekyll`、`css/`、`js/`、`assets/`、`README.md`）上传或用 GitHub Desktop 推送到仓库根目录（`main` 分支）。
3. 打开仓库 **Settings → Pages**，在 **Build and deployment** 中选择 `Deploy from a branch`，分支选 `main` / `/ (root)` 并点击 **Save**，等待约 30–60 秒即可通过 `https://<你的用户名>.github.io/<仓库名>/` 访问。

## 本地运行

- 直接双击 `standalone/starfire_prehistoric_singlefile.html`，或在项目根目录运行 `python3 -m http.server 8000` 后浏览器打开 `http://localhost:8000`。
