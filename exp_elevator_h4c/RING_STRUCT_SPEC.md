# H4c 连接环局部结构层接入说明（供 04 后续读取）

> 本说明定义 `coupling_ring` 单件离线结构层（Tier B）的最小接入契约，**严格独立于实例数量（`ring_0 / ring_1 / ... / ring_N`）、世界坐标平移与相机位置**。不改动任何 H4/H4b 合批、运镜或几何/UV。

---

## 1. 依赖的固定原型与贴图哈希（Pinned Inputs & Asset）

| 角色 | 仓库相对路径 | 字节数 | SHA-256 | 约束 |
| :--- | :--- | ---: | :--- | :--- |
| **上游只读母件**（H4 `d9bd17ee...`） | `exp_elevator_h4/exchange/elevator_h4_v1/prototypes/coupling_ring.glb` | 796,040 | `6e1ed4848b196b42c923347baca0a5ef07515abae48886a28e70c31b21630b65` | **禁止修改几何/UV；禁止绑定缩孔反例 `ce_coupling_ring_shrunk_bore.glb`** |
| **单件结构贴图（唯一产物）** | `exp_elevator_h4c/assets/baked/coupling_ring_struct_B_1024.png` | 322,516 | `112873dd1d7ab0f0a3846ed50958971b631d6a077c147757871857b75d0a6d99` | `1024×1024` RGBA8 线性数据；全部连接环实例共用同一 `WebGLTexture` 句柄 |

> **哈希校验规则**：若未来 `coupling_ring.glb` 发生几何变更导致 SHA-256 改变，必须以 `exp_elevator_h4c/tools/bake_coupling_ring_h4c.py` 重烘该单件贴图，否则关闭结构层开关回退原 H4 `A`。

---

## 2. 结构层开关（Uniform 接口，与实例数/相机无关）

在 F1 / F3 片段着色器中新增 4 个轻量 Uniform（关闭开关时路径零执行，逐像素 bit-exact 回退原 H4 `A`）：

| Uniform | 类型 | 默认/推荐值 | 语义 |
| :--- | :--- | :--- | :--- |
| `uRingStructMap` | `sampler2D` | Texture Unit `7` | 唯一共享 `coupling_ring_struct_B_1024.png` 句柄（**每帧绑定一次**，与 `ring_k` 数量无关） |
| `uRingStructActive` | `float` | `0.0` 或 `1.0` | 仅当 `enableRingStruct && inst.prototype === 'coupling_ring' && !inst.faultInjected` 时置 `1.0`；其余一切部件及 `A` 档置 `0.0` |
| `uRingStructStrength` | `float` | `1.0`（弱档 `0.55`） | 线性强度系数（`0.0` 等价于关闭；实测推荐 `1.0`） |
| `uRingStructFailMode` | `float` | `0.0`（生产恒为 `0.0`） | 仅 QA 反例开关，生产集成可直接省略 |

**自发光导引灯硬保护（必选）**：着色器内部必须同时满足 `uHasEmissive < 0.5 && length(emissive) < 0.05 && uDiagMode == 0` 才启用结构层，确保连接环 8 盏琥珀导引灯（`mat_beacon`）严格 `0 px` 受扰。

---

## 3. 局部坐标约定与 8 分带采样函数（`vObjPos`, `vObjNorm`）

