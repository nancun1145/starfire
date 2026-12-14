# E6 → 后续 M1 新机位动作数据交接说明（HANDOFF）

> **交接定位**：本轮冻结目录 `exp_harbor_e6/exchange/motion_e6_v1/`（`freeze.json` SHA-256：`266ab0b94a84548fec6c921b5f603fab3a5614e1a17e8d3bc66b64a57545d85d`）提供**与机位无关的真三维骨骼动作与持箱数据**。星火 03 在后续 M1 新机位研究中，**无需重新绑定人体、无需修改服装材质、也无需改写 M1 管线**，仅替换动作数据即可从任意新机位重渲本趟搬运。本轮未等待亦未改动 M1。

---

## 1. 冻结交接包内与机位无关的核心资产

所有世界坐标统一使用 **米、Z 向上、水面 `Z = 0.00 m`、栈桥木板 `Z = 1.50 m`、24 fps、`f000..f239`**，骨架严格保持 E2/E5 原 26 骨名称与静息枢轴（身高 `1.7400 m`）：

1. **`exchange/motion_e6_v1/scene/scene_e6_motion.blend`**（15.39 MB）
   - 内含 `E2_WorkerRig`（已绑定 E6 动作 `E6_WorkerAction`，26 骨四元数+平移逐帧线性关键帧）、E5 完整 `17` 块基础人体 + `7` 件模块化服饰 + Character F1 着色、`E0_Wooden_Crate`（已绑定 `E6_CrateAction`，其中 `f000..119` 为新蓄力上送轨迹，`f120..239` **100% 锁定原 E2/E3 抛物线与 T7 落位**）、未改动的 `E0_Hero_Ship` 与 `E0_KeySun`。
2. **`exchange/motion_e6_v1/motion_e6_rig_tracks.json`**（1.20 MB，纯 JSON，无 Blender 绑定依赖）
   - 包含 `worldConventions.boneHierarchy`（26 骨父子层级）、逐帧 `rootWorld` / `bodyYawRad`、26 骨逐帧局部 `location` + `rotation_quaternion_wxyz`（对应 `pose_bone.matrix_basis`）及世界 `head_world` / `tail_world`、货箱逐帧世界位姿 `crateWorldPos` / `crateYawRad` / `cratePhase`、以及 `events`（`f120` 离手、`f136` 一次性装运落凳）和 `sourceFrameMapping`。
3. **`exchange/motion_e6_v1/data/motion_e6.json`**
   - 完整 240 帧诊断与支撑脚锁表（`holdsL` / `holdsR`）、评估手-箱 3D 网格间隙与事件定义。

---

## 2. M1 新机位「只换动作数据」接入步骤（两种任选）

### 方式 A：直接从 `scene_e6_motion.blend` 替换机位（最省事）
1. 在 M1 脚本中打开 `exchange/motion_e6_v1/scene/scene_e6_motion.blend`（或将其中 `E6_WorkerAction` 与 `E6_CrateAction` `append/link` 到 M1 场景）。
2. 将场景活动相机切换为 M1 新机位（例如 `Cam_M1_*`），保持太阳 `E0_KeySun`、水面 `Z = 0`、栈桥 `Z = 1.50 m` 及 `Standard` / `Cycles 4-spp` 色彩管理不变。
3. 重新输出新机位视角下的：
   - 人物 240 帧（`f000–239`）RGBA + 0-AA `RG16+ID` + 每帧 ROI；
   - 货箱离手前 120 帧（`f000–119`）与离手后（`f120–136`，`f137–239` 复用 `f136`）在新机位下的 RGBA + `RG16+ID` + ROI；
   - 新机位下的木板 T3 投影（使用 `motion_e6.json` 中的 `flatLWorld` / `flatRWorld` 与新人物+持箱并集 Alpha，**`f000–119` 取并集绝不双叠箱影**）。

### 方式 B：在既有 M1 `.blend` 中用纯 JSON 注入 `motion_e6_rig_tracks.json`
```python
import json, bpy
from mathutils import Vector, Quaternion, Euler

tracks = json.loads(open("exchange/motion_e6_v1/motion_e6_rig_tracks.json").read())
arm = bpy.data.objects["E2_WorkerRig"]
crate = bpy.data.objects["E0_Wooden_Crate"]

# 1. 清空旧动作，仅替换 E2_WorkerRig 的 26 骨 matrix_basis
arm.animation_data_clear(); arm.animation_data_create()
arm.animation_data.action = bpy.data.actions.new("E6_WorkerAction")
for fr in tracks["frames"]:
    f = fr["frame"]
    for bname, bdata in fr["bones"].items():
        pb = arm.pose.bones[bname]
        pb.rotation_mode = "QUATERNION"
        pb.location = Vector(bdata["location"])
        pb.rotation_quaternion = Quaternion(bdata["rotation_quaternion_wxyz"])
        pb.keyframe_insert("location", frame=f)
        pb.keyframe_insert("rotation_quaternion", frame=f)
    # 2. 仅替换离手前 f000..f119 货箱关键帧（f120..f239 保持锁定原轨迹！）
    if f <= 119:
        crate.location = Vector(fr["crateWorldPos"])
        crate.rotation_mode = "XYZ"
        crate.rotation_euler = Euler((0.0, 0.0, fr["crateYawRad"]), "XYZ")
        crate.keyframe_insert("location", frame=f)
        crate.keyframe_insert("rotation_euler", frame=f)

for fc in arm.animation_data.action.fcurves:
    for kp in fc.keyframe_points:
        kp.interpolation = "LINEAR"
```

---

## 3. 接入后防回流核对清单（必查 3 项）

1. **确认未误载旧 E2 动作**：检查 `arm.animation_data.action.name == "E6_WorkerAction"`，且 `f111` 评估骨盆高度 `Z ≈ 2.135 m`（旧 E2 为 `2.425 m`）、货箱中心 `Z ≈ 2.067 m`（旧 E2 为 `2.390 m`）。
2. **确认 `f120–239` 货箱与事件未漂移**：`f120` 货箱中心 `[-15.016877, 114.212685, 2.250000]`、`vz = +0.870 m/s`；`f136–239` 落定 T7 `[-15.630900, 115.125397, 0.650000]`；一次性装运事件仅在 `f136` 触发一次，拖动不重复、仅重播复位。
3. **确认木板投影不双叠**：`f000–119` 投影投射源必须用 `max(worker_alpha, crate_alpha)` 并集且独占替换旧影，不可在旧影之上叠加。
