/* =====================================================================
 * 星火 · 场景地图布局表（每张 416×234 场景图的地标 / 热点 / 生物坐标）
 *
 * 加载顺序：index.html 里放在 assets_manifest.js 之后、game.js 之前。
 * game.js 通过 window.STARFIRE_MAP_LAYOUTS[mapKey] 取布局；找不到时用 _default。
 *
 * 美术交付新地图时，同时提供一个旁车文件：
 *     assets/maps/<mapKey>.layout.json
 * 内容就是下面这个 schema 的一个对象（JSON，不能有注释）。
 *
 * 两种接入方式（任选其一）：
 *   A. 内嵌（推荐，GitHub Pages / 本地 file:// 都能用）：把 json 原样贴进本文件底部的
 *      SIDECARS 表里，key = 地图名。美术更新了 json，就重新贴一次。
 *      一键重贴：python3 -c "import json,sys;print(json.dumps(json.load(open(sys.argv[1])),ensure_ascii=False))" assets/maps/<key>.layout.json
 *   B. 运行时取：本文件里没有这个 key 时，游戏第一次用到这张图且图片加载成功后，
 *      会自动 fetch ./assets/maps/<key>.layout.json；取不到就继续用 _default。
 *   内嵌优先于运行时取；想改用 B，把 SIDECARS 里对应条目删掉即可。
 *
 * 注意：除 hero / view 外，缺的字段不会从默认海底布局继承——陆地图没写 waterfall、
 * ventBubbles、fish，画面上就不会有瀑布、热泉气泡和鱼。
 *
 * 所有坐标都是 416×234 原生像素坐标（左上角为 0,0）。
 *
 * ---------------------------------------------------------------------
 * LAYOUT SCHEMA（除 view / hero 外都可省略；省略 = 这张图上没有这个东西）
 * ---------------------------------------------------------------------
 * {
 *   view:   'underwater' | 'shore' | 'land',   // 镜头视角：水下 / 半水半陆 / 陆地
 *   hero:   [x, y],                            // 主角默认站位（细胞、多细胞、鱼…）
 *   heroSpots: {                               // 按栖息方式选站位，缺省回落到 hero
 *     water: [x, y],   // 水里游的
 *     swim:  [x, y],   // 水栖智慧物种（章鱼族等）
 *     fly:   [x, y],   // 会飞的（鸦族、翼龙族）
 *     land:  [x, y]    // 走上岸的 / 陆地植物、真菌
 *   },
 *   landmarks: [                               // 可点击地标（采集点）
 *     {
 *       id:    'vent',                         // 唯一 id（随便起）
 *       role:  'rna' | 'protein' | 'dna' | 'biomass',
 *                                              // 点了产什么：rna=热泉, protein=晶洞,
 *                                              // dna=叠层石/礁, biomass=浅滩/岸
 *       kind:  'energy' | 'mineral' | 'gene' | 'food',
 *                                              // 美术用语（可选）：没写 role 时自动换算
 *                                              // energy→rna, mineral→protein, gene→dna, food→biomass
 *       x, y, r,                               // 主热区（圆）
 *       hits:  [[x, y, r], ...],               // 额外圆形热区（可选）
 *       rect:  [x0, y0, x1, y1],               // 矩形热区（可选，代替圆）
 *       front: true,                           // 命中优先级高于主角（可选）
 *       label: '热泉 +RNA',                    // 画面上的小标签文字
 *       labelEarly: '矿物礁 +DNA',             // 第 1 纪元（荒芜海）时的标签（可选）
 *       badge: [x, y],                         // 小标签的位置
 *       name, desc,                            // 右侧说明面板的标题和说明（可选，覆盖默认）
 *       focus: [u, v, zoom],                   // 顶栏「镜头」按钮飞过去的位置与缩放
 *       glow:  [x, y, r],                      // 鼠标指向时的像素抖动光圈
 *       burst: [x, y],                         // 点击爆点位置（缺省 = x,y）
 *       sprite: 'geode',                       // 由引擎叠画的精灵（地图里没画时用，可选）
 *       spriteSize: 44,                        // 精灵绘制尺寸（像素，缺省 = 图片原尺寸）
 *       light: [x, y, r, 'rgba(...)']          // 地标自带的呼吸光（可选，比如晶洞的紫光）
 *     }
 *   ],
 *   swimZone:  [x0, y0, x1, y1],               // 金色营养泡漂动的范围
 *   predatorRing: [rx, ry],                    // 病毒在主角周围出现的椭圆半径
 *   lights: [[x, y, r, 'rgba(...)'], ...],     // 常亮点光源（热泉等，带闪烁）
 *   decor: {                                   // 引擎在底图上叠画的小动画（全部可选）
 *     caustics:   [x0, y0, x1, y1],            // 水面波光区域
 *     sunbeams:   [[x0, w, len, phase], ...],  // 斜射阳光（第 3 纪元起）
 *     seagrass:   { minEpoch, tufts: [[x, y, phase], ...] },
 *     ferns:      { minEpoch, spots: [[x, y], ...] },
 *     waterfall:  { x, y0, y1, icicles: [x, ...] },
 *     tidepool:   [x, y],
 *     ventBubbles:[[x, y], ...],               // 热泉冒泡起点
 *     reefBubbles:[[x, y], ...],               // 礁石冒泡起点（第 2 纪元起）
 *     brinicles:  [{ x, floorY, w, seed, delay }, ...],  // 全球冰封时的盐水冰柱
 *     chemoSource:[x, y]                       // 化能合成能量流的来源（热泉口）
 *   },
 *   fauna: {                                   // 背景小生物（全部可选；陆地图一般不填）
 *     trilobites:   { minEpoch, spots: [[cx, cy, rx, ry, speed], ...] },
 *     fish:         { minEpoch, fullEpoch, x0, x1, y },
 *     nautiloid:    { minEpoch, x, y, ax, ay },
 *     anomalocaris: { minEpoch, x, y, ax, ay },
 *     jellyfish:    { minEpoch, spots: [[x, y, phase], ...] }
 *   }
 * }
 * ===================================================================== */