- **坐标空间**：严格使用顶点着色器已输出的**局部物体坐标** `vObjPos = aPos`（米，原点为连接环质心，`y ∈ [-3.4, +3.4] m`，外对边距 `12.40 m`，内孔对边距 `6.20 m`）与局部单位法线 `No = normalize(vObjNorm)`。
- **为什么不使用 `UV0`**：`coupling_ring.glb` 的 `UV0` 为米制平铺坐标，重叠率 **100.0%**（最高 436× 堆叠），不可直接承载唯一烘焙。
- **8 分带布局**（`1024×1024`，每带高 `128 px`，上下各 `10 px` 同带膨胀安全边，支持 `mip 0..2.2` 无跨带渗色）：
  - `Band 0 / 1`：顶面与底面平台/倒角（`!saddle, |ny| ≥ 0.42, |y| > 0.60`，`u = atan2(z,x)/2π+0.5`，`vl = (octApo - 6.15)/6.30`）
  - `Band 2`：八边形内孔壁与中腰凹槽（`!saddle, octApo < 6.56, |y| < 2.96`，`vl = (y + 3.45)/6.90`）
  - `Band 3 / 6`：外侧陶瓷甲板、赤道凹槽立壁与侧折边（`!saddle, octApo ≥ 9.0, |ny| < 0.42`，按径向点积 `radDot ≥ 0.15` 区分外立面与侧折边）
  - `Band 4 / 5`：赤道凹槽底台与顶檐（`!saddle, |ny| ≥ 0.42, |y| ≤ 0.60`，`vl = (octApo - 11.90)/0.55`）
  - `Band 7`：左右 `±X` 导轨锚固鞍座（`|x| ∈ [4.70, 6.26], |z| ≤ 1.07, |y| ≤ 2.60`，左半 `U` 存 `+X`、右半 `U` 存 `-X`，各分 4 面子块）
- **参考 GLSL 实现**：直接复用 [`web/shaders/f3_h4c_ring.frag.glsl`](./web/shaders/f3_h4c_ring.frag.glsl) 中的 `evalRingStructUv(vec3 p, vec3 no)`（~42 行纯函数，无任何世界坐标或相机依赖）。

---

## 4. 贴图绑定与通道约定

- **采样器参数**：
  - `flipY = false`（与 Python/PIL 顶行 `band 0` 对齐）
  - `TEXTURE_WRAP_S = gl.REPEAT`（360° 方位角无缝环绕）
  - `TEXTURE_WRAP_T = gl.CLAMP_TO_EDGE`（严格阻止 `Band 0` 与 `Band 7` 跨端回绕）
  - `TEXTURE_MIN_FILTER = gl.LINEAR_MIPMAP_LINEAR`、`TEXTURE_MAG_FILTER = gl.LINEAR`、`gl.generateMipmap(gl.TEXTURE_2D)`
  - 片段采样使用连续世界足迹 LOD：`textureLod(uRingStructMap, ringUv, clamp(log2(max(worldFp / 0.085, 1.0)), 0.0, 2.2))`，彻底免疫 `atan()` 支割线导数尖峰与跨带渗色。
- **线性通道定义（RGBA8，禁止 sRGB 解码）**：
  - `R`：单件 `coupling_ring` 局部 96-spp BVH 几何 AO（`R_short = 1.80 m / R_local = 16.00 m`，权重 `0.35 / 0.65`）——**优先调制环境/星球反光间接项**，保留内孔实体可读下限（`≥ 0.36`）
  - `G`：3D 网格凸倒角/折边权重——仅驱动**实时太阳与视角响应**的细微边缘转折，无固定高光
  - `B`：3D 网格凹缝/甲板台阶权重——中性消色差压暗（**零色偏**），直射项乘 `mix(0.12, 1.0, shad)` 避免与实时太阳阴影重复压黑
  - `A`：有效像素掩码（含 12 px 同带膨胀安全边）

---

## 5. 实例复用与适用范围

- **多环零增量开销**：无论天梯为 2 节（`ring_0`）、3 节（`ring_0 + ring_1`）或 `N` 节（`ring_0..ring_{N-1}`），均复用上述**唯一一份贴图与唯一 `WebGLTexture` 句柄**——每多一环增量下载 **`+0 B`**、增量显存 **`+0 MB`**、增量烘焙 **`+0 min`**、增量 draw **`+0`**。
- **视觉适用范围（本轮诚实门禁结论：`仅近景 B`）**：在近景检视（如 `cam_diag_closeup`、扩建段 `ring_1` 近距检视）有明确实体内壁与凹缝立体增益；在 `cam_hero_oblique`（~251 m 远景，环仅占画幅 0.34%）正常 720p 窗口下无可靠目视差异（但亦无闪烁或负作用）。04 侧可直接按实例无差别开启（零额外 draw），或复用类似 `uCloseupAutoFade` 的距离权重在 >90 m 平滑淡出。
