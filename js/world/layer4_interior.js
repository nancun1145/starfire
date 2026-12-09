// Starfire · Layer 4: Core Building Isometric Cutaway Interiors (4 Rooms × Land/Ocean = 8 Rooms)
// Registers window.STARFIRE_WORLD_LAYERS.interior
// 100% Aquatic Hard-Sci-Fi Purity: zero fire/embers/orange sparks/wood/parchment for Ocean species.
(function () {
  'use strict';

  window.STARFIRE_WORLD_LAYERS = window.STARFIRE_WORLD_LAYERS || {};

  const VIEW_W = 640;
  const VIEW_H = 360;
  const ROOM_IDS = ['forge', 'academy', 'harbor', 'hall'];

  const ROOM_ALIASES = {
    forge: 'forge',
    industry: 'forge',
    foundry: 'forge',
    steelworks: 'forge',
    smelter: 'forge',
    workshop: 'forge',
    academy: 'academy',
    library: 'academy',
    observatory: 'academy',
    printing: 'academy',
    harbor: 'harbor',
    river: 'harbor',
    ocean: 'harbor',
    port: 'harbor',
    wharf: 'harbor',
    market: 'harbor',
    hall: 'hall',
    center: 'hall',
    hearth: 'hall',
    capital: 'hall',
    acropolis: 'hall',
    citadel: 'hall'
  };

  function clamp(v, lo, hi) {
    return v < lo ? lo : (v > hi ? hi : v);
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function normalizeRoomId(subId) {
    if (!subId || typeof subId !== 'string') return 'hall';
    const key = subId.trim().toLowerCase();
    return ROOM_ALIASES[key] || 'hall';
  }

  function detectIsOcean(state, profile) {
    if (profile && (profile.isAquatic || profile.isOcean)) return true;
    if (state && state.origin) {
      if (state.origin.habitat === 'ocean' || state.origin.habitat === 'coastal_reef') return true;
      const spId = state.origin.speciesId;
      if (spId && window.STARFIRE_SHARED && typeof window.STARFIRE_SHARED.isAquaticSpecies === 'function') {
        if (window.STARFIRE_SHARED.isAquaticSpecies(spId)) return true;
      }
      if (spId === 'octigoran' || spId === 'teuthid' || spId === 'carcinid' || spId === 'cetacean' || spId === 'laminarian') {
        return true;
      }
    }
    if (state && state.isOcean) return true;
    return false;
  }

  function detectEra(state) {
    if (!state) return 1;
    const e = typeof state.era === 'number' ? state.era : 1;
    return clamp(Math.round(e), 1, 4);
  }

  function detectSpeciesKey(state, profile, isOcean) {
    if (profile && profile.species && (profile.species.sprite || profile.species.id)) {
      return profile.species.sprite || profile.species.id;
    }
    if (profile && (profile.speciesSprite || profile.speciesId)) {
      return profile.speciesSprite || profile.speciesId;
    }
    if (state && state.origin && state.origin.speciesId) {
      return state.origin.speciesId;
    }
    return isOcean ? 'octigoran' : 'homo_sapiens';
  }

  function detectLocomotion(speciesKey, profile, isOcean) {
    if (isOcean) return 'swim';
    if (profile && (profile.isPlant || profile.isFungi)) return 'sessile';
    if (speciesKey === 'corvid' || speciesKey === 'pterosaur') return 'fly';
    return 'walk';
  }

  function getSeasonProgress(state, meta) {
    if (meta && typeof meta.seasonProgress === 'number' && isFinite(meta.seasonProgress)) {
      return ((meta.seasonProgress % 4) + 4) % 4;
    }
    if (state && typeof state.seasonProgress === 'number' && isFinite(state.seasonProgress)) {
      return ((state.seasonProgress % 4) + 4) % 4;
    }
    return 0.6;
  }

  function getWonders(state) {
    const w = (state && state.wonders) || {};
    return {
      stone: clamp(Math.round(w.stone || 0), 0, 4),
      bronze: clamp(Math.round(w.bronze || 0), 0, 4),
      iron: clamp(Math.round(w.iron || 0), 0, 4)
    };
  }

  function getWonderUnlockFlags(state) {
    const w = getWonders(state);
    const techs = (state && state.techs) || {};
    return {
      stone: w.stone > 0 || !!techs.megalith_plan,
      bronze: w.bronze > 0 || !!techs.ziggurat_blueprint,
      iron: w.iron > 0 || !!techs.iron_wonder_blueprint
    };
  }

  function formatWonderSummary(state) {
    const w = getWonders(state);
    const u = getWonderUnlockFlags(state);
    const parts = [];
    if (u.stone) parts.push('石 ' + w.stone + '/4');
    if (u.bronze) parts.push('青 ' + w.bronze + '/4');
    if (u.iron) parts.push('铁 ' + w.iron + '/4');
    return parts.length > 0 ? ('奇观进度 · ' + parts.join(' · ')) : '';
  }

  function isRoomBuilt(roomId, state) {
    if (roomId === 'hall') return true;
    if (!state || !state.buildings || typeof state.buildings !== 'object') return false;
    const b = state.buildings;
    if (roomId === 'forge') {
      return (b.smelter || 0) > 0 || (b.workshop || 0) > 0 || (b.glass_foundry || 0) > 0 || (b.steam_boiler || 0) > 0;
    }
    if (roomId === 'academy') {
      return (b.library || 0) > 0 || (b.observatory || 0) > 0 || (b.printing_hall || 0) > 0;
    }
    if (roomId === 'harbor') {
      return (b.harbor_wharf || 0) > 0 || (b.market || 0) > 0 || (b.treasury_bank || 0) > 0;
    }
    return false;
  }

  // =========================================================================
  // Room Metadata, Pixel-Accurate Geometry, Worker Lanes & Interactive Hotspots
  // Every coordinate verified directly against 640x360 interior_*.webp assets.
  // =========================================================================
  function getRoomMeta(roomId, isOcean, era, state) {
    const unified = !!(state && state.unified);
    if (roomId === 'forge') {
      if (isOcean) {
        const tiers = ['浅礁热泉灶', '承压热液炉', '深渊超压熔铸室'];
        return {
          title: '深海热液熔铸室',
          shortLabel: '热液熔铸',
          tierLabel: tiers[clamp(era - 1, 0, 2)],
          warmBoost: 0.68,
          zoneId: 'industry',
          workerScale: 0.62,
          hotspots: [
            {
              id: 'forge_furnace',
              actionId: 'interior_forge_stoke',
              sub: 'furnace',
              zoneId: 'industry',
              label: '增压热液柱',
              title: '深海热液柱 · 增压热液柱',
              tag: '热液熔铸',
              desc: '调高热液柱压强，加速海底合金熔铸与流槽精炼。',
              extra: '点击增压热液柱 · 触发热泉提速与矿渣精炼',
              areas: [{ cx: 266, cy: 146, rx: 52, ry: 68 }],
              anchorX: 264,
              anchorY: 146,
              beaconX: 262,
              beaconY: 152,
              burstColor: 0x67e8f9
            },
            {
              id: 'forge_anvil',
              actionId: 'interior_forge_stoke',
              sub: 'anvil',
              zoneId: 'industry',
              label: '声波压铸',
              title: '声波压铸台与淬冷池 · 声波压铸',
              tag: '精密压铸',
              desc: '驱动声波压机锻压合金坯料，并在海水淬冷池中定型。',
              extra: '点击压铸 · 激发声波锻压脉冲与淬冷气泡',
              areas: [{ cx: 214, cy: 214, rx: 54, ry: 42 }],
              anchorX: 214,
              anchorY: 204,
              beaconX: 232,
              beaconY: 236,
              burstColor: 0x22d3ee
            }
          ],
          workers: [
            { role: 'thermal', x0: 326, y0: 224, x1: 350, y1: 196, speed: 0.34, faceWork: -1, phase: 0.2 },
            { role: 'press', x0: 278, y0: 252, x1: 302, y1: 230, speed: 0.30, faceWork: -1, phase: 1.7 },
            { role: 'ingot', x0: 384, y0: 210, x1: 438, y1: 226, speed: 0.38, faceWork: 1, phase: 3.1 },
            { role: 'master', x0: 352, y0: 252, x1: 410, y1: 242, speed: 0.28, faceWork: 1, phase: 4.5, minEra: 3 }
          ]
        };
      }
      const tiers = ['石器陶窑', '青铜铸炉', '铁器高炉'];
      return {
        title: '冶炼高炉车间',
        shortLabel: '冶炼车间',
        tierLabel: tiers[clamp(era - 1, 0, 2)],
        warmBoost: 0.56,
        zoneId: 'industry',
        workerScale: 0.62,
        hotspots: [
          {
            id: 'forge_furnace',
            actionId: 'interior_forge_stoke',
            sub: 'furnace',
            zoneId: 'industry',
            label: '鼓风提温',
            title: tiers[clamp(era - 1, 0, 2)] + ' · 鼓风提温',
            tag: '冶炼高炉',
            desc: '拉动风箱鼓风提温，激发炽烈炉火与熔融金属流浇铸。',
            extra: '点击鼓风 · 冶炼短时提速并精炼矿渣',
            areas: [{ cx: 246, cy: 158, rx: 48, ry: 54 }],
            anchorX: 252,
            anchorY: 156,
            beaconX: 256,
            beaconY: 174,
            burstColor: era >= 3 ? 0xfef08a : (era === 2 ? 0xfbbf24 : 0xf97316)
          },
          {
            id: 'forge_anvil',
            actionId: 'interior_forge_stoke',
            sub: 'anvil',
            zoneId: 'industry',
            label: '精锻铸件',
            title: '铁砧与淬火槽 · 精锻铸件',
            tag: '锻造工位',
            desc: '趁热在重铁砧上锤锻胚料并浸入石槽淬火定型。',
            extra: '点击锻打 · 迸发锻铁火花与淬火蒸汽',
            areas: [{ cx: 226, cy: 250, rx: 54, ry: 36 }],
            anchorX: 236,
            anchorY: 224,
            beaconX: 243,
            beaconY: 223,
            burstColor: 0xfde047
          }
        ],
        workers: [
          { role: 'smith', x0: 278, y0: 232, x1: 298, y1: 210, speed: 0.34, faceWork: -1, phase: 0.0 },
          { role: 'carrier', x0: 332, y0: 212, x1: 386, y1: 236, speed: 0.36, faceWork: 1, phase: 1.9 },
          { role: 'quench', x0: 268, y0: 268, x1: 326, y1: 256, speed: 0.30, faceWork: -1, phase: 3.4 },
          { role: 'master', x0: 392, y0: 192, x1: 444, y1: 210, speed: 0.28, faceWork: 1, phase: 5.0, minEra: 3 }
        ]
      };
    }

    if (roomId === 'academy') {
      if (isOcean) {
        const tiers = ['浅礁声纹库', '珍珠典藏院', '深海星声博物院'];
        return {
          title: '深海博物院与星声厅',
          shortLabel: '星声博物',
          tierLabel: tiers[clamp(era - 1, 0, 2)],
          warmBoost: 0.54,
          zoneId: 'academy',
          workerScale: 0.60,
          hotspots: [
            {
              id: 'academy_astrolabe',
              actionId: 'interior_academy_study',
              sub: 'astrolabe',
              zoneId: 'academy',
              label: '校准声纹星图',
              title: '星声全息池 · 校准声纹星图',
              tag: '星声观测',
              desc: '调谐水下全息星图与声呐共鸣环，解析潮汐与星象规律。',
              extra: '点击校准 · 获得知识灵感与学术启迪',
              areas: [{ cx: 320, cy: 204, rx: 78, ry: 48 }],
              anchorX: 320,
              anchorY: 162,
              beaconX: 320,
              beaconY: 190,
              burstColor: 0x67e8f9
            },
            {
              id: 'academy_press',
              actionId: 'interior_academy_study',
              sub: 'press',
              zoneId: 'academy',
              label: '录刻珍珠声纹板',
              title: '珍珠声纹台 · 录刻珍珠声纹板',
              tag: '博物编纂',
              desc: '在两侧研究台上检视深海标本并录刻珍珠母贝声纹典籍。',
              extra: '点击录刻 · 整理典藏与获取知识灵感',
              areas: [
                { cx: 200, cy: 258, rx: 48, ry: 30 },
                { cx: 440, cy: 258, rx: 48, ry: 30 }
              ],
              anchorX: 200,
              anchorY: 234,
              beaconX: 202,
              beaconY: 252,
              burstColor: 0x38bdf8
            }
          ],
          workers: [
            { role: 'astro', x0: 242, y0: 174, x1: 272, y1: 160, speed: 0.28, faceWork: 1, phase: 0.4 },
            { role: 'west_bench', x0: 222, y0: 226, x1: 184, y1: 214, speed: 0.30, faceWork: -1, phase: 2.0 },
            { role: 'east_bench', x0: 422, y0: 224, x1: 460, y1: 206, speed: 0.32, faceWork: 1, phase: 3.7 },
            { role: 'curator', x0: 368, y0: 162, x1: 398, y1: 176, speed: 0.26, faceWork: -1, phase: 5.1, minEra: 3 }
          ]
        };
      }
      const tiers = ['口传铭文室', '羊皮卷书库', '帝国皇家学院'];
      return {
        title: '书库与帝国学院大厅',
        shortLabel: '学院大厅',
        tierLabel: tiers[clamp(era - 1, 0, 2)],
        warmBoost: 0.24,
        zoneId: 'academy',
        workerScale: 0.60,
        hotspots: [
          {
            id: 'academy_astrolabe',
            actionId: 'interior_academy_study',
            sub: 'astrolabe',
            zoneId: 'academy',
            label: '校准星盘 · 研读典籍',
            title: '黄铜浑仪星盘 · 校准星盘与研读典籍',
            tag: '天象研学',
            desc: '拨动中央石台上的旋转黄铜浑仪，推演天体运行与历法。',
            extra: '点击校准 · 触发星盘灵感并获得知识',
            areas: [{ cx: 320, cy: 184, rx: 48, ry: 46 }],
            anchorX: 320,
            anchorY: 148,
            beaconX: 320,
            beaconY: 170,
            burstColor: 0xfde047
          },
          {
            id: 'academy_press',
            actionId: 'interior_academy_study',
            sub: 'press',
            zoneId: 'academy',
            label: '整理卷宗与版印',
            title: '版印机与抄录案 · 整理卷宗与版印',
            tag: '典籍编印',
            desc: '整理书案卷宗并运转木制印版机，广传帝国学术著作。',
            extra: '点击整理 · 加快抄录版印并获取知识',
            areas: [
              { cx: 216, cy: 256, rx: 50, ry: 40 },
              { cx: 434, cy: 256, rx: 64, ry: 34 }
            ],
            anchorX: 216,
            anchorY: 222,
            beaconX: 216,
            beaconY: 248,
            burstColor: 0xfbbf24
          }
        ],
        workers: [
          { role: 'astro', x0: 270, y0: 216, x1: 288, y1: 184, speed: 0.28, faceWork: 1, phase: 0.3 },
          { role: 'scribe', x0: 382, y0: 256, x1: 446, y1: 232, speed: 0.30, faceWork: 1, phase: 1.8 },
          { role: 'printer', x0: 256, y0: 252, x1: 242, y1: 204, speed: 0.34, faceWork: -1, phase: 3.3 },
          { role: 'dean', x0: 356, y0: 184, x1: 406, y1: 202, speed: 0.26, faceWork: -1, phase: 4.8, minEra: 3 }
        ]
      };
    }

    if (roomId === 'harbor') {
      if (isOcean) {
        const tiers = ['近礁易物巢', '洋流贸易站', '深海航道贸易总署'];
        return {
          title: '洋流贸易总署',
          shortLabel: '洋流总署',
          tierLabel: tiers[clamp(era - 1, 0, 2)],
          warmBoost: 0.58,
          zoneId: 'river',
          workerScale: 0.60,
          hotspots: [
            {
              id: 'harbor_scale',
              actionId: 'interior_harbor_audit',
              sub: 'scale',
              zoneId: 'river',
              label: '核验洋流货单',
              title: '珍珠秤衡台 · 核验洋流货单',
              tag: '商贸核验',
              desc: '清点耐压珍珠货舱与洋流货单，核算深海关税与盈余。',
              extra: '点击核验 · 获取贸易收益与物资调拨',
              areas: [{ cx: 224, cy: 254, rx: 50, ry: 36 }],
              anchorX: 224,
              anchorY: 224,
              beaconX: 228,
              beaconY: 234,
              burstColor: 0x67e8f9
            },
            {
              id: 'harbor_chart',
              actionId: 'interior_harbor_audit',
              sub: 'chart',
              zoneId: 'river',
              label: '调度深海货运艇',
              title: '洋流航道台与气闸舱 · 调度深海货运艇',
              tag: '航道调度',
              desc: '在声呐洋流图上规划航路，指引深海货运潜艇靠泊出航。',
              extra: '点击调度 · 触发航道扫描与贸易增收',
              areas: [
                { cx: 441, cy: 252, rx: 52, ry: 32 },
                { cx: 428, cy: 120, rx: 54, ry: 54 }
              ],
              anchorX: 441,
              anchorY: 222,
              beaconX: 441,
              beaconY: 245,
              burstColor: 0x22d3ee
            }
          ],
          workers: [
            { role: 'auditor', x0: 266, y0: 238, x1: 300, y1: 220, speed: 0.32, faceWork: -1, phase: 0.5 },
            { role: 'dockmaster', x0: 342, y0: 196, x1: 386, y1: 212, speed: 0.36, faceWork: 1, phase: 2.1 },
            { role: 'navigator', x0: 374, y0: 246, x1: 406, y1: 218, speed: 0.30, faceWork: 1, phase: 3.6 },
            { role: 'quartermaster', x0: 274, y0: 192, x1: 322, y1: 176, speed: 0.28, faceWork: -1, phase: 4.9, minEra: 3 }
          ]
        };
      }
      const tiers = ['河岸易货站', '青铜商栈港务', '远洋皇家总港'];
      return {
        title: '商栈港务大厅',
        shortLabel: '港务大厅',
        tierLabel: tiers[clamp(era - 1, 0, 2)],
        warmBoost: 0.30,
        zoneId: 'river',
        workerScale: 0.62,
        hotspots: [
          {
            id: 'harbor_scale',
            actionId: 'interior_harbor_audit',
            sub: 'scale',
            zoneId: 'river',
            label: '核验货账与关税',
            title: '青铜天平账台 · 核验货账与关税',
            tag: '港务核账',
            desc: '以精密青铜天平核对金币成色与入港货账，清点税银。',
            extra: '点击核账 · 获取贸易金币或紧缺建材',
            areas: [{ cx: 234, cy: 256, rx: 52, ry: 38 }],
            anchorX: 234,
            anchorY: 220,
            beaconX: 224,
            beaconY: 232,
            burstColor: 0xfde047
          },
          {
            id: 'harbor_chart',
            actionId: 'interior_harbor_audit',
            sub: 'chart',
            zoneId: 'river',
            label: '调度远洋航线',
            title: '海图桌与临海拱门 · 调度远洋航线',
            tag: '航运调度',
            desc: '在沿岸海图上标定风向与泊位，调度商船沿远洋航线出航。',
            extra: '点击调度 · 规划远洋商路与货箱调拨',
            areas: [
              { cx: 418, cy: 262, rx: 56, ry: 36 },
              { cx: 434, cy: 146, rx: 28, ry: 50 }
            ],
            anchorX: 418,
            anchorY: 226,
            beaconX: 418,
            beaconY: 256,
            burstColor: 0x38bdf8
          }
        ],
        workers: [
          { role: 'clerk', x0: 268, y0: 224, x1: 300, y1: 232, speed: 0.32, faceWork: -1, phase: 0.3 },
          { role: 'dockmaster', x0: 388, y0: 200, x1: 320, y1: 238, speed: 0.36, faceWork: 1, phase: 1.8 },
          { role: 'navigator', x0: 368, y0: 234, x1: 422, y1: 214, speed: 0.30, faceWork: 1, phase: 3.4 },
          { role: 'merchant', x0: 298, y0: 210, x1: 346, y1: 188, speed: 0.28, faceWork: -1, phase: 4.9, minEra: 3 }
        ]
      };
    }

    // Default: 'hall'
    const wUnlock = getWonderUnlockFlags(state);
    const hasWonderUnlocked = wUnlock.stone || wUnlock.bronze || wUnlock.iron;
    const wSummary = formatWonderSummary(state);
    if (isOcean) {
      const tiers = ['浅礁潮汐议环', '珊瑚圣殿议厅', '潮汐奇观圣殿'];
      const oceanHallHotspots = [
        {
          id: 'hall_hearth',
          actionId: 'interior_hall_council',
          sub: 'council',
          zoneId: 'center',
          label: '潮汐共鸣议事',
          title: '中央潮汐共鸣池 · 潮汐共鸣议事',
          tag: unified ? '大一统议厅' : '圣殿议事',
          desc: '召集深海各族长老围绕热液共鸣池共议政务，鼓舞全邦士气。',
          extra: '点击共鸣 · 提升士气并鼓舞建造效率',
          areas: [{ cx: 320, cy: 224, rx: 76, ry: 42 }],
          anchorX: 320,
          anchorY: 186,
          beaconX: 320,
          beaconY: 224,
          burstColor: 0x67e8f9
        }
      ];
      if (hasWonderUnlocked) {
        oceanHallHotspots.push({
          id: 'hall_wonder',
          actionId: 'inspect_wonder',
          sub: 'wonder',
          zoneId: 'center',
          label: '审阅深海奇观模型',
          title: '深海奇观沙盘 · 审阅深海奇观模型',
          tag: '奇观蓝图',
          desc: '检视北台上的深海奇观全息模型与营建阶数。',
          extra: wSummary,
          areas: [{ cx: 320, cy: 128, rx: 64, ry: 40 }],
          anchorX: 320,
          anchorY: 94,
          beaconX: 320,
          beaconY: 120,
          burstColor: 0x38bdf8
        });
      }
      return {
        title: hasWonderUnlocked ? '潮汐圣殿议厅' : '浅礁潮汐议厅',
        shortLabel: '潮汐议厅',
        tierLabel: tiers[clamp(era - 1, 0, 2)],
        warmBoost: unified ? 0.72 : 0.58,
        zoneId: 'center',
        workerScale: 0.56,
        hotspots: oceanHallHotspots,
        workers: [
          { role: 'arch_w', x0: 250, y0: 174, x1: 270, y1: 180, speed: 0.24, faceWork: 1, phase: 0.2 },
          { role: 'arch_e', x0: 390, y0: 174, x1: 370, y1: 180, speed: 0.24, faceWork: -1, phase: 1.5 },
          { role: 'elder_w', x0: 230, y0: 224, x1: 238, y1: 234, speed: 0.16, faceWork: 1, phase: 2.8 },
          { role: 'elder_e', x0: 410, y0: 224, x1: 402, y1: 234, speed: 0.16, faceWork: -1, phase: 4.0 },
          { role: 'envoy', x0: 288, y0: 274, x1: 352, y1: 274, speed: 0.28, faceWork: 1, phase: 5.2, minEra: 2 }
        ]
      };
    }
    const tiers = ['部落议事火塘', '城邦议政大殿', '帝国奇观议殿'];
    const landHallHotspots = [
      {
        id: 'hall_hearth',
        actionId: 'interior_hall_council',
        sub: 'council',
        zoneId: 'center',
        label: '召开议事 · 鼓舞士气',
        title: '中央议事火塘 · 召开议事与鼓舞士气',
        tag: unified ? '大一统圣殿' : '大殿议事',
        desc: '在圆厅中央火塘旁召开议事大会，凝聚民心与营造士气。',
        extra: '点击议事 · 鼓舞全城士气与建造效率',
        areas: [{ cx: 320, cy: 218, rx: 58, ry: 34 }],
        anchorX: 320,
        anchorY: 184,
        beaconX: 320,
        beaconY: 210,
        burstColor: unified ? 0xfef08a : 0xfb923c
      }
    ];
    if (hasWonderUnlocked) {
      landHallHotspots.push({
        id: 'hall_wonder',
        actionId: 'inspect_wonder',
        sub: 'wonder',
        zoneId: 'center',
        label: '审阅奇观营造蓝图',
        title: '北台奇观沙盘 · 审阅奇观营造蓝图',
        tag: '奇观营造',
        desc: '审阅陈列于北侧木案上的奇观缩尺模型与营建阶数。',
        extra: wSummary,
        areas: [{ cx: 320, cy: 128, rx: 64, ry: 40 }],
        anchorX: 320,
        anchorY: 94,
        beaconX: 320,
        beaconY: 120,
        burstColor: 0xfde047
      });
    }
    return {
      title: hasWonderUnlocked ? '议事火塘与奇观施工大殿' : '议事火塘大殿',
      shortLabel: '议事大殿',
      tierLabel: tiers[clamp(era - 1, 0, 2)],
      warmBoost: unified ? 0.58 : 0.48,
      zoneId: 'center',
      workerScale: 0.56,
      hotspots: landHallHotspots,
      workers: [
        { role: 'arch_w', x0: 248, y0: 174, x1: 266, y1: 182, speed: 0.24, faceWork: 1, phase: 0.2 },
        { role: 'arch_e', x0: 392, y0: 174, x1: 374, y1: 182, speed: 0.24, faceWork: -1, phase: 1.5 },
        { role: 'elder_w', x0: 240, y0: 224, x1: 246, y1: 234, speed: 0.16, faceWork: 1, phase: 2.9 },
        { role: 'elder_e', x0: 400, y0: 224, x1: 394, y1: 234, speed: 0.16, faceWork: -1, phase: 4.1 },
        { role: 'envoy', x0: 288, y0: 262, x1: 352, y1: 262, speed: 0.28, faceWork: 1, phase: 5.3, minEra: 2 }
      ]
    };
  }

  // =========================================================================
  // Particle Pool Helpers (Embers, Steam, Dust Motes, Cyan Bubbles, Sparks)
  // =========================================================================
  function createRoomParticles(roomId, isOcean) {
    const dust = [];
    const steam = [];
    const sparks = [];
    const bubbles = [];

    // Deterministic seeded motes / bubbles for crisp zero-allocation live animation
    if (isOcean) {
      for (let i = 0; i < 24; i++) {
        bubbles.push({
          x: 110 + ((i * 73 + 29) % 420),
          y: 70 + ((i * 47 + 19) % 210),
          vy: 10 + (i % 5) * 4.2,
          r: (i % 4 === 0) ? 2.2 : 1.3,
          phase: i * 0.85,
          kind: i % 3
        });
      }
    } else {
      for (let i = 0; i < 24; i++) {
        dust.push({
          x: 130 + ((i * 67 + 41) % 380),
          y: 76 + ((i * 43 + 17) % 185),
          vx: 3.5 + (i % 4) * 1.4,
          vy: 2.0 + (i % 3) * 1.1,
          phase: i * 0.72,
          size: (i % 5 === 0) ? 2 : 1
        });
      }
      if (roomId === 'forge') {
        for (let i = 0; i < 12; i++) {
          steam.push({
            t: i / 12,
            u: (i * 0.37) % 1.0,
            drift: ((i % 5) - 2) * 3.5
          });
        }
      }
    }

    return { dust: dust, steam: steam, sparks: sparks, bubbles: bubbles };
  }

  function spawnAnvilSparks(m, cx, cy, count, isOcean) {
    if (isOcean) return; // Strict aquatic purity: ocean uses sonar rings & bubbles, never sparks
    const n = count || 9;
    const cols = m.era >= 3 ? [0xfffbeb, 0xfef08a, 0xfbbf24] : [0xfef08a, 0xf59e0b, 0xf97316];
    for (let i = 0; i < n; i++) {
      const ang = -Math.PI * (0.15 + Math.random() * 0.72);
      const spd = 28 + Math.random() * 48;
      m.particles.sparks.push({
        x: cx + (Math.random() - 0.5) * 4,
        y: cy + (Math.random() - 0.5) * 2,
        vx: Math.cos(ang) * spd,
        vy: Math.sin(ang) * spd - 8,
        age: 0,
        life: 0.32 + Math.random() * 0.22,
        col: cols[i % cols.length],
        sz: Math.random() > 0.5 ? 2 : 1
      });
    }
  }

  // =========================================================================
  // Room-Specific Live PixiJS VFX Renderers
  // =========================================================================
  function drawForgeLandVfx(m, t, dt, state) {
    const gBack = m.vfxBackGfx;
    const gFront = m.vfxFrontGfx;
    gBack.clear();
    gFront.clear();

    const boost = clamp(m.boostTimer / 4.5, 0, 1);
    const era = m.era;
    const flick1 = 0.88 + 0.12 * Math.sin(t * 14.3) + 0.06 * Math.sin(t * 27.1);
    const flick2 = 0.85 + 0.15 * Math.cos(t * 11.7 + 1.2);
    const intensity = (0.78 + era * 0.12 + boost * 0.42) * flick1;

    // Era-calibrated forge metallurgy palette:
    // Era 1: charcoal ember (#f97316), Era 2: molten bronze (#fbbf24), Era 3: white-gold steel (#fef08a)
    const outerCol = era >= 3 ? 0xf59e0b : (era === 2 ? 0xea580c : 0xc2410c);
    const midCol = era >= 3 ? 0xfbbf24 : (era === 2 ? 0xf97316 : 0xf97316);
    const coreCol = era >= 3 ? 0xfef08a : (era === 2 ? 0xfde047 : 0xfdba74);
    const hotCol = era >= 3 ? 0xffffff : (era === 2 ? 0xfef9c3 : 0xfef08a);

    // 1. Warm radial light spill on hearth & floor right outside furnace firebox (256, 178)
    gBack.beginFill(outerCol, clamp(0.14 * intensity, 0.06, 0.32));
    gBack.drawEllipse(264, 194, 46 + boost * 14, 24 + boost * 7);
    gBack.endFill();
    gBack.beginFill(midCol, clamp(0.18 * intensity, 0.08, 0.36));
    gBack.drawEllipse(258, 184, 24 + boost * 7, 13 + boost * 4);
    gBack.endFill();

    // 2. Furnace arched firebox flames (mouth x: 247..265, y: 160..185)
    const fx = 256;
    const fy = 182;
    // Glowing coal bed
    gBack.beginFill(outerCol, 0.88);
    gBack.drawEllipse(fx, fy, 10, 4.5);
    gBack.endFill();
    gBack.beginFill(coreCol, 0.72 * flick2);
    gBack.drawEllipse(fx, fy - 1, 7, 3);
    gBack.endFill();

    // Three dancing crisp pixel flame tongues inside arch
    const tongues = [
      { ox: -5, h: 12 + Math.sin(t * 15.2) * 3 + boost * 5, w: 4 },
      { ox: 0, h: 16 + Math.sin(t * 12.8 + 1.1) * 4 + boost * 7, w: 5.5 },
      { ox: 5, h: 11 + Math.cos(t * 17.1 + 2.4) * 3 + boost * 4, w: 3.8 }
    ];
    for (let i = 0; i < tongues.length; i++) {
      const tg = tongues[i];
      const sway = Math.sin(t * 10.5 + i * 2.1) * 1.6;
      gBack.beginFill(midCol, 0.90);
      gBack.drawPolygon([
        fx + tg.ox - tg.w, fy,
        fx + tg.ox + sway, fy - tg.h,
        fx + tg.ox + tg.w, fy
      ]);
      gBack.endFill();
      gBack.beginFill(coreCol, 0.92);
      gBack.drawPolygon([
        fx + tg.ox - tg.w * 0.6, fy,
        fx + tg.ox + sway * 0.7, fy - tg.h * 0.68,
        fx + tg.ox + tg.w * 0.6, fy
      ]);
      gBack.endFill();
    }
    // Blazing core kernel
    gBack.beginFill(hotCol, 0.88 * flick1);
    gBack.drawEllipse(fx, fy - 4, 4.2 + boost * 1.4, 3.5 + boost * 1.2);
    gBack.endFill();

    // 3. Animated molten pour stream down pouring trough: (258, 184) -> (284, 200)
    const hasSmelter = !state || !state.buildings || (state.buildings.smelter || 0) > 0 || era >= 2 || boost > 0.05;
    if (hasSmelter) {
      const pourAlpha = clamp(0.68 + boost * 0.32, 0, 1);
      gBack.lineStyle(4.5, outerCol, pourAlpha * 0.72);
      gBack.moveTo(258, 184);
      gBack.lineTo(283, 199);
      gBack.lineStyle(2.5, coreCol, pourAlpha * 0.94);
      gBack.moveTo(258, 184);
      gBack.lineTo(283, 199);
      gBack.lineStyle(0);

      // Flowing bright molten beads gliding down trough
      for (let i = 0; i < 4; i++) {
        const p = (t * (0.65 + boost * 0.9) + i * 0.25) % 1.0;
        const bx = Math.round(lerp(258, 283, p));
        const by = Math.round(lerp(184, 199, p));
        gBack.beginFill(hotCol, 0.92);
        gBack.drawRect(bx - 1, by - 1, 3, 2);
        gBack.endFill();
      }
      // Glowing pool at trough tip
      gBack.beginFill(coreCol, 0.75 * flick2);
      gBack.drawEllipse(283, 199, 4.5 + boost * 1.5, 2.6 + boost * 0.8);
      gBack.endFill();
    }

    // 4. Rising furnace embers & subtle chimney heat haze
    for (let i = 0; i < 8; i++) {
      const p = (t * (0.48 + (i % 3) * 0.14) + i * 0.19) % 1.0;
      const ex = fx + Math.sin(t * 3.8 + i * 2.3) * (6 + p * 8);
      const ey = 178 - p * (36 + boost * 18);
      gFront.beginFill(i % 2 === 0 ? coreCol : midCol, (1 - p) * 0.92);
      gFront.drawRect(Math.round(ex), Math.round(ey), 2, 2);
      gFront.endFill();
    }
    // Faint warm haze above chimney (225, 42)
    for (let i = 0; i < 4; i++) {
      const p = (t * 0.26 + i * 0.25) % 1.0;
      const cx = 225 + Math.sin(t * 1.6 + i) * 5;
      const cy = 42 - p * 26;
      gFront.beginFill(0xe7e5e4, (1 - p) * 0.16);
      gFront.drawEllipse(Math.round(cx), Math.round(cy), 6 + p * 6, 3 + p * 3);
      gFront.endFill();
    }

    // 5. Rhythmic anvil strike cycle & glowing hot bar on anvil face (242, 222)
    const strikePeriod = boost > 0.1 ? 0.72 : 1.45;
    m.anvilTimer += dt;
    if (m.anvilTimer >= strikePeriod) {
      m.anvilTimer -= strikePeriod;
      m.anvilFlash = 0.22;
      spawnAnvilSparks(m, 243, 222, boost > 0.1 ? 12 : 7, false);
    }
    if (m.anvilFlash > 0) m.anvilFlash = Math.max(0, m.anvilFlash - dt);

    // Heated workpiece glowing on anvil
    const hotGlow = 0.55 + 0.45 * Math.sin(t * 5.2);
    gFront.beginFill(midCol, 0.78);
    gFront.drawRect(239, 221, 7, 3);
    gFront.endFill();
    gFront.beginFill(coreCol, 0.85 * hotGlow);
    gFront.drawRect(240, 221, 5, 2);
    gFront.endFill();

    if (m.anvilFlash > 0) {
      const fa = m.anvilFlash / 0.22;
      gFront.beginFill(hotCol, fa * 0.92);
      gFront.drawCircle(243, 222, 3 + (1 - fa) * 5);
      gFront.endFill();
    }

    // Update & render ballistic anvil sparks
    const spArr = m.particles.sparks;
    for (let i = spArr.length - 1; i >= 0; i--) {
      const s = spArr[i];
      s.age += dt;
      if (s.age >= s.life) {
        spArr.splice(i, 1);
        continue;
      }
      s.x += s.vx * dt;
      s.y += s.vy * dt;
      s.vy += 125 * dt;
      const alpha = 1 - s.age / s.life;
      gFront.beginFill(s.col, alpha);
      gFront.drawRect(Math.round(s.x), Math.round(s.y), s.sz, s.sz);
      gFront.endFill();
    }

    // 6. Rising steam wisps over stone quench trough (182, 258) -> (230, 282)
    const stArr = m.particles.steam;
    const steamBoost = 1 + boost * 0.65;
    for (let i = 0; i < stArr.length; i++) {
      const st = stArr[i];
      const p = (st.t + t * 0.24 * steamBoost) % 1.0;
      const sx = lerp(180, 232, st.u) + Math.sin(t * 2.2 + i) * 3.5 + st.drift * p;
      const sy = lerp(257, 281, st.u) - p * (26 + boost * 10);
      const alpha = Math.sin(p * Math.PI) * (0.28 + boost * 0.14);
      gFront.beginFill(0xf1f5f9, alpha);
      gFront.drawEllipse(Math.round(sx), Math.round(sy), Math.round(3 + p * 4.5), Math.round(2 + p * 2.4));
      gFront.endFill();
    }

    // Subtle quench water shimmer
    for (let i = 0; i < 3; i++) {
      const p = (t * 0.6 + i * 0.33) % 1.0;
      const wx = lerp(184, 226, p);
      const wy = lerp(259, 280, p);
      gBack.beginFill(0xa5f3fc, 0.35 * Math.sin(p * Math.PI));
      gBack.drawRect(Math.round(wx), Math.round(wy), 5, 1);
      gBack.endFill();
    }
  }

  function drawForgeOceanVfx(m, t, dt) {
    const gBack = m.vfxBackGfx;
    const gFront = m.vfxFrontGfx;
    gBack.clear();
    gFront.clear();

    const boost = clamp(m.boostTimer / 4.5, 0, 1);
    const era = m.era;
    const pulse = 0.78 + 0.22 * Math.sin(t * 4.2);
    const colOuter = era >= 3 ? 0x38bdf8 : 0x06b6d4;
    const colMid = 0x22d3ee;
    const colBright = era >= 3 ? 0xcffafe : 0xa5f3fc;

    // 1. Pulsing luminous cyan hydrothermal column (x: 244..272, y: 38..118)
    gBack.beginFill(colOuter, 0.15 + boost * 0.14);
    gBack.drawRoundedRect(240, 36, 36, 86, 12);
    gBack.endFill();

    // Ascending thermal wave bands inside vertical tube
    for (let i = 0; i < 4; i++) {
      const p = (t * (0.55 + boost * 0.55) + i * 0.25) % 1.0;
      const by = Math.round(lerp(114, 42, p));
      const a = Math.sin(p * Math.PI) * (0.48 + boost * 0.28);
      gBack.beginFill(colBright, a);
      gBack.drawRect(249, by, 18, 4);
      gBack.endFill();
    }
    // Rising micro-bubbles inside thermal glass column
    for (let i = 0; i < 7; i++) {
      const p = (t * (0.45 + (i % 3) * 0.12) + i * 0.17) % 1.0;
      const bx = 250 + ((i * 7) % 16) + Math.sin(t * 4 + i) * 1.5;
      const by = lerp(116, 40, p);
      gFront.beginFill(0xe0f2fe, (1 - p) * 0.78);
      gFront.drawCircle(Math.round(bx), Math.round(by), i % 2 === 0 ? 1.6 : 1.1);
      gFront.endFill();
    }

    // 2. Crucible pool (262, 152) concentric glowing thermal ripples
    for (let i = 0; i < 2; i++) {
      const p = (t * (0.62 + boost * 0.4) + i * 0.5) % 1.0;
      gBack.lineStyle(1.4, colBright, (1 - p) * 0.85);
      gBack.drawEllipse(262, 152, 4 + p * 14, 2 + p * 7.5);
    }
    gBack.lineStyle(0);
    gBack.beginFill(colMid, 0.18 * pulse + boost * 0.14);
    gBack.drawEllipse(262, 174, 44 + boost * 10, 22 + boost * 5);
    gBack.endFill();

    // 3. Flowing molten cyan thermal-alloy stream down channel: (280, 185) -> (319, 207)
    gBack.lineStyle(5, colMid, 0.45 + boost * 0.30);
    gBack.moveTo(280, 185);
    gBack.lineTo(318, 206);
    gBack.lineStyle(2, colBright, 0.86);
    gBack.moveTo(280, 185);
    gBack.lineTo(318, 206);
    gBack.lineStyle(0);
    for (let i = 0; i < 4; i++) {
      const p = (t * (0.75 + boost * 0.8) + i * 0.25) % 1.0;
      const sx = Math.round(lerp(280, 318, p));
      const sy = Math.round(lerp(185, 206, p));
      gBack.beginFill(0xffffff, 0.88);
      gBack.drawRect(sx - 1, sy - 1, 3, 2);
      gBack.endFill();
    }

    // 4. Crisp sonar forging pulse waves at press anvil (198, 190)
    const pulsePeriod = boost > 0.1 ? 0.85 : 1.65;
    m.anvilTimer += dt;
    if (m.anvilTimer >= pulsePeriod) {
      m.anvilTimer -= pulsePeriod;
      m.sonarWaves.push({ x: 198, y: 192, age: 0, life: 0.72, maxRx: 28, maxRy: 15 });
    }
    // Glowing press ram indicator stroke
    const ramOff = Math.sin(t * (boost > 0.1 ? 7.4 : 3.8)) * 3;
    gFront.beginFill(colBright, 0.75);
    gFront.drawRect(194, Math.round(176 + ramOff), 8, 3);
    gFront.endFill();

    for (let i = m.sonarWaves.length - 1; i >= 0; i--) {
      const w = m.sonarWaves[i];
      w.age += dt;
      if (w.age >= w.life) {
        m.sonarWaves.splice(i, 1);
        continue;
      }
      const p = w.age / w.life;
      gFront.lineStyle(1.6, colBright, (1 - p) * 0.88);
      gFront.drawEllipse(w.x, w.y, 4 + p * w.maxRx, 2 + p * w.maxRy);
    }
    gFront.lineStyle(0);

    // 5. Swirling cyan bubbles in circular seawater quench basin (232, 238, rx=30, ry=16)
    for (let i = 0; i < 2; i++) {
      const p = (t * 0.55 + i * 0.5) % 1.0;
      gBack.lineStyle(1.2, colBright, (1 - p) * 0.72);
      gBack.drawEllipse(232, 238, 6 + p * 23, 3 + p * 12);
    }
    gBack.lineStyle(0);
    for (let i = 0; i < 12; i++) {
      const ang = t * 1.4 + i * 0.55;
      const rad = 0.25 + ((i * 0.29) % 0.65);
      const lift = ((t * (0.45 + boost * 0.45) + i * 0.13) % 1.0);
      const bx = 232 + Math.cos(ang) * 24 * rad;
      const by = 238 + Math.sin(ang) * 12 * rad - lift * (22 + boost * 10);
      const a = Math.sin(lift * Math.PI) * 0.82;
      gFront.lineStyle(1, colBright, a);
      gFront.beginFill(colMid, a * 0.35);
      gFront.drawCircle(Math.round(bx), Math.round(by), i % 3 === 0 ? 2.2 : 1.4);
      gFront.endFill();
    }
    gFront.lineStyle(0);

    // 6. Wall gauges & glass conduit cylinders (368, 114), (408, 126), (458, 182), (474, 190)
    const g1Ang = -0.8 + Math.sin(t * 2.1) * 0.9 + boost * 0.6;
    const g2Ang = -0.4 + Math.cos(t * 1.7) * 0.8 + boost * 0.6;
    gFront.lineStyle(1.2, colBright, 0.92);
    gFront.moveTo(368, 114);
    gFront.lineTo(Math.round(368 + Math.cos(g1Ang) * 5), Math.round(114 + Math.sin(g1Ang) * 5));
    gFront.moveTo(408, 126);
    gFront.lineTo(Math.round(408 + Math.cos(g2Ang) * 5), Math.round(126 + Math.sin(g2Ang) * 5));
    gFront.lineStyle(0);

    for (let c = 0; c < 2; c++) {
      const cx = c === 0 ? 458 : 474;
      const baseY = c === 0 ? 194 : 202;
      for (let b = 0; b < 3; b++) {
        const p = (t * 0.5 + c * 0.3 + b * 0.33) % 1.0;
        gFront.beginFill(colBright, Math.sin(p * Math.PI) * 0.85);
        gFront.drawCircle(cx + Math.sin(t * 3 + b) * 2, Math.round(baseY - p * 26), 1.3);
        gFront.endFill();
      }
    }
  }

  function drawAcademyLandVfx(m, t, dt, state) {
    const gBack = m.vfxBackGfx;
    const gFront = m.vfxFrontGfx;
    gBack.clear();
    gFront.clear();

    const boost = clamp(m.boostTimer / 4.5, 0, 1);
    const spinMul = 1 + boost * 2.4;
    m.astrolabeAngle += dt * 0.95 * spinMul;
    const a = m.astrolabeAngle;

    // 1. Subtle golden shimmer on floor compass rose (320, 224)
    const compassGlow = 0.10 + 0.08 * Math.sin(t * 2.4) + boost * 0.14;
    gBack.lineStyle(1.4, 0xfde047, compassGlow);
    gBack.drawEllipse(320, 224, 68, 35);
    gBack.lineStyle(0);

    // 2. Rotating Brass Armillary Sphere / Astrolabe mounted on pedestal top (320, 196)
    const cx = 320;
    const cy = 166;
    const R = 24;

    // Warm golden ambient glow behind sphere
    gFront.beginFill(0xfef08a, 0.11 + boost * 0.14);
    gFront.drawCircle(cx, cy, R + 7);
    gFront.endFill();

    // Brass cradle base resting cleanly on limestone pedestal top (320, 195)
    gFront.beginFill(0x78350f, 0.95);
    gFront.drawEllipse(cx, 195, 11, 4.5);
    gFront.endFill();
    gFront.beginFill(0xd97706, 0.98);
    gFront.drawEllipse(cx, 194, 9, 3.5);
    gFront.endFill();
    // Vertical brass stem & lower cradle arc
    gFront.lineStyle(2.2, 0xb45309, 1);
    gFront.moveTo(cx, 194);
    gFront.lineTo(cx, cy + R - 2);
    gFront.lineStyle(1.8, 0xfbbf24, 0.95);
    gFront.moveTo(cx - 10, 192);
    gFront.lineTo(cx - 18, cy + 12);
    gFront.moveTo(cx + 10, 192);
    gFront.lineTo(cx + 18, cy + 12);

    // Outer fixed meridian brass ring
    gFront.lineStyle(2.2, 0xb45309, 0.95);
    gFront.drawCircle(cx, cy, R);
    gFront.lineStyle(1.1, 0xfde047, 0.92);
    gFront.drawCircle(cx, cy, R - 1);

    // Top finial spire
    gFront.lineStyle(1.5, 0xfbbf24, 0.98);
    gFront.moveTo(cx, cy - R);
    gFront.lineTo(cx, cy - R - 7);
    gFront.lineStyle(0);
    gFront.beginFill(0xfef08a, 0.98);
    gFront.drawCircle(cx, cy - R - 7, 2.2);
    gFront.endFill();

    // 3D-projected rotating tilted ecliptic & meridian rings
    const drawRotatedRing = function (rad, yaw, tiltX, col, width) {
      const steps = 28;
      gFront.lineStyle(width, col, 0.92);
      for (let i = 0; i <= steps; i++) {
        const th = (Math.PI * 2 * i) / steps;
        const x0 = Math.cos(th) * rad;
        const y0 = Math.sin(th) * rad * Math.cos(tiltX);
        const z0 = Math.sin(th) * rad * Math.sin(tiltX);
        const rx = x0 * Math.cos(yaw) + z0 * Math.sin(yaw);
        const ry = y0;
        if (i === 0) gFront.moveTo(cx + rx, cy + ry);
        else gFront.lineTo(cx + rx, cy + ry);
      }
    };

    drawRotatedRing(R - 2.5, a, 1.12, 0xd97706, 1.8);
    drawRotatedRing(R - 4.5, -a * 0.72 + 0.8, 0.58, 0xfbbf24, 1.5);
    drawRotatedRing(R * 0.62, a * 1.45, 1.25, 0xfde047, 1.3);

    // Golden zodiac / planetary nodes orbiting on tilted ecliptic
    gFront.lineStyle(0);
    for (let i = 0; i < 6; i++) {
      const th = a * 1.1 + (Math.PI * 2 * i) / 6;
      const nx = cx + Math.cos(th) * (R - 3);
      const ny = cy + Math.sin(th) * (R - 3) * 0.44 + Math.cos(th) * 6;
      const front = Math.sin(th) >= -0.15;
      gFront.beginFill(front ? 0xfef08a : 0xd97706, front ? 0.98 : 0.65);
      gFront.drawCircle(Math.round(nx), Math.round(ny), front ? 2.1 : 1.4);
      gFront.endFill();
    }

    // Gleaming central brass sun orb
    gFront.beginFill(0xf59e0b, 0.98);
    gFront.drawCircle(cx, cy, 4.2);
    gFront.endFill();
    gFront.beginFill(0xfef9c3, 0.95);
    gFront.drawCircle(cx - 1, cy - 1, 2.0);
    gFront.endFill();

    // 3. SW Printing Press live platen/ink-roller motion (x: 214, y: 242) when Era 3 or printing_hall built or boosted
    const hasPress = m.era >= 3 || (state && state.buildings && (state.buildings.printing_hall || 0) > 0) || boost > 0.05;
    if (hasPress) {
      const pressCycle = Math.sin(t * (2.6 + boost * 3.5));
      const platenY = Math.round(239 + (pressCycle > 0 ? pressCycle * 5 : 0));
      // Timber-bronze platen & brass screw glint blending cleanly with wooden press frame
      gFront.beginFill(0x78350f, 0.92);
      gFront.drawRect(208, platenY, 14, 3);
      gFront.endFill();
      gFront.beginFill(0xfbbf24, 0.80);
      gFront.drawRect(209, platenY, 12, 1);
      gFront.endFill();
      // Sweeping ink-roller highlight
      const rollX = Math.round(207 + (0.5 + 0.5 * Math.cos(t * 2.6)) * 16);
      gFront.beginFill(0xfef3c7, 0.55);
      gFront.drawRect(rollX, 250, 2, 6);
      gFront.endFill();
      // Freshly printed parchment sheet pulse on stack (234, 265)
      if (pressCycle < -0.5) {
        gFront.beginFill(0xfef9c3, 0.65);
        gFront.drawPolygon([226, 265, 236, 260, 246, 265, 236, 270]);
        gFront.endFill();
      }
    }

    // 4. Subtle sunlit quill-glints on SE desks (408, 266) & (472, 232)
    const qPulse = 0.5 + 0.5 * Math.sin(t * 4.5);
    gFront.beginFill(0xfef08a, 0.35 + qPulse * 0.45);
    gFront.drawRect(425, 256, 2, 2);
    gFront.drawRect(489, 222, 2, 2);
    gFront.endFill();

    // 5. Floating golden sunlit dust motes through diagonal arched window shafts
    const dust = m.particles.dust;
    for (let i = 0; i < dust.length; i++) {
      const d = dust[i];
      const dx = 140 + ((d.x + t * d.vx) % 360);
      const dy = 82 + ((d.y + t * d.vy + Math.sin(t * 1.4 + d.phase) * 5) % 175);
      const tw = 0.30 + 0.55 * (0.5 + 0.5 * Math.sin(t * 2.5 + d.phase));
      gFront.beginFill(0xfef08a, tw);
      gFront.drawRect(Math.round(dx), Math.round(dy), d.size, d.size);
      gFront.endFill();
    }
  }

  function drawAcademyOceanVfx(m, t, dt) {
    const gBack = m.vfxBackGfx;
    const gFront = m.vfxFrontGfx;
    gBack.clear();
    gFront.clear();

    const boost = clamp(m.boostTimer / 4.5, 0, 1);
    const spinMul = 1 + boost * 2.2;
    m.astrolabeAngle += dt * 0.78 * spinMul;
    const a = m.astrolabeAngle;

    const px = 320;
    const py = 216;

    // 1. Expanding concentric cyan sonar ripples on central reflection pool (320, 216)
    for (let i = 0; i < 3; i++) {
      const p = (t * (0.38 + boost * 0.35) + i / 3) % 1.0;
      gBack.lineStyle(1.4, 0xa5f3fc, (1 - p) * (0.68 + boost * 0.25));
      gBack.drawEllipse(px, py, 12 + p * 64, 6 + p * 34);
    }
    gBack.lineStyle(0);

    // 2. Soft luminous projection cone rising from reflection pool up to star-chart hologram
    gFront.beginFill(0x22d3ee, 0.09 + boost * 0.08);
    gFront.drawPolygon([px - 54, py - 4, px - 28, 146, px + 28, 146, px + 54, py - 4]);
    gFront.endFill();
    gFront.beginFill(0x67e8f9, 0.08 + boost * 0.07);
    gFront.drawPolygon([px - 30, py - 2, px - 14, 152, px + 14, 152, px + 30, py - 2]);
    gFront.endFill();

    // 3. Stacked rotating hydro-acoustic holographic rings hovering over pool
    const rings = [
      { y: 192, rx: 46, ry: 20, col: 0x22d3ee, alpha: 0.72 },
      { y: 174, rx: 36, ry: 15, col: 0x67e8f9, alpha: 0.85 },
      { y: 158, rx: 22, ry: 9, col: 0xcffafe, alpha: 0.90 }
    ];
    for (let r = 0; r < rings.length; r++) {
      const rg = rings[r];
      const bob = Math.sin(t * 2.1 + r * 1.1) * 2.2;
      gFront.lineStyle(1.3, rg.col, rg.alpha);
      gFront.drawEllipse(px, rg.y + bob, rg.rx, rg.ry);
      // Rotating scan ticks along ring
      const tickAng = a * (r % 2 === 0 ? 1 : -1.3) + r;
      const tx = px + Math.cos(tickAng) * rg.rx;
      const ty = rg.y + bob + Math.sin(tickAng) * rg.ry;
      gFront.lineStyle(0);
      gFront.beginFill(0xffffff, 0.95);
      gFront.drawCircle(Math.round(tx), Math.round(ty), 2.1);
      gFront.endFill();
    }

    // 4. 3D-orbiting hydro-acoustic constellation dots & connecting star-chart lines
    const nodes = [];
    for (let i = 0; i < 10; i++) {
      const ang = a * (i % 2 === 0 ? 0.9 : -0.7) + (Math.PI * 2 * i) / 10;
      const rad = 16 + (i % 3) * 14;
      const nyBase = 160 + (i % 4) * 10;
      nodes.push({
        x: px + Math.cos(ang) * rad,
        y: nyBase + Math.sin(ang) * (rad * 0.42) + Math.sin(t * 2.5 + i) * 2
      });
    }
    gFront.lineStyle(1, 0x67e8f9, 0.48 + boost * 0.25);
    for (let i = 0; i < nodes.length; i++) {
      const n1 = nodes[i];
      const n2 = nodes[(i + 1) % nodes.length];
      gFront.moveTo(n1.x, n1.y);
      gFront.lineTo(n2.x, n2.y);
      if (i % 2 === 0) {
        const n3 = nodes[(i + 3) % nodes.length];
        gFront.moveTo(n1.x, n1.y);
        gFront.lineTo(n3.x, n3.y);
      }
    }
    gFront.lineStyle(0);
    for (let i = 0; i < nodes.length; i++) {
      const nd = nodes[i];
      gFront.beginFill(0x22d3ee, 0.45);
      gFront.drawCircle(nd.x, nd.y, 3.2);
      gFront.endFill();
      gFront.beginFill(0xffffff, 0.95);
      gFront.drawCircle(nd.x, nd.y, 1.5);
      gFront.endFill();
    }

    // 5. Shimmering bioluminescent marine specimen glass columns: (118, 198), (320, 100), (522, 198)
    const cols = [
      { x: 118, yTop: 162, yBot: 230 },
      { x: 320, yTop: 68, yBot: 136 },
      { x: 522, yTop: 162, yBot: 230 }
    ];
    for (let c = 0; c < cols.length; c++) {
      const col = cols[c];
      const glow = 0.12 + 0.08 * Math.sin(t * 2.4 + c * 2.1);
      gFront.beginFill(0x67e8f9, glow);
      gFront.drawRoundedRect(col.x - 13, col.yTop, 26, col.yBot - col.yTop, 8);
      gFront.endFill();
      for (let b = 0; b < 4; b++) {
        const p = (t * 0.34 + c * 0.27 + b * 0.25) % 1.0;
        const bx = col.x + Math.sin(t * 2.6 + b * 2 + c) * 6;
        const by = lerp(col.yBot, col.yTop, p);
        gFront.beginFill(0xcffafe, Math.sin(p * Math.PI) * 0.85);
        gFront.drawCircle(Math.round(bx), Math.round(by), b % 2 === 0 ? 1.6 : 1.1);
        gFront.endFill();
      }
    }

    // 6. Rising micro-bubbles from reflection pool & pearl-plate workbench glints
    for (let i = 0; i < 12; i++) {
      const p = (t * (0.36 + boost * 0.3) + i * 0.09) % 1.0;
      const ang = i * 1.1 + t * 0.5;
      const bx = px + Math.cos(ang) * (20 + (i % 4) * 14);
      const by = py + Math.sin(ang) * 18 - p * 68;
      gFront.beginFill(0xa5f3fc, Math.sin(p * Math.PI) * 0.72);
      gFront.drawCircle(Math.round(bx), Math.round(by), i % 3 === 0 ? 1.8 : 1.1);
      gFront.endFill();
    }

    // Workbench acoustic stylus pulse glints at SW (200, 250) & SE (440, 250)
    const bp = 0.45 + 0.55 * Math.sin(t * 4.2);
    gFront.beginFill(0xa5f3fc, bp * 0.8);
    gFront.drawCircle(208, 246, 2);
    gFront.drawCircle(434, 246, 2);
    gFront.endFill();
  }

  function drawHarborLandVfx(m, t) {
    const gBack = m.vfxBackGfx;
    const gFront = m.vfxFrontGfx;
    gBack.clear();
    gFront.clear();

    const boost = clamp(m.boostTimer / 4.5, 0, 1);

    // 1. NE Arched Seaside Doorway (x: 416..454, y: 98..172): turquoise water glints & gently bobbing ship pennant/rigging
    for (let i = 0; i < 7; i++) {
      const wy = 128 + i * 6;
      const phase = t * 2.6 + i * 1.4;
      const wx = 420 + ((Math.sin(phase) * 0.5 + 0.5) * 24);
      const len = 5 + (i % 3) * 3;
      const alpha = 0.35 + 0.45 * (0.5 + 0.5 * Math.cos(phase * 1.3));
      gBack.beginFill(0xfefce8, alpha);
      gBack.drawRect(Math.round(wx), wy, len, 1.5);
      gBack.endFill();
    }
    // Gently bobbing ship pennant & swaying sunlit rigging highlight inside archway
    const shipBob = Math.sin(t * 1.85) * 1.6;
    const waveTip = Math.sin(t * 5.2) * 2.0;
    gBack.beginFill(0xb91c1c, 0.90);
    gBack.drawPolygon([
      426, Math.round(112 + shipBob),
      440, Math.round(115 + shipBob + waveTip * 0.6),
      426, Math.round(118 + shipBob)
    ]);
    gBack.endFill();
    gBack.beginFill(0xfbbf24, 0.90);
    gBack.drawRect(426, Math.round(114 + shipBob), 6, 2);
    gBack.endFill();

    // Subtle sunlit shimmer on stone threshold right inside doorway
    gBack.beginFill(0xfef3c7, 0.08 + 0.05 * Math.sin(t * 2.0));
    gBack.drawPolygon([410, 186, 444, 202, 376, 236, 338, 218]);
    gBack.endFill();

    // 2. SW Brass Coin-Scale Desk (scale pivot at 223, 226): rocking balance beam + glinting gold coins
    const pivotX = 223;
    const pivotY = 226;
    const tilt = Math.sin(t * (1.9 + boost * 4.5)) * (0.12 + boost * 0.14);
    const arm = 10.5;
    const lx = pivotX - Math.cos(tilt) * arm;
    const ly = pivotY - Math.sin(tilt) * arm;
    const rx = pivotX + Math.cos(tilt) * arm;
    const ry = pivotY + Math.sin(tilt) * arm;

    // Gleaming animated bronze-gold balance beam & suspended pans aligned to desk scale
    gFront.lineStyle(2.0, 0x92400e, 0.85);
    gFront.moveTo(lx, ly + 1);
    gFront.lineTo(rx, ry + 1);
    gFront.lineStyle(1.3, 0xfbbf24, 0.92);
    gFront.moveTo(lx, ly);
    gFront.lineTo(rx, ry);
    gFront.lineStyle(1, 0xd97706, 0.78);
    gFront.moveTo(lx, ly);
    gFront.lineTo(lx, ly + 10);
    gFront.moveTo(rx, ry);
    gFront.lineTo(rx, ry + 10);
    gFront.lineStyle(0);
    gFront.beginFill(0xd97706, 0.92);
    gFront.drawEllipse(Math.round(lx), Math.round(ly + 11), 4.5, 2.0);
    gFront.drawEllipse(Math.round(rx), Math.round(ry + 11), 4.5, 2.0);
    gFront.endFill();
    gFront.beginFill(0xfef08a, 0.88);
    gFront.drawRect(Math.round(lx - 2), Math.round(ly + 10), 4, 1);
    gFront.drawRect(Math.round(rx - 2), Math.round(ry + 10), 4, 1);
    gFront.drawCircle(pivotX, pivotY, 1.5);
    gFront.endFill();

    // Gold coin glints on scale desk (208, 250) & (262, 256)
    const coinPts = [
      { x: 208, y: 249, p: 0.2 },
      { x: 215, y: 253, p: 1.8 },
      { x: 261, y: 256, p: 3.1 },
      { x: 268, y: 252, p: 4.7 }
    ];
    for (let i = 0; i < coinPts.length; i++) {
      const cp = coinPts[i];
      const gl = Math.pow(0.5 + 0.5 * Math.sin(t * 3.8 + cp.p), 4);
      if (gl > 0.25) {
        gFront.beginFill(0xfffbeb, gl);
        gFront.drawRect(cp.x - 2, cp.y, 5, 1);
        gFront.drawRect(cp.x, cp.y - 2, 1, 5);
        gFront.endFill();
      }
    }

    // 3. SE Coastal Chart Table (center 418, 258): animated trade-route marker dots & voyage pulse
    const route = [
      { x: 394, y: 262 },
      { x: 407, y: 256 },
      { x: 420, y: 254 },
      { x: 432, y: 249 },
      { x: 444, y: 246 }
    ];
    for (let i = 0; i < route.length - 1; i++) {
      gFront.lineStyle(1.3, 0xfbbf24, 0.55 + boost * 0.35);
      gFront.moveTo(route[i].x, route[i].y);
      gFront.lineTo(route[i + 1].x, route[i + 1].y);
    }
    gFront.lineStyle(0);
    // Pulsing port beacons on chart
    for (let i = 0; i < route.length; i += 2) {
      const pt = route[i];
      const pulse = 0.5 + 0.5 * Math.sin(t * 3.4 + i);
      gFront.beginFill(0xfde047, 0.72 + pulse * 0.28);
      gFront.drawCircle(pt.x, pt.y, 2.0 + pulse * 0.8);
      gFront.endFill();
    }
    // Moving trade-ship marker gliding along sea route
    const prog = (t * (0.34 + boost * 0.5)) % 1.0;
    const segF = prog * (route.length - 1);
    const idx = Math.min(route.length - 2, Math.floor(segF));
    const frac = segF - idx;
    const mx = lerp(route[idx].x, route[idx + 1].x, frac);
    const my = lerp(route[idx].y, route[idx + 1].y, frac);
    gFront.beginFill(0xffffff, 0.96);
    gFront.drawCircle(Math.round(mx), Math.round(my), 2.2);
    gFront.endFill();

    // 4. Warm sunlit dust motes drifting from harbor archway
    const dust = m.particles.dust;
    for (let i = 0; i < 14; i++) {
      const d = dust[i];
      const dx = 280 + ((d.x + t * d.vx * 1.1) % 180);
      const dy = 135 + ((d.y + t * d.vy) % 120);
      const tw = 0.26 + 0.42 * (0.5 + 0.5 * Math.sin(t * 2.2 + d.phase));
      gFront.beginFill(0xfef3c7, tw);
      gFront.drawRect(Math.round(dx), Math.round(dy), d.size, d.size);
      gFront.endFill();
    }
  }

  function drawHarborOceanVfx(m, t) {
    const gBack = m.vfxBackGfx;
    const gFront = m.vfxFrontGfx;
    gBack.clear();
    gFront.clear();

    const boost = clamp(m.boostTimer / 4.5, 0, 1);

    // 1. NE Huge Circular Submarine Docking Viewport (center 428, 120, r ~ 52)
    // Glowing docking beacon lights on deep-sea freighter hull
    const beacons = [
      { x: 400, y: 108, p: 0.0 },
      { x: 435, y: 114, p: 1.2 },
      { x: 466, y: 133, p: 2.4 },
      { x: 422, y: 128, p: 3.6 }
    ];
    const hoverY = Math.sin(t * 1.6) * 1.4;
    for (let i = 0; i < beacons.length; i++) {
      const b = beacons[i];
      const glow = 0.45 + 0.55 * Math.sin(t * (3.6 + boost * 3.0) + b.p);
      gBack.beginFill(0x22d3ee, glow * 0.35);
      gBack.drawCircle(b.x, Math.round(b.y + hoverY), 5.5);
      gBack.endFill();
      gBack.beginFill(0xcffafe, 0.72 + glow * 0.28);
      gBack.drawCircle(b.x, Math.round(b.y + hoverY), 2.0);
      gBack.endFill();
    }

    // Subtle stern thruster micro-bubbles inside viewport glass
    for (let i = 0; i < 8; i++) {
      const p = (t * (0.52 + boost * 0.4) + i * 0.125) % 1.0;
      const bx = 396 - p * 18;
      const by = 114 + Math.sin(t * 5 + i * 1.9) * 5 - p * 10;
      gBack.beginFill(0xa5f3fc, (1 - p) * 0.72);
      gBack.drawCircle(Math.round(bx), Math.round(by), i % 2 === 0 ? 1.8 : 1.1);
      gBack.endFill();
    }

    // Luminous docking collar ring pulse around viewport perimeter
    const ringGlow = 0.24 + 0.18 * Math.sin(t * 2.8) + boost * 0.25;
    gBack.lineStyle(1.8, 0x67e8f9, ringGlow);
    gBack.drawEllipse(428, 120, 48, 56);
    gBack.lineStyle(0);

    // 2. Glowing Pressurized Floor Guide-Strips pulsing smoothly down the airlock runway
    const strips = [
      { x0: 364, y0: 148, x1: 150, y1: 254, n: 4 },
      { x0: 408, y0: 174, x1: 324, y1: 216, n: 3 },
      { x0: 450, y0: 194, x1: 286, y1: 272, n: 4 }
    ];
    for (let s = 0; s < strips.length; s++) {
      const st = strips[s];
      gBack.lineStyle(2.2, 0x22d3ee, 0.24 + boost * 0.24);
      gBack.moveTo(st.x0, st.y0);
      gBack.lineTo(st.x1, st.y1);
      gBack.lineStyle(0);
      for (let k = 0; k < st.n; k++) {
        const p = (t * (0.42 + boost * 0.55) + k / st.n + s * 0.15) % 1.0;
        const px = lerp(st.x0, st.x1, p);
        const py = lerp(st.y0, st.y1, p);
        const a = Math.sin(p * Math.PI) * (0.78 + boost * 0.22);
        gBack.beginFill(0xcffafe, a);
        gBack.drawEllipse(Math.round(px), Math.round(py), 5, 2.5);
        gBack.endFill();
      }
    }

    // 3. SE Acoustic Current-Chart Console (isometric screen x: 404..478, y: 228..262, center 441, 245)
    // Sweeping crisp cyan scanline across the holographic water-current console
    const scanP = (t * (0.48 + boost * 0.55)) % 1.0;
    const scanX = lerp(408, 474, scanP);
    const scanYTop = lerp(244, 228, scanP);
    const scanYBot = lerp(260, 244, scanP);
    gFront.lineStyle(1.6, 0xcffafe, 0.82);
    gFront.moveTo(Math.round(scanX), Math.round(scanYTop));
    gFront.lineTo(Math.round(scanX + 4), Math.round(scanYBot));
    gFront.lineStyle(0);

    // Flowing current-flow vector pulses across the chart screen
    for (let i = 0; i < 4; i++) {
      const p = (t * 0.55 + i * 0.25) % 1.0;
      const cx = lerp(412, 470, p);
      const cy = lerp(250, 236, p) + Math.sin(p * Math.PI * 3 + t * 2) * 3;
      gFront.beginFill(0x67e8f9, Math.sin(p * Math.PI) * 0.92);
      gFront.drawRect(Math.round(cx), Math.round(cy), 4, 2);
      gFront.endFill();
    }
    // Pulsing trade-node blips
    const bPulse = 0.5 + 0.5 * Math.sin(t * 4.0);
    gFront.beginFill(0xffffff, 0.72 + bPulse * 0.28);
    gFront.drawCircle(424, 248, 1.8);
    gFront.drawCircle(458, 239, 1.8);
    gFront.endFill();

    // 4. SW Acoustic Balance Console (228, 232) rocking sea-glass indicator + pearl sphere sheen
    const tilt = Math.sin(t * (2.0 + boost * 4.0)) * 0.14;
    gFront.lineStyle(1.4, 0x67e8f9, 0.92);
    gFront.moveTo(228 - Math.cos(tilt) * 9, 231 - Math.sin(tilt) * 9);
    gFront.lineTo(228 + Math.cos(tilt) * 9, 231 + Math.sin(tilt) * 9);
    gFront.lineStyle(0);
    gFront.beginFill(0xcffafe, 0.85);
    gFront.drawCircle(252, 246, 2.0 + 0.5 * Math.sin(t * 3.5));
    gFront.endFill();

    // Iridescent sheen pulse on NW pearl spheres
    const pearls = [
      { x: 138, y: 170 }, { x: 162, y: 158 }, { x: 188, y: 146 },
      { x: 140, y: 204 }, { x: 164, y: 192 }, { x: 188, y: 180 }
    ];
    for (let i = 0; i < pearls.length; i++) {
      const sh = Math.pow(0.5 + 0.5 * Math.sin(t * 2.1 + i * 1.1), 3);
      gFront.beginFill(0xcffafe, sh * 0.45);
      gFront.drawCircle(pearls[i].x, pearls[i].y, 3.2);
      gFront.endFill();
    }
  }

  function drawHallLandVfx(m, t, state) {
    const gBack = m.vfxBackGfx;
    const gFront = m.vfxFrontGfx;
    gBack.clear();
    gFront.clear();

    const boost = clamp(m.boostTimer / 4.5, 0, 1);
    const unified = !!(state && state.unified);
    const wonders = getWonders(state);
    const flick = 0.88 + 0.12 * Math.sin(t * 13.4) + 0.05 * Math.cos(t * 24.7);

    // 1. Central Ceremonial Hearth Brazier (320, 212) — stronger golden imperial glow when unified!
    const hx = 320;
    const hy = 211;
    const glowScale = (unified ? 1.32 : 1.0) + boost * 0.35;

    // Warm golden ceremonial floor illumination over circular stepped dais
    gBack.beginFill(unified ? 0xfbbf24 : 0xf97316, clamp(0.16 * glowScale * flick, 0.08, 0.34));
    gBack.drawEllipse(hx, 220, 48 * glowScale, 25 * glowScale);
    gBack.endFill();
    if (unified) {
      // Imperial golden aura ring on mosaic rotunda floor
      const ringA = 0.32 + 0.16 * Math.sin(t * 2.6) + boost * 0.22;
      gBack.lineStyle(1.6, 0xfef08a, ringA);
      gBack.drawEllipse(hx, 223, 84, 44);
      gBack.lineStyle(0);
    }

    // Crackling 3-tone pixel flame tongues rising out of brazier bowl (320, 211)
    const outerCol = unified ? 0xf59e0b : 0xea580c;
    const midCol = unified ? 0xfbbf24 : 0xf97316;
    const coreCol = unified ? 0xfef9c3 : 0xfde047;
    const flames = [
      { ox: -5, h: (11 + Math.sin(t * 14.2) * 3) * glowScale, w: 4.0 },
      { ox: 0, h: (16 + Math.cos(t * 11.9) * 4) * glowScale, w: 5.5 },
      { ox: 5, h: (11 + Math.sin(t * 16.5 + 1.8) * 3) * glowScale, w: 4.0 }
    ];
    for (let i = 0; i < flames.length; i++) {
      const fl = flames[i];
      const sway = Math.sin(t * 9.5 + i * 2.0) * 1.8;
      gFront.beginFill(outerCol, 0.90);
      gFront.drawPolygon([hx + fl.ox - fl.w, hy, hx + fl.ox + sway, hy - fl.h, hx + fl.ox + fl.w, hy]);
      gFront.endFill();
      gFront.beginFill(midCol, 0.92);
      gFront.drawPolygon([hx + fl.ox - fl.w * 0.65, hy, hx + fl.ox + sway * 0.8, hy - fl.h * 0.72, hx + fl.ox + fl.w * 0.65, hy]);
      gFront.endFill();
    }
    gFront.beginFill(coreCol, 0.95 * flick);
    gFront.drawEllipse(hx, hy - 4, 4.5, 3.8);
    gFront.endFill();

    // Rising ceremonial ember sparks
    for (let i = 0; i < 10; i++) {
      const p = (t * (0.42 + (i % 3) * 0.12) + i * 0.13) % 1.0;
      const ex = hx + Math.sin(t * 3.2 + i * 2.1) * (5 + p * 12);
      const ey = hy - 8 - p * (44 + (unified ? 16 : 0) + boost * 14);
      gFront.beginFill(i % 2 === 0 ? coreCol : midCol, (1 - p) * 0.92);
      gFront.drawRect(Math.round(ex), Math.round(ey), 2, 2);
      gFront.endFill();
    }

    // 2. North Wonder Architectural Relief Table (320, 128) — only show unlocked or started wonders!
    const wUnlock = getWonderUnlockFlags(state);
    const hasAnyWonderVisible = wUnlock.stone || wUnlock.bronze || wUnlock.iron;
    const totalStages = wonders.stone + wonders.bronze + wonders.iron;
    if (hasAnyWonderVisible) {
      const models = [
        { key: 'stone', x: 286, y: 124, stage: wonders.stone, visible: wUnlock.stone },
        { key: 'bronze', x: 320, y: 114, stage: wonders.bronze, visible: wUnlock.bronze },
        { key: 'iron', x: 352, y: 118, stage: wonders.iron, visible: wUnlock.iron }
      ];

      // Golden/amber halo shimmer around miniature 3D Wonder relief models
      const haloPulse = 0.08 + 0.05 * Math.sin(t * 2.8) + (totalStages > 0 ? 0.04 : 0) + boost * 0.10;
      gBack.beginFill(0xfde047, haloPulse);
      gBack.drawEllipse(320, 122, 52, 22);
      gBack.endFill();

      // Per-Wonder shimmer & live 4-pip golden progress bar cleanly positioned along table apron (y=141)
      for (let i = 0; i < models.length; i++) {
        const md = models[i];
        if (!md.visible) continue;
        if (md.stage > 0) {
          const mp = 0.45 + 0.55 * Math.sin(t * 3.2 + i * 1.4);
          gFront.beginFill(0xfef08a, 0.08 + (md.stage / 4) * 0.10 * mp);
          gFront.drawCircle(md.x, md.y, 11 + md.stage * 1.2);
          gFront.endFill();
          // Completed Wonder (4/4) gets a regal golden glint star at summit
          if (md.stage >= 4) {
            gFront.beginFill(0xfffbeb, 0.65 + 0.35 * mp);
            gFront.drawRect(md.x - 4, md.y - 16, 9, 1);
            gFront.drawRect(md.x, md.y - 20, 1, 9);
            gFront.endFill();
          }
        }

        // 4 crisp architectural stage pips right on the wooden table front apron under each Wonder model
        const barX = md.x - 10;
        const barY = 141;
        gFront.beginFill(0x1c1208, 0.82);
        gFront.drawRoundedRect(barX - 2, barY - 2, 23, 7, 2);
        gFront.endFill();
        for (let s = 0; s < 4; s++) {
          const lit = s < md.stage;
          const px = barX + s * 5;
          gFront.beginFill(lit ? 0xfde047 : 0x57422d, lit ? 0.98 : 0.75);
          gFront.drawRect(px, barY, 3, 3);
          gFront.endFill();
        }
      }
    }

    // Sunlit clerestory dust motes
    const dust = m.particles.dust;
    for (let i = 0; i < 16; i++) {
      const d = dust[i];
      const dx = 160 + ((d.x + t * d.vx * 0.8) % 320);
      const dy = 74 + ((d.y + t * d.vy * 0.9) % 150);
      const tw = 0.24 + 0.45 * (0.5 + 0.5 * Math.sin(t * 2.2 + d.phase));
      gFront.beginFill(0xfef08a, tw);
      gFront.drawRect(Math.round(dx), Math.round(dy), d.size, d.size);
      gFront.endFill();
    }
  }

  function drawHallOceanVfx(m, t, state) {
    const gBack = m.vfxBackGfx;
    const gFront = m.vfxFrontGfx;
    gBack.clear();
    gFront.clear();

    const boost = clamp(m.boostTimer / 4.5, 0, 1);
    const unified = !!(state && state.unified);
    const wonders = getWonders(state);

    const px = 320;
    const py = 224;

    // 1. Central Hydrothermal Reflection Pool (320, 224) — concentric luminous cyan thermal ripples
    const ringCount = unified ? 4 : 3;
    for (let i = 0; i < ringCount; i++) {
      const p = (t * (0.36 + boost * 0.32) + i / ringCount) % 1.0;
      gBack.lineStyle(unified ? 1.8 : 1.4, 0xa5f3fc, (1 - p) * (0.76 + boost * 0.22));
      gBack.drawEllipse(px, py, 10 + p * 66, 5 + p * 35);
    }
    gBack.lineStyle(0);

    if (unified) {
      // Majestic deep-sea unified resonance shimmer column above reflection pool
      const up = 0.10 + 0.06 * Math.sin(t * 2.4) + boost * 0.10;
      gFront.beginFill(0x67e8f9, up);
      gFront.drawPolygon([px - 42, py - 4, px - 24, 152, px + 24, 152, px + 42, py - 4]);
      gFront.endFill();
      gFront.lineStyle(1.4, 0xcffafe, 0.48 + 0.22 * Math.sin(t * 3.0));
      gFront.drawEllipse(px, 182, 34, 14);
      gFront.lineStyle(0);
    }

    // Ascending bioluminescent pearl-bubbles from reflection pool
    for (let i = 0; i < 16; i++) {
      const p = (t * (0.38 + (i % 4) * 0.08 + boost * 0.25) + i * 0.07) % 1.0;
      const ang = i * 1.35 + t * 0.4;
      const rad = 0.22 + (i % 5) * 0.16;
      const bx = px + Math.cos(ang) * 60 * rad;
      const by = py + Math.sin(ang) * 30 * rad - p * (54 + (unified ? 20 : 0));
      const a = Math.sin(p * Math.PI) * 0.85;
      gFront.lineStyle(1, 0xcffafe, a);
      gFront.beginFill(0x22d3ee, a * 0.35);
      gFront.drawCircle(Math.round(bx), Math.round(by), i % 3 === 0 ? 2.2 : 1.3);
      gFront.endFill();
    }
    gFront.lineStyle(0);

    // 2. North Seabed Wonder Architectural Relief Model (320, 128) — only show unlocked or started wonders!
    const wUnlock = getWonderUnlockFlags(state);
    const hasAnyWonderVisible = wUnlock.stone || wUnlock.bronze || wUnlock.iron;
    if (hasAnyWonderVisible) {
      const models = [
        { key: 'stone', x: 286, y: 124, stage: wonders.stone, visible: wUnlock.stone },
        { key: 'bronze', x: 320, y: 114, stage: wonders.bronze, visible: wUnlock.bronze },
        { key: 'iron', x: 352, y: 118, stage: wonders.iron, visible: wUnlock.iron }
      ];

      // Shimmering holographic blueprint beam canopy over table
      const holoA = 0.10 + 0.05 * Math.sin(t * 3.1) + boost * 0.12;
      gFront.beginFill(0x22d3ee, holoA);
      gFront.drawPolygon([268, 142, 278, 88, 362, 88, 372, 142]);
      gFront.endFill();
      // Horizontal holographic scan sweep rising across Wonder reliefs
      const scanY = Math.round(lerp(140, 94, (t * 0.42) % 1.0));
      gFront.lineStyle(1.2, 0xa5f3fc, 0.58);
      gFront.moveTo(274, scanY);
      gFront.lineTo(366, scanY);
      gFront.lineStyle(0);

      for (let i = 0; i < models.length; i++) {
        const md = models[i];
        if (!md.visible) continue;
        if (md.stage > 0) {
          const mp = 0.45 + 0.55 * Math.sin(t * 3.0 + i * 1.4);
          gFront.beginFill(0x67e8f9, 0.14 + (md.stage / 4) * 0.18 * mp);
          gFront.drawCircle(md.x, md.y, 12 + md.stage * 1.4);
          gFront.endFill();
          if (md.stage >= 4) {
            gFront.beginFill(0xffffff, 0.70 + 0.30 * mp);
            gFront.drawRect(md.x - 4, md.y - 16, 9, 1);
            gFront.drawRect(md.x, md.y - 20, 1, 9);
            gFront.endFill();
          }
        }

        // 4 crisp cyan holographic stage pips along the Wonder pedestal apron (y=141)
        const barX = md.x - 10;
        const barY = 141;
        gFront.beginFill(0x041421, 0.84);
        gFront.drawRoundedRect(barX - 2, barY - 2, 23, 7, 2);
        gFront.endFill();
        for (let s = 0; s < 4; s++) {
          const lit = s < md.stage;
          const pipX = barX + s * 5;
          gFront.beginFill(lit ? 0x67e8f9 : 0x164e63, lit ? 0.98 : 0.72);
          gFront.drawRect(pipX, barY, 3, 3);
          gFront.endFill();
        }
      }
    }

    // 3. Breathing bioluminescent pearl-orb colonnade pillars
    const orbs = [
      { x: 162, y: 95 }, { x: 220, y: 74 }, { x: 282, y: 62 },
      { x: 356, y: 62 }, { x: 418, y: 74 }, { x: 476, y: 95 }
    ];
    for (let i = 0; i < orbs.length; i++) {
      const glow = 0.30 + 0.25 * Math.sin(t * 2.2 + i * 0.9);
      gFront.beginFill(0x67e8f9, glow * 0.55);
      gFront.drawCircle(orbs[i].x, orbs[i].y, 6.5);
      gFront.endFill();
    }
  }

  // =========================================================================
  // Living Species Workers (Y-sorted on unobstructed floor lanes)
  // =========================================================================
  function buildFallbackWorkerGfx(isOcean) {
    const g = new window.PIXI.Graphics();
    // Graceful pixel figure fallback before sprite atlas resolves
    if (isOcean) {
      g.beginFill(0x0e7490, 0.95);
      g.drawEllipse(0, -14, 7, 8);
      g.endFill();
      g.beginFill(0x67e8f9, 0.95);
      g.drawEllipse(0, -18, 5, 4);
      g.endFill();
      g.beginFill(0x22d3ee, 0.85);
      g.drawRect(-5, -8, 2, 7);
      g.drawRect(-1, -7, 2, 7);
      g.drawRect(3, -8, 2, 7);
      g.endFill();
    } else {
      g.beginFill(0x92400e, 0.95);
      g.drawRoundedRect(-5, -16, 10, 11, 2);
      g.endFill();
      g.beginFill(0xfde68a, 0.95);
      g.drawCircle(0, -21, 4.2);
      g.endFill();
      g.beginFill(0x451a03, 0.95);
      g.drawRect(-4, -5, 3, 5);
      g.drawRect(1, -5, 3, 5);
      g.endFill();
    }
    return g;
  }

  function resolveWorkerTextureKey(core, speciesKey, isOcean) {
    if (core && core.assets && typeof core.assets.resolveHdActorKey === 'function') {
      return core.assets.resolveHdActorKey(speciesKey, isOcean);
    }
    return speciesKey;
  }

  function applyWorkerAnchor(core, sprite, texKey) {
    const fm = core && core.assets && typeof core.assets.getFrameMeta === 'function'
      ? core.assets.getFrameMeta(texKey)
      : null;
    if (fm && typeof fm.anchorX === 'number' && typeof fm.anchorY === 'number') {
      sprite.anchor.set(fm.anchorX, fm.anchorY);
    } else {
      sprite.anchor.set(0.5, 0.92);
    }
  }

  function computeWorkerScale(core, texKey, spTex, metaWorkerScale) {
    const targetH = Math.max(18, (metaWorkerScale || 0.60) * 48);
    const fm = core && core.assets && typeof core.assets.getFrameMeta === 'function'
      ? core.assets.getFrameMeta(texKey)
      : null;
    const h = (fm && fm.origH) || (spTex && spTex.orig && spTex.orig.height) || (spTex && spTex.height) || 48;
    return targetH / Math.max(1, h);
  }

  function createWorkers(m, core) {
    const PIXI = core.PIXI || window.PIXI;
    if (m.workerContainer) {
      m.workerContainer.removeChildren().forEach(function (c) {
        try { c.destroy({ children: true, texture: false, baseTexture: false }); } catch (_) { /* ignore */ }
      });
    }
    m.workers = [];

    const specs = m.meta.workers || [];
    const popCap = (m.lastState && typeof m.lastState.pop === 'number')
      ? Math.max(1, Math.floor(m.lastState.pop))
      : specs.length;
    const texKey = resolveWorkerTextureKey(core, m.speciesKey, m.isOcean);
    m.workerSpriteKey = texKey;
    const spTex = core.assets.getTexture(texKey);
    if (!spTex && texKey && !texKey.startsWith('hd_') && typeof core.assets.loadTexture === 'function') {
      core.assets.loadTexture(texKey);
    }
    const texReady = !!(spTex && spTex.baseTexture && spTex.baseTexture.valid);
    if (texReady && PIXI.SCALE_MODES && spTex.baseTexture.scaleMode !== PIXI.SCALE_MODES.LINEAR) {
      spTex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
    }
    const initScale = texReady ? computeWorkerScale(core, texKey, spTex, m.meta.workerScale) : m.meta.workerScale;

    for (let i = 0; i < specs.length && m.workers.length < popCap; i++) {
      const sp = specs[i];
      if (sp.minEra && m.era < sp.minEra) continue;

      const node = new PIXI.Container();
      const shadow = new PIXI.Graphics();
      shadow.beginFill(m.isOcean ? 0x02121f : 0x1c1209, m.isOcean ? 0.36 : 0.40);
      shadow.drawEllipse(0, 0, 9, 4);
      shadow.endFill();
      node.addChild(shadow);

      let sprite = null;
      let fallback = null;
      let boundKey = '';
      if (texReady) {
        sprite = new PIXI.Sprite(spTex);
        applyWorkerAnchor(core, sprite, texKey);
        sprite.scale.set(initScale, initScale);
        sprite.roundPixels = false;
        node.addChild(sprite);
        boundKey = texKey;
      } else {
        fallback = buildFallbackWorkerGfx(m.isOcean);
        node.addChild(fallback);
      }

      // Subtle work-spark / bubble indicator node on each worker
      const actionGfx = new PIXI.Graphics();
      node.addChild(actionGfx);

      node.position.set(sp.x0, sp.y0);
      node.zIndex = Math.round(sp.y0);
      m.workerContainer.addChild(node);

      m.workers.push({
        spec: sp,
        node: node,
        shadow: shadow,
        sprite: sprite,
        fallback: fallback,
        actionGfx: actionGfx,
        boundKey: boundKey,
        baseScale: initScale,
        x: sp.x0,
        y: sp.y0,
        facing: sp.faceWork || 1,
        progress: (sp.phase * 0.25) % 1.0,
        dir: 1,
        pauseTimer: 0.6 + (i % 3) * 0.7,
        working: true
      });
    }
  }

  function updateWorkers(m, core, dt, t) {
    const PIXI = core.PIXI || window.PIXI;
    const boostMul = m.boostTimer > 0 ? 1.55 : 1.0;
    const loco = m.locomotion;

    // Late-bind or upgrade to @2x HD miniature actor once hd_actors_atlas finishes loading
    const texKey = resolveWorkerTextureKey(core, m.speciesKey, m.isOcean);
    m.workerSpriteKey = texKey;
    const spTex = core.assets.getTexture(texKey);
    const texReady = !!(spTex && spTex.baseTexture && spTex.baseTexture.valid);
    if (texReady && PIXI.SCALE_MODES && spTex.baseTexture.scaleMode !== PIXI.SCALE_MODES.LINEAR) {
      spTex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
    }
    const targetScale = texReady ? computeWorkerScale(core, texKey, spTex, m.meta.workerScale) : m.meta.workerScale;

    for (let i = 0; i < m.workers.length; i++) {
      const w = m.workers[i];
      const sp = w.spec;

      if (texReady && (!w.sprite || w.boundKey !== texKey)) {
        if (w.fallback && w.fallback.parent) {
          w.fallback.parent.removeChild(w.fallback);
          try { w.fallback.destroy(); } catch (_) { /* ignore */ }
          w.fallback = null;
        }
        if (!w.sprite) {
          const spr = new PIXI.Sprite(spTex);
          spr.roundPixels = false;
          w.node.addChildAt(spr, 1);
          w.sprite = spr;
        } else {
          w.sprite.texture = spTex;
        }
        applyWorkerAnchor(core, w.sprite, texKey);
        w.baseScale = targetScale;
        w.boundKey = texKey;
        w.sprite.scale.set(w.baseScale, w.baseScale);
      }

      if (w.pauseTimer > 0) {
        w.pauseTimer -= dt * boostMul;
        w.working = true;
        w.facing = w.progress < 0.5 ? (sp.faceWork || 1) : -(sp.faceWork || 1);
      } else {
        w.working = false;
        const speed = (sp.speed || 0.3) * boostMul;
        w.progress += w.dir * speed * dt;
        if (w.progress >= 1) {
          w.progress = 1;
          w.dir = -1;
          w.pauseTimer = 1.8 + (i % 3) * 0.65;
        } else if (w.progress <= 0) {
          w.progress = 0;
          w.dir = 1;
          w.pauseTimer = 2.0 + ((i + 1) % 3) * 0.6;
        }
        const dx = (sp.x1 - sp.x0) * w.dir;
        if (Math.abs(dx) > 1) w.facing = dx >= 0 ? 1 : -1;
      }

      const easeP = w.progress * w.progress * (3 - 2 * w.progress);
      w.x = lerp(sp.x0, sp.x1, easeP);
      w.y = lerp(sp.y0, sp.y1, easeP);

      // Locomotion-aware bob & rhythmic work animation
      let bobY = 0;
      let rot = 0;
      if (loco === 'swim') {
        bobY = -3.5 + Math.sin(t * 2.5 + sp.phase) * 2.2;
        rot = Math.sin(t * 2.1 + sp.phase) * 0.06;
      } else if (loco === 'fly') {
        bobY = -5.0 + Math.sin(t * 5.2 + sp.phase) * 2.5;
      } else if (w.working) {
        const workFreq = m.roomId === 'forge' ? 6.8 : 3.2;
        bobY = -Math.abs(Math.sin(t * workFreq + sp.phase)) * (m.roomId === 'forge' ? 2.4 : 1.2);
        rot = Math.sin(t * workFreq + sp.phase) * (m.roomId === 'forge' ? 0.08 : 0.03);
      } else {
        bobY = -Math.abs(Math.sin(t * 7.5 + sp.phase)) * 2.2;
      }

      const visual = w.sprite || w.fallback;
      if (visual) {
        const baseScale = w.sprite ? (w.baseScale || m.meta.workerScale) : 1.0;
        visual.scale.set(baseScale * w.facing, baseScale);
        visual.y = bobY;
        visual.rotation = rot;
      }

      // Subtle rhythmic work feedback beside working artisan
      w.actionGfx.clear();
      if (w.working) {
        if (m.isOcean) {
          // Tiny exhaled aquatic micro-bubble rising gently
          const bp = (t * 0.65 + sp.phase) % 1.0;
          const bx = w.facing * 7 + Math.sin(t * 3 + sp.phase) * 2;
          const by = -16 - bp * 14;
          w.actionGfx.beginFill(0xa5f3fc, Math.sin(bp * Math.PI) * 0.72);
          w.actionGfx.drawCircle(Math.round(bx), Math.round(by), 1.3);
          w.actionGfx.endFill();
        } else if (m.roomId === 'forge' && i === 0) {
          // Tiny warm rhythmic tool glint beside lead smith
          const gp = Math.pow(0.5 + 0.5 * Math.sin(t * 6.8 + sp.phase), 4);
          if (gp > 0.35) {
            w.actionGfx.beginFill(0xfef08a, gp * 0.9);
            w.actionGfx.drawRect(w.facing * 9 - 1, -13, 3, 2);
            w.actionGfx.endFill();
          }
        }
      }

      w.node.position.set(w.x, w.y);
      w.node.zIndex = Math.round(w.y);
    }
  }

  // =========================================================================
  // Diegetic UI: Top-Left Header Pill, Bottom-Left Exit Pill, Bottom-Center Switcher,
  // Hover Highlights & Crisp Floating Action Tag
  // =========================================================================
  function hitTestArea(px, py, area) {
    const dx = (px - area.cx) / Math.max(1, area.rx);
    const dy = (py - area.cy) / Math.max(1, area.ry);
    return (dx * dx + dy * dy) <= 1.0;
  }

  function hitTestHotspot(px, py, hs) {
    for (let i = 0; i < hs.areas.length; i++) {
      if (hitTestArea(px, py, hs.areas[i])) {
        return hs.areas[i];
      }
    }
    return null;
  }

  function hitTestRect(px, py, r) {
    return !!(r && px >= r.x && px <= r.x + r.w && py >= r.y && py <= r.y + r.h);
  }

  function hasDomOverlay(core) {
    return !!(core && core.overlay && typeof core.overlay.syncLabels === 'function');
  }

  function handleRoomSwitch(m, core, pill, state, profile, burstX) {
    if (!m || !core || !pill || !pill.built) return false;
    const cx = typeof burstX === 'number'
      ? burstX
      : (pill.rect ? (pill.rect.x + pill.rect.w * 0.5) : VIEW_W * 0.5);
    const cy = pill.rect ? (pill.rect.y + 10) : (VIEW_H - 20);

    if (pill.roomId !== m.roomId) {
      core.spawnClickBurst(
        cx,
        cy,
        m.isOcean ? 0x67e8f9 : 0xfde047,
        8,
        false
      );
      switchToRoom(m, core, pill.roomId, state, profile);
    }
    return { handled: true, action: 'switch_room', room: pill.roomId };
  }

  function syncInteriorDomOverlay(m, core, state) {
    if (!m || !hasDomOverlay(core)) return false;

    const isOcean = m.isOcean;
    const unified = !!(state && state.unified);
    const unifiedTag = (m.roomId === 'hall' && unified) ? ' · ★大一统' : '';
    const items = [];

    // 1. Top-left crisp HiDPI room header
    items.push({
      id: 'int_header',
      text: m.meta.title,
      badge: m.meta.tierLabel + unifiedTag,
      badgeTone: isOcean ? 'sky' : 'gold',
      x: 10,
      y: 10,
      space: 'screen',
      align: 'top-left',
      clampEdge: false,
      variant: 'header',
      isOcean: isOcean,
      clickable: false
    });

    // 2. Bottom-left crisp HiDPI Exit button
    items.push({
      id: 'int_exit',
      text: '← 走出室内',
      x: 10,
      y: 348,
      space: 'screen',
      align: 'bottom-left',
      clampEdge: false,
      variant: 'exit',
      isOcean: isOcean,
      hovered: !!m.hoveredExit,
      clickable: true,
      onClick: function () {
        triggerExitInterior(m, core);
      },
      onHover: function (h) {
        if (!mounted || mounted !== m) return;
        m.hoveredExit = !!h;
        if (core && typeof core.onHoverChange === 'function') {
          if (h) {
            core.onHoverChange({
              id: 'interior_exit',
              title: '返回城区近景',
              label: '← 走出室内',
              tag: '层间导航',
              desc: m.isOcean ? '离开当前深海建筑舱室，返回对应海区近景。' : '走出当前建筑室内，返回对应功能城区近景。',
              extra: '也可通过顶部层级栏随时切换视角'
            });
          } else {
            core.onHoverChange(null);
          }
        }
      }
    });

    // 3. Bottom-center HiDPI Room-Switcher pills (STRICTLY ONLY built rooms; hidden when <= 1 room built!)
    const builtPills = (m.roomPills || []).filter(function (r) { return !!r.built; });
    if (builtPills.length > 1) {
      const stageW = (core && core.view && typeof core.view.getBoundingClientRect === 'function')
        ? (core.view.getBoundingClientRect().width || 860)
        : 860;
      const spacingV = clamp((92 / Math.max(360, stageW)) * VIEW_W, 54, 92);
      const count = builtPills.length;
      const groupCenterX = Math.max(120 + spacingV * ((count - 1) * 0.5), 344);

      for (let i = 0; i < count; i++) {
        const r = builtPills[i];
        const rx = Math.round(groupCenterX + (i - (count - 1) * 0.5) * spacingV);
        items.push({
          id: 'int_room_' + r.roomId,
          text: r.shortLabel,
          badge: '',
          badgeTone: 'slate',
          x: rx,
          y: 348,
          space: 'screen',
          align: 'bottom-center',
          clampEdge: false,
          variant: 'room',
          isOcean: isOcean,
          active: r.roomId === m.roomId,
          hovered: m.hoveredPillId === r.roomId,
          dimmed: false,
          clickable: true,
          title: r.title,
          onClick: function () {
            handleRoomSwitch(m, core, r, m.lastState, m.lastProfile, rx);
          },
          onHover: function (h) {
            if (!mounted || mounted !== m) return;
            if (h) {
              m.hoveredPillId = r.roomId;
              if (core && typeof core.onHoverChange === 'function') {
                core.onHoverChange({
                  id: 'room_pill_' + r.roomId,
                  title: r.title,
                  tag: r.roomId === m.roomId ? '当前室内' : '快速切换',
                  desc: r.roomId === m.roomId ? '当前正在查看此室内工坊。' : ('点击直接切换查看「' + r.title + '」。'),
                  extra: '点击切换查看其他已建室内'
                });
              }
            } else if (m.hoveredPillId === r.roomId) {
              m.hoveredPillId = null;
              if (core && typeof core.onHoverChange === 'function') {
                core.onHoverChange(null);
              }
            }
          }
        });
      }
    }

    // 4. Floating crisp HiDPI tag above currently hovered interactive hotspot
    if (m.hoveredHotspot) {
      const hs = m.hoveredHotspot;
      const area = m.hoveredArea || (hs.areas && hs.areas[0]);
      const hx = area ? area.cx : (hs.beaconX || VIEW_W * 0.5);
      const hy = area ? area.cy : (hs.beaconY || VIEW_H * 0.5);
      items.push({
        id: 'int_hotspot_hover',
        text: hs.label,
        badge: hs.tag || '',
        badgeTone: isOcean ? 'sky' : 'amber',
        x: hx,
        y: clamp(hy - 26, 38, VIEW_H - 54),
        space: 'screen',
        align: 'bottom',
        variant: 'hotspot',
        isOcean: isOcean,
        clickable: false
      });
    }

    core.overlay.syncLabels(items);
    return true;
  }

  function rebuildUiLayout(m, core, state) {
    const PIXI = core.PIXI || window.PIXI;
    // Clean up existing UI Text textures cleanly
    for (let i = 0; i < m.uiTexts.length; i++) {
      try { m.uiTexts[i].destroy(true); } catch (_) { /* ignore */ }
    }
    m.uiTexts.length = 0;
    m.uiContainer.removeChildren();

    const isOcean = m.isOcean;
    const unified = !!(state && state.unified);

    // 1. Hotspot overlay graphics (always kept in WebGL UI layer above filter for beacons & reticles!)
    const hotspotGfx = new PIXI.Graphics();
    m.uiContainer.addChild(hotspotGfx);
    m.hotspotGfx = hotspotGfx;

    // Prefer native HiDPI DOM overlay for ALL text plates, exit button, room tabs & hover tags!
    if (hasDomOverlay(core)) {
      m.hoverTagContainer = null;
      m.hoverTagBg = null;
      m.hoverTagText = null;
      m.headerText = null;
      m.exitPill = null;
      m.roomPills = [];
      for (let i = 0; i < ROOM_IDS.length; i++) {
        const rid = ROOM_IDS[i];
        const built = isRoomBuilt(rid, state) || rid === m.roomId;
        if (!built) continue;
        const rMeta = getRoomMeta(rid, isOcean, m.era, state);
        m.roomPills.push({
          roomId: rid,
          title: rMeta.title,
          shortLabel: rMeta.shortLabel,
          built: true,
          rect: null,
          bg: null,
          txt: null
        });
      }
      drawInteractiveUi(m, m.time);
      syncInteriorDomOverlay(m, core, state);
      return;
    }

    const fontFamily = 'system-ui, "PingFang SC", "Microsoft YaHei", sans-serif';
    const bgHex = isOcean ? 0x061926 : 0x1a120b;
    const borderHex = isOcean ? 0x22d3ee : 0xd97706;
    const brightBorderHex = isOcean ? 0x67e8f9 : 0xfde047;
    const textFill = isOcean ? '#cffafe' : '#fef3c7';
    const subFill = isOcean ? '#67e8f9' : '#fbbf24';

    const hoverTagContainer = new PIXI.Container();
    hoverTagContainer.visible = false;
    const hoverTagBg = new PIXI.Graphics();
    const hoverTagText = new PIXI.Text('', {
      fontFamily: fontFamily,
      fontSize: 10,
      fontWeight: '700',
      fill: textFill
    });
    m.uiTexts.push(hoverTagText);
    hoverTagContainer.addChild(hoverTagBg);
    hoverTagContainer.addChild(hoverTagText);
    m.uiContainer.addChild(hoverTagContainer);
    m.hoverTagContainer = hoverTagContainer;
    m.hoverTagBg = hoverTagBg;
    m.hoverTagText = hoverTagText;

    // 2. Top-left compact room header + metallurgy/era tier pill (legacy fallback)
    const headerGfx = new PIXI.Graphics();
    const unifiedTag = (m.roomId === 'hall' && unified) ? ' · ★大一统' : '';
    const headerStr = m.meta.title + '  ·  ' + m.meta.tierLabel + unifiedTag;
    const headerText = new PIXI.Text(headerStr, {
      fontFamily: fontFamily,
      fontSize: 10,
      fontWeight: '700',
      fill: textFill
    });
    m.uiTexts.push(headerText);
    const hw = Math.ceil(headerText.width) + 18;
    headerGfx.beginFill(bgHex, 0.78);
    headerGfx.lineStyle(1, borderHex, 0.65);
    headerGfx.drawRoundedRect(10, 10, hw, 20, 4);
    headerGfx.endFill();
    headerGfx.lineStyle(0);
    headerGfx.beginFill(brightBorderHex, 0.95);
    headerGfx.drawCircle(18, 20, 2.2);
    headerGfx.endFill();
    headerText.position.set(24, 14);
    m.uiContainer.addChild(headerGfx);
    m.uiContainer.addChild(headerText);
    m.headerText = headerText;

    // 3. Bottom-left Exit Pill ('← 走出室内', legacy fallback)
    const exitText = new PIXI.Text('← 走出室内', {
      fontFamily: fontFamily,
      fontSize: 10,
      fontWeight: '700',
      fill: textFill
    });
    m.uiTexts.push(exitText);
    const exitW = Math.ceil(exitText.width) + 16;
    const exitRect = { x: 10, y: VIEW_H - 28, w: exitW, h: 20 };
    const exitBg = new PIXI.Graphics();
    exitText.position.set(exitRect.x + 8, exitRect.y + 4);
    m.uiContainer.addChild(exitBg);
    m.uiContainer.addChild(exitText);
    m.exitPill = { rect: exitRect, bg: exitBg, text: exitText };

    // 4. Bottom-center Room-Switcher Pills (ONLY built rooms; hidden if <= 1 room built!)
    const builtRoomIds = ROOM_IDS.filter(function (rid) {
      return isRoomBuilt(rid, state) || rid === m.roomId;
    });
    const pillSpecs = [];
    let totalW = 0;
    const gap = 5;
    if (builtRoomIds.length > 1) {
      for (let i = 0; i < builtRoomIds.length; i++) {
        const rid = builtRoomIds[i];
        const rMeta = getRoomMeta(rid, isOcean, m.era, state);
        const txt = new PIXI.Text(rMeta.shortLabel, {
          fontFamily: fontFamily,
          fontSize: 10,
          fontWeight: rid === m.roomId ? '700' : '600',
          fill: rid === m.roomId ? subFill : textFill
        });
        m.uiTexts.push(txt);
        const pw = Math.ceil(txt.width) + 14;
        pillSpecs.push({
          roomId: rid,
          title: rMeta.title,
          shortLabel: rMeta.shortLabel,
          built: true,
          w: pw,
          h: 20,
          txt: txt,
          bg: new PIXI.Graphics()
        });
        totalW += pw + (i > 0 ? gap : 0);
      }
    }

    const safeLeft = exitRect.x + exitRect.w + 14;
    let curX = Math.max(safeLeft, Math.round((VIEW_W - totalW) * 0.5) + 14);
    const pillY = VIEW_H - 28;
    m.roomPills = [];
    for (let i = 0; i < pillSpecs.length; i++) {
      const ps = pillSpecs[i];
      const rect = { x: curX, y: pillY, w: ps.w, h: ps.h };
      ps.txt.position.set(rect.x + 7, rect.y + 4);
      ps.txt.alpha = 1.0;
      m.uiContainer.addChild(ps.bg);
      m.uiContainer.addChild(ps.txt);
      m.roomPills.push({
        roomId: ps.roomId,
        title: ps.title,
        shortLabel: ps.shortLabel,
        built: true,
        rect: rect,
        bg: ps.bg,
        txt: ps.txt
      });
      curX += ps.w + gap;
    }

    drawInteractiveUi(m, m.time);
  }

  function drawInteractiveUi(m, t) {
    const isOcean = m.isOcean;
    const bgHex = isOcean ? 0x061926 : 0x1a120b;
    const activeBgHex = isOcean ? 0x0c344d : 0x3b230d;
    const borderHex = isOcean ? 0x22d3ee : 0xd97706;
    const brightBorderHex = isOcean ? 0x67e8f9 : 0xfde047;

    // 1. Hotspot subtle beacon dots & crisp hover highlight outlines
    const g = m.hotspotGfx;
    g.clear();
    const hotspots = m.meta.hotspots || [];
    for (let i = 0; i < hotspots.length; i++) {
      const hs = hotspots[i];
      const hovered = m.hoveredHotspot && m.hoveredHotspot.id === hs.id;
      const pulse = 0.5 + 0.5 * Math.sin(t * 3.4 + i * 1.9);

      if (hovered) {
        const area = m.hoveredArea || hs.areas[0];
        // Soft glowing ellipse highlight & crisp pixel brackets around hovered station
        g.beginFill(brightBorderHex, 0.11 + pulse * 0.06);
        g.drawEllipse(area.cx, area.cy, area.rx * 0.88, area.ry * 0.84);
        g.endFill();
        g.lineStyle(1.6, brightBorderHex, 0.82 + pulse * 0.18);
        g.drawEllipse(area.cx, area.cy, area.rx * 0.88, area.ry * 0.84);
        g.lineStyle(0);

        // Crisp 4-corner reticle accents
        const bx = Math.round(area.rx * 0.74);
        const by = Math.round(area.ry * 0.68);
        g.lineStyle(1.5, 0xffffff, 0.90);
        g.moveTo(area.cx - bx, area.cy - by + 5); g.lineTo(area.cx - bx, area.cy - by); g.lineTo(area.cx - bx + 5, area.cy - by);
        g.moveTo(area.cx + bx - 5, area.cy - by); g.lineTo(area.cx + bx, area.cy - by); g.lineTo(area.cx + bx, area.cy - by + 5);
        g.moveTo(area.cx - bx, area.cy + by - 5); g.lineTo(area.cx - bx, area.cy + by); g.lineTo(area.cx - bx + 5, area.cy + by);
        g.moveTo(area.cx + bx - 5, area.cy + by); g.lineTo(area.cx + bx, area.cy + by); g.lineTo(area.cx + bx, area.cy + by - 5);
        g.lineStyle(0);
      } else {
        // Ultra-subtle breathing pixel shimmer pip so players spot interactive stations cleanly
        const bx = hs.beaconX;
        const by = hs.beaconY;
        g.lineStyle(1, brightBorderHex, 0.28 + pulse * 0.36);
        g.drawCircle(bx, by, 3.5 + pulse * 2.5);
        g.lineStyle(0);
        g.beginFill(brightBorderHex, 0.55 + pulse * 0.35);
        g.drawCircle(bx, by, 1.8);
        g.endFill();
      }
    }

    // Legacy canvas hover action pill (skipped when HiDPI DOM overlay is active)
    if (m.hoverTagContainer && m.hoverTagText && m.hoverTagBg) {
      if (m.hoveredHotspot) {
        const hs = m.hoveredHotspot;
        const area = m.hoveredArea || hs.areas[0];
        const label = hs.label;
        if (m.hoverTagText.text !== label) {
          m.hoverTagText.text = label;
        }
        const tw = Math.ceil(m.hoverTagText.width) + 14;
        const th = 18;
        const tx = clamp(Math.round(area.cx - tw * 0.5), 10, VIEW_W - tw - 10);
        const ty = clamp(Math.round(area.cy - area.ry * 0.85 - th - 4), 34, VIEW_H - 54);
        m.hoverTagBg.clear();
        m.hoverTagBg.beginFill(bgHex, 0.88);
        m.hoverTagBg.lineStyle(1, brightBorderHex, 0.92);
        m.hoverTagBg.drawRoundedRect(0, 0, tw, th, 4);
        m.hoverTagBg.endFill();
        m.hoverTagText.position.set(7, 3);
        m.hoverTagContainer.position.set(tx, ty);
        m.hoverTagContainer.visible = true;
      } else {
        m.hoverTagContainer.visible = false;
      }
    }

    // 2. Legacy Exit pill styling
    if (m.exitPill && m.exitPill.bg && m.exitPill.rect) {
      const r = m.exitPill.rect;
      const hov = m.hoveredExit;
      m.exitPill.bg.clear();
      m.exitPill.bg.beginFill(hov ? activeBgHex : bgHex, hov ? 0.94 : 0.78);
      m.exitPill.bg.lineStyle(1, hov ? brightBorderHex : borderHex, hov ? 0.98 : 0.62);
      m.exitPill.bg.drawRoundedRect(r.x, r.y, r.w, r.h, 4);
      m.exitPill.bg.endFill();
    }

    // 3. Legacy Room switcher pills styling
    for (let i = 0; i < m.roomPills.length; i++) {
      const p = m.roomPills[i];
      if (!p.bg || !p.txt || !p.rect) continue;
      const active = p.roomId === m.roomId;
      const hov = m.hoveredPillId === p.roomId;
      const alpha = active ? 0.96 : (p.built ? (hov ? 0.92 : 0.76) : (hov ? 0.64 : 0.42));
      p.bg.clear();
      p.bg.beginFill(active || hov ? activeBgHex : bgHex, alpha);
      p.bg.lineStyle(1, active || hov ? brightBorderHex : borderHex, active ? 0.98 : (p.built ? (hov ? 0.92 : 0.55) : 0.34));
      p.bg.drawRoundedRect(p.rect.x, p.rect.y, p.rect.w, p.rect.h, 4);
      p.bg.endFill();
      p.txt.alpha = active ? 1.0 : (p.built ? (hov ? 1.0 : 0.88) : (hov ? 0.76 : 0.46));
    }
  }

  // =========================================================================
  // Zone Action Dispatch & Navigation Helpers
  // =========================================================================
  function invokeZoneAction(core, zoneId, actionId, payload) {
    const worldApi = window.STARFIRE_WORLD || window.STARFIRE_CIV_SCENE;
    if (core && typeof core.onZoneAction === 'function') {
      core.onZoneAction(zoneId, actionId, payload);
      return true;
    }
    if (core && typeof core.emitZoneAction === 'function') {
      core.emitZoneAction(zoneId, actionId, payload);
      return true;
    }
    if (worldApi && typeof worldApi.triggerZoneAction === 'function') {
      worldApi.triggerZoneAction(zoneId, actionId, payload);
      return true;
    }
    if (worldApi && typeof worldApi.onZoneAction === 'function') {
      worldApi.onZoneAction(zoneId, actionId, payload);
      return true;
    }
    if (window.STARFIRE_CIV_DEBUG && typeof window.STARFIRE_CIV_DEBUG.handleZoneAction === 'function') {
      window.STARFIRE_CIV_DEBUG.handleZoneAction(zoneId, actionId, payload);
      return true;
    }
    return false;
  }

  function triggerExitInterior(m, core) {
    if (!m || m.exiting) return;
    m.exiting = true;
    const accent = m.isOcean ? 0x67e8f9 : 0xfde047;
    const bx = (m.exitPill && m.exitPill.rect) ? (m.exitPill.rect.x + m.exitPill.rect.w * 0.5) : 48;
    const by = (m.exitPill && m.exitPill.rect) ? (m.exitPill.rect.y + 10) : (VIEW_H - 20);
    core.spawnClickBurst(bx, by, accent, 10, false);

    core.startCloudZoomTransition('out', function () {
      m.exiting = false;
      const worldApi = window.STARFIRE_WORLD || window.STARFIRE_CIV_SCENE;
      if (worldApi && typeof worldApi.goUpLayer === 'function') {
        worldApi.goUpLayer();
      } else if (worldApi && typeof worldApi.exitToOverview === 'function') {
        worldApi.exitToOverview();
      }
    }, { isOcean: m.isOcean, duration: 0.42 });
  }

  function switchToRoom(m, core, targetRoomId, state, profile) {
    if (!m || targetRoomId === m.roomId) return;
    const worldApi = window.STARFIRE_WORLD || window.STARFIRE_CIV_SCENE;
    if (worldApi && typeof worldApi.setLayer === 'function') {
      worldApi.setLayer('interior', targetRoomId);
      return;
    }
    // Standalone fallback: cleanly remount target room inside current container
    interiorLayer.mount(core, m.container, targetRoomId, state, profile);
  }

  // =========================================================================
  // Layer 4 Mounted State & Lifecycle Implementation
  // =========================================================================
  let mounted = null;

  function applyBackdropTexture(m, core) {
    const PIXI = core.PIXI || window.PIXI;
    const key = 'interior_' + m.roomId + '_' + (m.isOcean ? 'ocean' : 'land');
    m.bgKey = key;

    const bindTex = function (tex) {
      if (!mounted || mounted !== m || !tex || !tex.baseTexture || !tex.baseTexture.valid) return;
      if (PIXI && PIXI.SCALE_MODES && tex.baseTexture.scaleMode !== PIXI.SCALE_MODES.LINEAR) {
        tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
      }
      const tw = (tex.orig && tex.orig.width) || tex.width || VIEW_W;
      const th = (tex.orig && tex.orig.height) || tex.height || VIEW_H;
      m.bgSprite.texture = tex;
      m.bgSprite.scale.set(VIEW_W / Math.max(1, tw), VIEW_H / Math.max(1, th));
      m.bgSprite.width = VIEW_W;
      m.bgSprite.height = VIEW_H;
      m.bgSprite.position.set(0, 0);
      m.bgSprite.roundPixels = false;
      m.bgSprite.visible = true;
      m.bgLoaded = true;
      if (m.bgFallbackGfx) m.bgFallbackGfx.visible = false;
    };

    const cached = core.assets.getTexture(key);
    if (cached && cached.baseTexture && cached.baseTexture.valid) {
      bindTex(cached);
      return;
    }

    if (typeof core.assets.loadTexture === 'function') {
      core.assets.loadTexture(key).then(function (tex) {
        if (tex && tex.baseTexture && tex.baseTexture.valid) {
          bindTex(tex);
        }
      });
    }
  }

  function buildBuildingSignature(state) {
    if (!state || !state.buildings) return 'all';
    const b = state.buildings;
    const t = state.techs || {};
    const w = getWonders(state);
    const popCapped = Math.min(5, Math.max(1, Math.floor(state.pop || 1)));
    return [
      (b.smelter || 0) + (b.workshop || 0) + (b.glass_foundry || 0) + (b.steam_boiler || 0) > 0 ? 1 : 0,
      (b.library || 0) + (b.observatory || 0) + (b.printing_hall || 0) > 0 ? 1 : 0,
      (b.harbor_wharf || 0) + (b.market || 0) + (b.treasury_bank || 0) > 0 ? 1 : 0,
      (b.printing_hall || 0) > 0 ? 1 : 0,
      state.unified ? 1 : 0,
      popCapped,
      (w.stone > 0 || !!t.megalith_plan) ? 1 : 0,
      (w.bronze > 0 || !!t.ziggurat_blueprint) ? 1 : 0,
      (w.iron > 0 || !!t.iron_wonder_blueprint) ? 1 : 0
    ].join('|');
  }

  const interiorLayer = {
    id: 'interior',
    worldW: VIEW_W,
    worldH: VIEW_H,
    pannable: false,

    mount: function mount(core, container, subId, state, profile) {
      this.unmount(core);

      const PIXI = core.PIXI || window.PIXI;
      const roomId = normalizeRoomId(subId);
      const isOcean = detectIsOcean(state, profile);
      const era = detectEra(state);
      const speciesKey = detectSpeciesKey(state, profile, isOcean);
      const locomotion = detectLocomotion(speciesKey, profile, isOcean);
      const meta = getRoomMeta(roomId, isOcean, era, state);

      core.camera.configure({
        worldW: VIEW_W,
        worldH: VIEW_H,
        pannable: false,
        minZoom: 1.0,
        maxZoom: 1.0,
        startX: VIEW_W * 0.5,
        startY: VIEW_H * 0.5,
        startZoom: 1.0
      });

      const root = new PIXI.Container();
      root.name = 'layer4_interior_root_' + roomId;

      // Room visual subtree receives SeasonLightFilter
      const roomVisualContainer = new PIXI.Container();
      roomVisualContainer.name = 'interiorVisuals';

      const bgFallbackGfx = new PIXI.Graphics();
      bgFallbackGfx.beginFill(isOcean ? 0x051524 : 0x16100a, 1);
      bgFallbackGfx.drawRect(0, 0, VIEW_W, VIEW_H);
      bgFallbackGfx.endFill();
      roomVisualContainer.addChild(bgFallbackGfx);

      const bgSprite = new PIXI.Sprite(PIXI.Texture.EMPTY);
      bgSprite.width = VIEW_W;
      bgSprite.height = VIEW_H;
      bgSprite.roundPixels = false;
      bgSprite.visible = false;
      roomVisualContainer.addChild(bgSprite);

      // Layered room animation graphics: back VFX (floor glows, water ripples, hearth base)
      const vfxBackGfx = new PIXI.Graphics();
      roomVisualContainer.addChild(vfxBackGfx);

      // Y-sorted living species workers container
      const workerContainer = new PIXI.Container();
      workerContainer.sortableChildren = true;
      roomVisualContainer.addChild(workerContainer);

      // Front VFX (flames, astrolabe, hologram, sparks, steam, bubbles, wonder pips)
      const vfxFrontGfx = new PIXI.Graphics();
      roomVisualContainer.addChild(vfxFrontGfx);

      let seasonFilter = null;
      const shaders = window.STARFIRE_WORLD_SHADERS;
      if (core.isWebGL && shaders && typeof shaders.createSeasonLightFilter === 'function') {
        seasonFilter = shaders.createSeasonLightFilter({
          renderer: core.renderer,
          season: getSeasonProgress(state, null),
          warmBoost: meta.warmBoost,
          isOcean: isOcean,
          vignette: 0.14,
          time: 0
        });
        if (seasonFilter) {
          roomVisualContainer.filterArea = new PIXI.Rectangle(0, 0, core.VIEW_W || VIEW_W, core.VIEW_H || VIEW_H);
          roomVisualContainer.filters = [seasonFilter];
        }
      }

      // Crisp screen-space diegetic UI above filter (no vignette darkening on text)
      const uiContainer = new PIXI.Container();
      uiContainer.name = 'interiorUi';

      root.addChild(roomVisualContainer);
      root.addChild(uiContainer);
      container.addChild(root);

      mounted = {
        core: core,
        container: container,
        root: root,
        roomVisualContainer: roomVisualContainer,
        bgFallbackGfx: bgFallbackGfx,
        bgSprite: bgSprite,
        vfxBackGfx: vfxBackGfx,
        workerContainer: workerContainer,
        vfxFrontGfx: vfxFrontGfx,
        uiContainer: uiContainer,
        seasonFilter: seasonFilter,
        roomId: roomId,
        isOcean: isOcean,
        era: era,
        speciesKey: speciesKey,
        workerSpriteKey: speciesKey,
        locomotion: locomotion,
        meta: meta,
        bgKey: '',
        bgLoaded: false,
        buildingSig: buildBuildingSignature(state),
        time: 0,
        boostTimer: 0,
        anvilTimer: 0.4,
        anvilFlash: 0,
        astrolabeAngle: 0.55,
        sonarWaves: [],
        particles: createRoomParticles(roomId, isOcean),
        workers: [],
        uiTexts: [],
        hotspotGfx: null,
        hoverTagContainer: null,
        hoverTagBg: null,
        hoverTagText: null,
        headerText: null,
        exitPill: null,
        roomPills: [],
        hoveredHotspot: null,
        hoveredArea: null,
        hoveredExit: false,
        hoveredPillId: null,
        exiting: false,
        lastState: state || null,
        lastProfile: profile || null
      };

      applyBackdropTexture(mounted, core);
      createWorkers(mounted, core);
      rebuildUiLayout(mounted, core, state);

      // Render an immediate frame 0 of live room VFX so instant screenshots show full vibrancy
      this.update(core, 0.016, 0.4, state, profile, null);
    },

    unmount: function unmount(core) {
      if (!mounted) return;
      const m = mounted;
      mounted = null;

      const c = core || m.core;
      if (c && c.overlay && typeof c.overlay.clear === 'function') {
        c.overlay.clear(false);
      }

      if (m.roomVisualContainer) {
        m.roomVisualContainer.filters = null;
      }
      for (let i = 0; i < m.uiTexts.length; i++) {
        try { m.uiTexts[i].destroy(true); } catch (_) { /* ignore */ }
      }
      m.uiTexts.length = 0;

      if (m.root) {
        if (m.root.parent) m.root.parent.removeChild(m.root);
        try {
          m.root.destroy({ children: true, texture: false, baseTexture: false });
        } catch (_) { /* ignore */ }
      }
      if (c && typeof c.setCursor === 'function') {
        c.setCursor('default');
      }
    },

    update: function update(core, dt, t, state, profile, metaObj) {
      if (!mounted) return;
      const m = mounted;
      const step = clamp(typeof dt === 'number' && isFinite(dt) ? dt : (1 / 60), 0, 0.1);
      m.time = typeof t === 'number' && isFinite(t) ? t : (m.time + step);
      if (state) m.lastState = state;
      if (profile) m.lastProfile = profile;

      const st = state || m.lastState;
      const pr = profile || m.lastProfile;

      // Retry binding backdrop if async texture arrived, and keep 1280x720 HD map fit to exact 640x360 logical view
      if (!m.bgLoaded && m.bgKey) {
        const tex = core.assets.getTexture(m.bgKey);
        if (tex && tex.baseTexture && tex.baseTexture.valid) {
          applyBackdropTexture(m, core);
        }
      } else if (m.bgLoaded && m.bgSprite.visible &&
          (Math.abs(m.bgSprite.width - VIEW_W) > 0.5 || Math.abs(m.bgSprite.height - VIEW_H) > 0.5)) {
        applyBackdropTexture(m, core);
      }

      // Live state synchronization (ocean switch, era upgrade, species change, building unlock)
      const isOceanNow = detectIsOcean(st, pr);
      const eraNow = detectEra(st);
      const spNow = detectSpeciesKey(st, pr, isOceanNow);
      const bSigNow = buildBuildingSignature(st);

      if (isOceanNow !== m.isOcean || eraNow !== m.era || spNow !== m.speciesKey || bSigNow !== m.buildingSig) {
        const biomeChanged = isOceanNow !== m.isOcean;
        const workerChanged = biomeChanged || eraNow !== m.era || spNow !== m.speciesKey || bSigNow !== m.buildingSig;
        m.isOcean = isOceanNow;
        m.era = eraNow;
        m.speciesKey = spNow;
        m.locomotion = detectLocomotion(spNow, pr, isOceanNow);
        m.buildingSig = bSigNow;
        m.meta = getRoomMeta(m.roomId, isOceanNow, eraNow, st);
        if (biomeChanged) {
          m.bgLoaded = false;
          m.particles = createRoomParticles(m.roomId, isOceanNow);
          m.sonarWaves.length = 0;
          applyBackdropTexture(m, core);
        }
        if (workerChanged) {
          createWorkers(m, core);
        }
        rebuildUiLayout(m, core, st);
      } else if (m.roomId === 'hall') {
        // Keep Wonder tooltip summary fresh without rebuilding text meshes
        const hsWonder = m.meta.hotspots && m.meta.hotspots.find(function (h) { return h.id === 'hall_wonder'; });
        if (hsWonder) {
          hsWonder.extra = formatWonderSummary(st);
        }
      }

      if (m.boostTimer > 0) {
        m.boostTimer = Math.max(0, m.boostTimer - step);
      }

      // Update SeasonLightFilter uniforms
      if (m.seasonFilter) {
        m.seasonFilter.setSeason(getSeasonProgress(st, metaObj));
        m.seasonFilter.setOcean(m.isOcean);
        m.seasonFilter.setTime(m.time);
        const boostBonus = clamp(m.boostTimer / 4.5, 0, 1) * 0.35;
        m.seasonFilter.setWarmBoost(m.meta.warmBoost + boostBonus);
      }

      // Update room-specific live PixiJS VFX
      if (m.roomId === 'forge') {
        if (m.isOcean) drawForgeOceanVfx(m, m.time, step);
        else drawForgeLandVfx(m, m.time, step, st);
      } else if (m.roomId === 'academy') {
        if (m.isOcean) drawAcademyOceanVfx(m, m.time, step);
        else drawAcademyLandVfx(m, m.time, step, st);
      } else if (m.roomId === 'harbor') {
        if (m.isOcean) drawHarborOceanVfx(m, m.time);
        else drawHarborLandVfx(m, m.time);
      } else {
        if (m.isOcean) drawHallOceanVfx(m, m.time, st);
        else drawHallLandVfx(m, m.time, st);
      }

      // Update Y-sorted species workers, WebGL hotspot beacons & crisp HiDPI DOM overlay
      updateWorkers(m, core, step, m.time);
      drawInteractiveUi(m, m.time);
      syncInteriorDomOverlay(m, core, st);
    },

    onPointerMove: function onPointerMove(core, wx, wy, sx, sy) {
      if (!mounted) return null;
      const m = mounted;
      const px = typeof sx === 'number' ? sx : wx;
      const py = typeof sy === 'number' ? sy : wy;

      m.hoveredExit = false;
      m.hoveredPillId = null;
      m.hoveredHotspot = null;
      m.hoveredArea = null;

      // 1. Check legacy canvas Exit Pill (only when DOM overlay is not active)
      if (m.exitPill && m.exitPill.rect && hitTestRect(px, py, m.exitPill.rect)) {
        m.hoveredExit = true;
        core.setCursor('pointer');
        drawInteractiveUi(m, m.time);
        return {
          id: 'interior_exit',
          title: '返回城区近景',
          label: '← 走出室内',
          tag: '层间导航',
          desc: m.isOcean ? '离开当前深海建筑舱室，返回对应海区近景。' : '走出当前建筑室内，返回对应功能城区近景。',
          hint: '点击退出室内返回第 3 层城区',
          extra: '也可通过顶部面包屑跳转任意层级',
          effect: '返回第 3 层城区',
          cursor: 'pointer',
          sx: px,
          sy: py
        };
      }

      // 2. Check legacy canvas Room-Switcher Pills (only built rooms when DOM overlay is not active)
      for (let i = 0; i < m.roomPills.length; i++) {
        const pill = m.roomPills[i];
        if (!pill.built) continue;
        if (pill.rect && hitTestRect(px, py, pill.rect)) {
          m.hoveredPillId = pill.roomId;
          core.setCursor('pointer');
          drawInteractiveUi(m, m.time);
          return {
            id: 'room_pill_' + pill.roomId,
            title: pill.title,
            label: pill.shortLabel,
            tag: pill.roomId === m.roomId ? '当前室内' : '快速切换',
            desc: pill.roomId === m.roomId ? '当前正在查看此室内工坊。' : ('点击直接切换查看「' + pill.title + '」。'),
            hint: '点击切换室内房间',
            extra: '点击切换查看其他已建室内',
            cursor: 'pointer',
            sx: px,
            sy: py
          };
        }
      }

      // 3. Check Interactive Room Hotspots
      const hotspots = m.meta.hotspots || [];
      for (let i = 0; i < hotspots.length; i++) {
        const hs = hotspots[i];
        const hitArea = hitTestHotspot(px, py, hs);
        if (hitArea) {
          m.hoveredHotspot = hs;
          m.hoveredArea = hitArea;
          core.setCursor('pointer');
          drawInteractiveUi(m, m.time);
          syncInteriorDomOverlay(m, core, m.lastState);
          return {
            id: hs.id,
            title: hs.title,
            label: hs.label,
            tag: hs.tag,
            desc: hs.desc,
            hint: hs.extra,
            extra: hs.extra,
            effect: hs.extra,
            cursor: 'pointer',
            sx: hitArea.cx,
            sy: hitArea.cy
          };
        }
      }

      core.setCursor('default');
      drawInteractiveUi(m, m.time);
      syncInteriorDomOverlay(m, core, m.lastState);
      return null;
    },

    onPointerClick: function onPointerClick(core, wx, wy, sx, sy, state, profile) {
      if (!mounted) return false;
      const m = mounted;
      const px = typeof sx === 'number' ? sx : wx;
      const py = typeof sy === 'number' ? sy : wy;
      const st = state || m.lastState;
      const pr = profile || m.lastProfile;

      // 1. Legacy canvas Exit Pill -> Layer 3 District
      if (m.exitPill && m.exitPill.rect && hitTestRect(px, py, m.exitPill.rect)) {
        triggerExitInterior(m, core);
        return { handled: true, action: 'exit_interior', room: m.roomId };
      }

      // 2. Legacy canvas Room-Switcher Pills
      for (let i = 0; i < m.roomPills.length; i++) {
        const pill = m.roomPills[i];
        if (pill.rect && hitTestRect(px, py, pill.rect)) {
          return handleRoomSwitch(m, core, pill, st, pr);
        }
      }

      // 3. Interactive Room Hotspots
      const hotspots = m.meta.hotspots || [];
      for (let i = 0; i < hotspots.length; i++) {
        const hs = hotspots[i];
        const hitArea = hitTestHotspot(px, py, hs);
        if (hitArea) {
          // Trigger dramatic local room flare/boost animation!
          m.boostTimer = 5.0;
          if (m.roomId === 'forge') {
            if (m.isOcean) {
              m.sonarWaves.push({ x: hitArea.cx, y: hitArea.cy, age: 0, life: 0.78, maxRx: 44, maxRy: 24 });
            } else if (hs.sub === 'anvil') {
              m.anvilFlash = 0.28;
              spawnAnvilSparks(m, 243, 222, 16, false);
            } else {
              spawnAnvilSparks(m, 256, 174, 14, false);
            }
          }

          core.spawnClickBurst(px, py, hs.burstColor, 14, false);

          const payload = {
            room: m.roomId,
            x: Math.round(px),
            y: Math.round(py)
          };
          if (hs.sub && hs.sub !== 'furnace' && hs.sub !== 'astrolabe' && hs.sub !== 'scale' && hs.sub !== 'council' && hs.sub !== 'wonder') {
            payload.sub = hs.sub;
          }

          const dispatched = invokeZoneAction(core, hs.zoneId, hs.actionId, payload);
          if (!dispatched) {
            // Standalone visual feedback hint when civ_engine is not attached
            core.spawnFloatingHint(
              hs.label + ' ✓',
              px,
              py - 12,
              m.isOcean ? '#67e8f9' : '#fef08a',
              false
            );
          }

          return {
            handled: true,
            dispatched: dispatched,
            zoneId: hs.zoneId,
            actionId: hs.actionId,
            action: hs.actionId,
            payload: payload
          };
        }
      }

      return false;
    },

    onEraTransition: function onEraTransition(core, newEra) {
      if (!mounted) return;
      const m = mounted;
      const nextEra = clamp(Math.round(newEra || m.era), 1, 4);
      m.era = nextEra;
      m.boostTimer = 5.5;
      m.meta = getRoomMeta(m.roomId, m.isOcean, nextEra, m.lastState);
      createWorkers(m, core);
      rebuildUiLayout(m, core, m.lastState);

      core.spawnClickBurst(VIEW_W * 0.5, VIEW_H * 0.48, m.isOcean ? 0x67e8f9 : 0xfde047, 18, false);
      core.spawnFloatingHint(
        '工坊演进 · ' + m.meta.tierLabel,
        VIEW_W * 0.5,
        VIEW_H * 0.42,
        m.isOcean ? '#cffafe' : '#fef08a',
        false
      );
    },

    getDebugInfo: function getDebugInfo() {
      if (!mounted) return { mounted: false, id: 'interior' };
      const m = mounted;
      return {
        mounted: true,
        id: 'interior',
        roomId: m.roomId,
        isOcean: m.isOcean,
        era: m.era,
        speciesKey: m.speciesKey,
        workerSpriteKey: m.workerSpriteKey || m.speciesKey,
        bgKey: m.bgKey,
        bgLoaded: m.bgLoaded,
        hasSeasonFilter: !!m.seasonFilter,
        workerCount: m.workers.length,
        boostTimer: Math.round(m.boostTimer * 100) / 100,
        hotspots: (m.meta.hotspots || []).map(function (h) {
          return { id: h.id, actionId: h.actionId, zoneId: h.zoneId, label: h.label };
        }),
        roomPills: m.roomPills.map(function (p) {
          return { roomId: p.roomId, built: p.built, active: p.roomId === m.roomId };
        })
      };
    }
  };

  window.STARFIRE_WORLD_LAYERS.interior = interiorLayer;
})();