(function () {
  'use strict';

  // 现有 7 张海底全景图（ep1–ep5 + 两张危机图）都由同一张母版切出，共用一套布局。
  const OCEAN_PANORAMA = {
    view: 'underwater',
    hero: [195, 131],
    heroSpots: {
      water: [195, 131],
      swim: [196, 131],
      fly: [250, 84],
      land: [279, 91] // 阳光沙滩小湾
    },
    landmarks: [
      {
        id: 'mineral', role: 'protein', x: 87, y: 137, r: 24, front: true,
        label: '晶洞 +蛋白', badge: [87, 111],
        name: '矿物晶洞', desc: '紫晶与黄玉晶簇，能帮小分子快速拼成蛋白质。',
        focus: [92, 136, 1.75], glow: [87, 137, 22], sprite: 'geode', spriteSize: 44,
        light: [87, 137, 22, 'rgba(232, 162, 255, 0.30)']
      },
      {
        id: 'vent', role: 'rna', x: 72, y: 88, r: 46, hits: [[121, 170, 20]],
        label: '热泉 +RNA', badge: [72, 49],
        name: '海底热泉', desc: '冒着热气与矿物质的海底火山口，周围长满红头管虫。',
        focus: [82, 98, 1.65], glow: [75, 86, 36]
      },
      {
        id: 'reef', role: 'dna', x: 283, y: 165, r: 33, hits: [[302, 89, 28]],
        label: '叠层石 +DNA', labelEarly: '矿物礁 +DNA', badge: [280, 142],
        name: '叠层石礁', desc: '蓝藻一层层堆出来的圆礁，正往水里冒氧气泡。',
        focus: [283, 142, 1.62], glow: [283, 158, 30], burst: [283, 162]
      },
      {
        id: 'shore', role: 'biomass', rect: [315, 0, 416, 152],
        label: '浅滩 +生物质', badge: [351, 55],
        name: '浅滩小岛', desc: '刚长出绿苔藓、小蕨草和瀑布的岸边，是动物上岸的起点。',
        focus: [340, 107, 1.60], glow: [348, 108, 32], burst: [348, 118]
      }
    ],
    swimZone: [138, 100, 250, 162],
    predatorRing: [62, 34],
    lights: [
      [50, 85, 24, 'rgba(255, 165, 55, 0.34)'],
      [103, 69, 19, 'rgba(255, 175, 65, 0.32)'],
      [121, 170, 16, 'rgba(255, 165, 55, 0.32)']
    ],
    decor: {
      caustics: [142, 104, 254, 172],
      sunbeams: [[158, 22, 74, 0.0], [204, 28, 86, 1.6], [248, 18, 64, 3.1]],
      seagrass: { minEpoch: 3, tufts: [[138, 114, 0.0], [154, 102, 1.3], [229, 98, 2.1], [268, 152, 0.8]] },
      ferns: { minEpoch: 5, spots: [[341, 29], [358, 23], [387, 49], [396, 75], [324, 78]] },
      waterfall: { x: 363, y0: 62, y1: 110, icicles: [357, 361, 365, 368] },
      tidepool: [348, 121],
      ventBubbles: [[50, 84], [103, 68], [121, 169]],
      reefBubbles: [[283, 158], [301, 89]],
      brinicles: [
        { x: 300, floorY: 50, w: 3, seed: 3, delay: 0 },
        { x: 266, floorY: 106, w: 5, seed: 13, delay: 11 },
        { x: 142, floorY: 150, w: 6, seed: 7, delay: 5 }
      ],
      chemoSource: [104, 96]
    },
    fauna: {
      trilobites: { minEpoch: 4, spots: [[156, 175, 17, 6, 0.45], [214, 178, 20, 6, 0.38], [244, 150, 13, 5, 0.52]] },
      fish: { minEpoch: 3, fullEpoch: 4, x0: 132, x1: 260, y: 118 },
      nautiloid: { minEpoch: 4, x: 182, y: 85, ax: 28, ay: 4 },
      anomalocaris: { minEpoch: 4, x: 202, y: 71, ax: 40, ay: 7 },
      jellyfish: { minEpoch: 3, spots: [[142, 58, 0.0], [251, 52, 2.4]] }
    }
  };

  // 美术旁车布局（assets/maps/<key>.layout.json 原样内嵌，重贴方法见文件头）
  const SIDECARS = {
    map_ord_cephalopod_reef: {"view": "underwater", "hero": [212, 140], "heroSpots": {"water": [212, 140], "swim": [212, 140], "fly": [212, 118], "land": [212, 150]}, "landmarks": [{"id": "algae_mat", "kind": "energy", "role": "rna", "x": 305, "y": 80, "r": 42, "label": "藻席 +RNA", "badge": [305, 36], "focus": [300, 86, 1.6], "glow": [305, 80, 34]}, {"id": "coral_mound", "kind": "mineral", "role": "protein", "x": 90, "y": 68, "r": 42, "label": "珊瑚丘 +蛋白", "badge": [92, 16], "focus": [96, 74, 1.65], "glow": [90, 66, 34]}, {"id": "crinoid_garden", "kind": "gene", "role": "dna", "x": 70, "y": 180, "r": 44, "label": "海百合 +DNA", "badge": [70, 132], "focus": [82, 172, 1.6], "glow": [70, 176, 34]}, {"id": "shell_ledge", "kind": "food", "role": "biomass", "x": 345, "y": 192, "r": 44, "label": "贝壳礁 +生物质", "badge": [342, 148], "focus": [334, 182, 1.6], "glow": [345, 190, 34]}], "swimZone": [150, 100, 280, 185], "predatorRing": [62, 34], "lights": [], "decor": {"caustics": [130, 92, 320, 210], "sunbeams": [[195, 18, 90, 0.0], [228, 14, 80, 1.6], [262, 20, 70, 3.1]], "reefBubbles": [[90, 60], [305, 80], [345, 175]]}, "fauna": {"trilobites": {"minEpoch": 0, "spots": [[178, 192, 16, 5, 0.45], [252, 204, 18, 5, 0.38]]}}},
    map_carb_swamp: {"view": "land", "hero": [210, 112], "heroSpots": {"land": [210, 112], "water": [200, 168], "swim": [200, 168], "fly": [214, 40]}, "landmarks": [{"id": "sun_pond", "kind": "energy", "role": "rna", "x": 312, "y": 85, "r": 44, "label": "向阳水塘 +RNA", "badge": [312, 40], "focus": [305, 90, 1.6], "glow": [318, 86, 32]}, {"id": "coal_bank", "kind": "mineral", "role": "protein", "x": 352, "y": 190, "r": 44, "label": "煤层 +蛋白", "badge": [345, 146], "focus": [340, 182, 1.6], "glow": [352, 190, 34]}, {"id": "lycopsid_grove", "kind": "gene", "role": "dna", "x": 100, "y": 60, "r": 48, "label": "鳞木林 +DNA", "badge": [100, 18], "focus": [104, 70, 1.55], "glow": [100, 64, 36]}, {"id": "fallen_log", "kind": "food", "role": "biomass", "x": 100, "y": 180, "r": 46, "label": "倒木 +生物质", "badge": [112, 146], "focus": [108, 176, 1.6], "glow": [100, 180, 34]}], "swimZone": [150, 75, 270, 150], "predatorRing": [62, 34], "lights": [], "decor": {"sunbeams": [[250, 20, 90, 0.0], [286, 14, 80, 1.7]]}, "fauna": {}}
  };

  const layouts = window.STARFIRE_MAP_LAYOUTS || {};
  layouts._default = layouts._default || OCEAN_PANORAMA;
  [
    'map_ep1_hadean', 'map_ep2_archean', 'map_ep3_proterozoic', 'map_ep4_cambrian',
    'map_ep5_devonian', 'map_crisis_oxygen', 'map_crisis_snowball'
  ].forEach((k) => { if (!layouts[k]) layouts[k] = OCEAN_PANORAMA; });
  Object.keys(SIDECARS).forEach((k) => { if (!layouts[k]) layouts[k] = SIDECARS[k]; });
  window.STARFIRE_MAP_LAYOUTS = layouts;
})();
