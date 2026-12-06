// 星火 · 第 1 时代（石器时代）416×234 像素视窗与五区子场景交互引擎
// 接口契约（供 S3 像素美术升级无缝替换）：
//   window.STARFIRE_STONE_SCENE = {
//     init(canvas, callbacks),
//     render(nowMs, dt, state, viewData),
//     resize(),
//     enterZone(zoneId),
//     exitToOverview(),
//     getActiveZone(),
//     getZoneList(),
//     spawnInteractiveHint(zoneId, text, color)
//   }
(function () {
  'use strict';

  const WORLD_W = 416;
  const WORLD_H = 234;
  const DATA = window.STARFIRE_STONE_DATA;
  const SHARED = window.STARFIRE_SHARED;

  // 4×4 Bayer 有序抖动矩阵（0..15）
  const BAYER4 = [
    [ 0,  8,  2, 10],
    [12,  4, 14,  6],
    [ 3, 11,  1,  9],
    [15,  7, 13,  5]
  ];

  // 子场景专属可交互点位（416×234 世界坐标）
  const SUBSCENE_HOTSPOTS = {
    hearth: [
      { id: 'stoke_fire',   x: 208, y: 126, r: 28, label: '添柴旺火', oceanLabel: '疏通热泉', desc: '点击拨旺篝火，鼓舞族人并收集营地零散物资' },
      { id: 'craft_bench',  x: 118, y: 162, r: 26, label: '石砧打磨', oceanLabel: '礁石工台', desc: '亲手打磨骨石或整理木料石块' },
      { id: 'elder_stone',  x: 304, y: 148, r: 26, label: '观晷记事', oceanLabel: '刻礁记潮', desc: '研究日晷与壁画，获得少量知识或灵感' }
    ],
    farm: [
      { id: 'harvest_crop', x: 186, y: 136, r: 34, label: '抢收食粮', oceanLabel: '采收藻贝', desc: '亲自巡田收割成熟作物 / 采收菌床或熏肉' },
      { id: 'tend_canal',   x: 304, y: 158, r: 28, label: '引水肥田', oceanLabel: '导引暖流', desc: '疏通水渠、除草翻土，收获额外口粮' }
    ],
    forest: [
      { id: 'chop_timber',  x: 146, y: 118, r: 34, label: '砍伐原木', oceanLabel: '收割巨藻', desc: '砍伐倒木与老树，快速获得木材' },
      { id: 'forage_berry', x: 286, y: 156, r: 28, label: '采摘野果', oceanLabel: '拾取礁贝', desc: '在林间灌木或珊瑚丛中采摘野生食物' }
    ],
    quarry: [
      { id: 'chip_stone',   x: 166, y: 112, r: 34, label: '撬采岩块', oceanLabel: '开采玄武礁', desc: '沿岩缝撬裂石块，获取石料' },
      { id: 'mine_copper',  x: 282, y: 102, r: 28, label: '敲采铜脉', oceanLabel: '采热泉铜矿', desc: '解锁探矿后可敲采孔雀石铜矿（此前产出优质燧石）' }
    ],
    river: [
      { id: 'hunt_fish',    x: 170, y: 142, r: 34, label: '渔猎取皮', oceanLabel: '洋流捕捞', desc: '沿河岸或海沟叉鱼追猎，获得食物与毛皮' },
      { id: 'patrol_watch', x: 308, y: 116, r: 28, label: '登台巡望', oceanLabel: '礁阵巡哨', desc: '击退来袭野兽或顺带巡猎附近资源' }
    ]
  };

  let displayCanvas = null;
  let displayCtx = null;
  let worldCanvas = null;
  let worldCtx = null;
  let prevSnapCanvas = null;
  let prevSnapCtx = null;
  let callbacks = {};

  let activeZone = 'overview';
  let transition = { active: false, t: 1, dur: 0.34, fromZone: 'overview', toZone: 'overview', focusX: 208, focusY: 117 };
  let pointerWorld = { x: -999, y: -999, inside: false };
  let hoveredTarget = null; // { kind: 'zone'|'action'|'raid', id, label, desc, x, y }
  let lastHoverKey = '';
  let lastState = null;
  let lastView = null;

  // 图片缓存：仅请求 STARFIRE_ASSET_PATHS 中已登记的键（零 404！）
  const imgCache = {};
  const floatingHints = [];
  const particles = [];

  // 初始化少量环境粒子（雨滴/雪花/气泡/萤火）
  for (let i = 0; i < 42; i++) {
    particles.push({
      x: Math.random() * WORLD_W,
      y: Math.random() * WORLD_H,
      vx: -6 + Math.random() * 12,
      vy: 14 + Math.random() * 24,
      phase: Math.random() * Math.PI * 2,
      size: Math.random() < 0.35 ? 2 : 1
    });
  }

  function getImageByKey(key) {
    if (!key) return null;
    const manifest = window.STARFIRE_ASSET_PATHS || {};
    const url = manifest[key];
    if (!url) return null;
    if (imgCache[key]) return imgCache[key];
    const img = new Image();
    img.src = url;
    imgCache[key] = img;
    return img;
  }

  function pickMapImage(zoneId, profile) {
    const isOcean = !!(profile && profile.isAquatic);
    const isFungi = !!(profile && profile.isFungi);
    const candidates = [];

    if (zoneId === 'overview') {
      candidates.push(isOcean ? 'map_stone_overview_ocean' : 'map_stone_overview_land');
      candidates.push(isOcean ? 'map_ocean_den' : (isFungi ? 'map_fungal_underworld' : 'map_ceno_grassland'));
    } else if (zoneId === 'hearth') {
      candidates.push(isOcean ? 'map_stone_overview_ocean' : 'map_stone_hearth');
      candidates.push(isOcean ? 'map_ocean_den' : (isFungi ? 'map_fungal_underworld' : 'map_ceno_grassland'));
    } else if (zoneId === 'farm') {
      candidates.push(isOcean ? 'map_stone_overview_ocean' : 'map_stone_farm');
      candidates.push(isOcean ? 'map_sil_tidal' : (isFungi ? 'map_carb_swamp' : 'map_early_land'));
    } else if (zoneId === 'forest') {
      candidates.push(isOcean ? 'map_kelp_forest' : 'map_stone_forest');
      candidates.push(isOcean ? 'map_kelp_forest' : 'map_meso_forest');
    } else if (zoneId === 'quarry') {
      candidates.push('map_stone_quarry');
      candidates.push(isOcean ? 'map_ep1_hadean' : 'map_perm_basin');
    } else if (zoneId === 'river') {
      candidates.push('map_stone_river');
      candidates.push(isOcean ? 'map_ord_cephalopod_reef' : 'map_ceno_coast');
    }

    for (const k of candidates) {
      const img = getImageByKey(k);
      if (img && img.complete && img.naturalWidth > 0) return img;
    }
    return null;
  }

  function getZoneList() {
    return (DATA && DATA.ZONES ? DATA.ZONES : []).map(z => ({
      id: z.id,
      defaultName: z.defaultName,
      overviewPos: z.overviewPos.slice(),
      hotspotR: z.hotspotR,
      hint: z.hint
    }));
  }

  function getActiveZone() {
    return activeZone;
  }

  function snapshotWorld() {
    if (!prevSnapCtx || !worldCanvas) return;
    prevSnapCtx.clearRect(0, 0, WORLD_W, WORLD_H);
    prevSnapCtx.drawImage(worldCanvas, 0, 0);
  }

  function enterZone(zoneId) {
    if (!zoneId || zoneId === 'overview') {
      exitToOverview();
      return;
    }
    const z = DATA.ZONE_BY_ID[zoneId];
    if (!z || activeZone === zoneId) return;
    snapshotWorld();
    transition = {
      active: true,
      t: 0,
      dur: 0.34,
      fromZone: activeZone,
      toZone: zoneId,
      focusX: z.overviewPos[0],
      focusY: z.overviewPos[1]
    };
    activeZone = zoneId;
    hoveredTarget = null;
    if (callbacks.onEnterZone) callbacks.onEnterZone(zoneId);
  }

  function exitToOverview() {
    if (activeZone === 'overview') return;
    const prevZ = DATA.ZONE_BY_ID[activeZone];
    snapshotWorld();
    transition = {
      active: true,
      t: 0,
      dur: 0.30,
      fromZone: activeZone,
      toZone: 'overview',
      focusX: prevZ ? prevZ.overviewPos[0] : 208,
      focusY: prevZ ? prevZ.overviewPos[1] : 117
    };
    activeZone = 'overview';
    hoveredTarget = null;
    if (callbacks.onExitOverview) callbacks.onExitOverview();
  }

  function spawnInteractiveHint(zoneId, text, color) {
    if (zoneId && zoneId !== activeZone && activeZone !== 'overview') return;
    let x = 208;
    let y = 100;
    if (pointerWorld.inside) {
      x = Math.max(36, Math.min(WORLD_W - 36, pointerWorld.x));
      y = Math.max(26, Math.min(WORLD_H - 24, pointerWorld.y - 8));
    } else if (activeZone === 'overview' && zoneId && DATA.ZONE_BY_ID[zoneId]) {
      x = DATA.ZONE_BY_ID[zoneId].overviewPos[0];
      y = DATA.ZONE_BY_ID[zoneId].overviewPos[1] - 12;
    }
    floatingHints.push({
      x,
      y,
      text: String(text || ''),
      color: color || '#fef3c7',
      age: 0,
      life: 0.95
    });
  }

  // 像素风圆角牌匾文字绘制（保证清晰高对比）
  function drawPixelPill(ctx, cx, cy, text, opts) {
    const o = opts || {};
    ctx.save();
    ctx.font = o.font || 'bold 9px "PingFang SC","Microsoft YaHei",sans-serif';
    const tw = Math.ceil(ctx.measureText(text).width);
    const padX = o.padX || 5;
    const bw = tw + padX * 2;
    const bh = o.bh || 13;
    const bx = Math.round(cx - bw / 2);
    const by = Math.round(cy - bh / 2);

    ctx.fillStyle = o.bg || 'rgba(255, 251, 238, 0.92)';
    ctx.fillRect(bx, by, bw, bh);
    ctx.strokeStyle = o.border || '#78350f';
    ctx.lineWidth = 1;
    ctx.strokeRect(bx + 0.5, by + 0.5, bw - 1, bh - 1);

    ctx.fillStyle = o.fg || '#292524';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, Math.round(cx), Math.round(cy) + 0.5);
    ctx.restore();
  }

  // Bayer 4×4 棋盘格点光源（篝火暖光 / 热泉微光，不糊底图描边）
  function drawBayerGlow(ctx, cx, cy, radius, color, strength) {
    const r = Math.round(radius);
    const x0 = Math.max(0, Math.floor(cx - r));
    const y0 = Math.max(0, Math.floor(cy - r));
    const x1 = Math.min(WORLD_W - 1, Math.ceil(cx + r));
    const y1 = Math.min(WORLD_H - 1, Math.ceil(cy + r));
    ctx.fillStyle = color;
    for (let y = y0; y <= y1; y += 2) {
      const bRow = BAYER4[(y >> 1) & 3];
      for (let x = x0; x <= x1; x += 2) {
        const dx = x - cx;
        const dy = (y - cy) * 1.25;
        const d = Math.sqrt(dx * dx + dy * dy) / r;
        if (d >= 1) continue;
        const intensity = (1 - d) * (1 - d) * strength;
        if (intensity * 16 > bRow[(x >> 1) & 3]) {
          ctx.fillRect(x, y, 2, 2);
        }
      }
    }
  }

  // 绘制简易 2.5D 像素小窝棚 / 礁穴 / 树屋
  function drawPixelHut(ctx, x, y, profile) {
    const ix = Math.round(x);
    const iy = Math.round(y);
    ctx.fillStyle = 'rgba(20, 16, 10, 0.28)';
    ctx.fillRect(ix - 8, iy + 3, 16, 4);

    if (profile && profile.isAquatic) {
      // 礁石拱穴
      ctx.fillStyle = '#0f766e';
      ctx.fillRect(ix - 7, iy - 5, 14, 9);
      ctx.fillStyle = '#5eead4';
      ctx.fillRect(ix - 5, iy - 7, 10, 3);
      ctx.fillStyle = '#134e4a';
      ctx.fillRect(ix - 3, iy - 1, 6, 5);
    } else if (profile && profile.isFungi) {
      // 菌盖巢室
      ctx.fillStyle = '#d97706';
      ctx.fillRect(ix - 8, iy - 7, 16, 5);
      ctx.fillStyle = '#fef3c7';
      ctx.fillRect(ix - 4, iy - 2, 8, 6);
      ctx.fillStyle = '#fef9c3';
      ctx.fillRect(ix - 5, iy - 6, 2, 2);
      ctx.fillRect(ix + 2, iy - 5, 2, 2);
    } else {
      // 暖色草顶窝棚
      ctx.fillStyle = '#78350f';
      ctx.fillRect(ix - 6, iy - 2, 12, 6);
      ctx.fillStyle = '#d97706';
      ctx.fillRect(ix - 8, iy - 5, 16, 4);
      ctx.fillStyle = '#f59e0b';
      ctx.fillRect(ix - 5, iy - 8, 10, 3);
      ctx.fillStyle = '#292524';
      ctx.fillRect(ix - 2, iy, 4, 4);
    }
    // 1px 深色轮廓点缀
    ctx.strokeStyle = '#261e15';
    ctx.lineWidth = 1;
    ctx.strokeRect(ix - 7.5, iy - 5.5, 15, 9.5);
  }

  // 绘制跳跃篝火 / 热泉烟柱
  function drawHearthFire(ctx, x, y, t, hasFire, isOcean) {
    const ix = Math.round(x);
    const iy = Math.round(y);
    // 围石圈
    ctx.fillStyle = '#57534e';
    ctx.fillRect(ix - 7, iy + 1, 14, 4);
    ctx.fillStyle = '#292524';
    ctx.fillRect(ix - 5, iy + 2, 10, 2);

    if (!hasFire) return;
    const flick = Math.sin(t * 9.5) * 1.5;
    if (isOcean) {
      drawBayerGlow(ctx, ix, iy - 4, 24, 'rgba(94, 234, 212, 0.55)', 0.55);
      ctx.fillStyle = '#0d9488';
      ctx.fillRect(ix - 4, iy - 6, 8, 7);
      ctx.fillStyle = '#99f6e4';
      ctx.fillRect(ix - 2, iy - 9 + Math.round(flick * 0.5), 4, 6);
    } else {
      drawBayerGlow(ctx, ix, iy - 4, 28, 'rgba(251, 191, 36, 0.65)', 0.65);
      ctx.fillStyle = '#ea580c';
      ctx.fillRect(ix - 4, iy - 5, 8, 6);
      ctx.fillStyle = '#facc15';
      ctx.fillRect(ix - 3, iy - 8 + Math.round(flick), 6, 5);
      ctx.fillStyle = '#fef9c3';
      ctx.fillRect(ix - 1, iy - 6, 2, 3);
    }
  }

  // 绘制行走中的族人像素精灵
  function drawVillagers(ctx, t, state, viewData, anchors) {
    const sp = viewData && viewData.species;
    const pop = Math.max(1, Math.min(10, Math.floor((viewData && viewData.pop) || 1)));
    const spriteKey = sp && ((window.STARFIRE_ASSET_PATHS && window.STARFIRE_ASSET_PATHS[sp.id]) ? sp.id : sp.heroSprite);
    const spImg = getImageByKey(spriteKey);

    for (let i = 0; i < pop; i++) {
      const a = anchors[i % anchors.length];
      const ang = t * (0.45 + (i % 3) * 0.14) + i * 2.1;
      const vx = a[0] + Math.cos(ang) * (a[2] || 18);
      const vy = a[1] + Math.sin(ang * 0.8) * (a[3] || 10);
      const bob = Math.abs(Math.sin(t * 4.5 + i)) * 1.8;

      ctx.fillStyle = 'rgba(20, 16, 10, 0.30)';
      ctx.fillRect(Math.round(vx - 5), Math.round(vy + 4), 10, 3);

      if (spImg && spImg.complete && spImg.naturalWidth > 0) {
        const size = activeZone === 'overview' ? 14 : 18;
        ctx.drawImage(spImg, Math.round(vx - size / 2), Math.round(vy - size + 6 - bob), size, size);
      } else {
        ctx.fillStyle = '#0f766e';
        ctx.fillRect(Math.round(vx - 3), Math.round(vy - 6 - bob), 6, 8);
        ctx.fillStyle = '#fef3c7';
        ctx.fillRect(Math.round(vx - 2), Math.round(vy - 9 - bob), 4, 3);
      }
    }
  }

  // 绘制总览视图
  function renderOverview(ctx, t, state, viewData) {
    const profile = viewData.profile;
    const b = (state && state.buildings) || {};
    const techs = (state && state.techs) || {};
    const isOcean = !!(profile && profile.isAquatic);

    // 1. 区域微缩建筑状态点缀
    // 篝火区 [208, 124]
    drawHearthFire(ctx, 208, 126, t, !!techs.fire, isOcean);
    const hutCount = Math.min(5, b.housing || 0);
    const hutPos = [[186, 114], [230, 114], [184, 138], [232, 138], [208, 104]];
    for (let i = 0; i < hutCount; i++) {
      drawPixelHut(ctx, hutPos[i][0], hutPos[i][1], profile);
    }
    if ((b.totem || 0) > 0) {
      ctx.fillStyle = '#78350f';
      ctx.fillRect(206, 88, 4, 14);
      ctx.fillStyle = '#f59e0b';
      ctx.fillRect(203, 90, 10, 4);
    }

    // 农田区 [96, 162]
    const farmN = Math.min(4, b.farm || 0);
    for (let i = 0; i < farmN; i++) {
      const fx = 72 + (i % 2) * 24;
      const fy = 152 + Math.floor(i / 2) * 14;
      ctx.fillStyle = isOcean ? '#0d9488' : (profile.isFungi ? '#78350f' : '#854d0e');
      ctx.fillRect(fx, fy, 20, 10);
      ctx.fillStyle = isOcean ? '#5eead4' : (profile.isFungi ? '#fbbf24' : '#4ade80');
      ctx.fillRect(fx + 2, fy + 2, 16, 2);
      ctx.fillRect(fx + 2, fy + 6, 16, 2);
    }

    // 林地区 [92, 68]
    if ((b.lumber_camp || 0) > 0) {
      ctx.fillStyle = '#92400e';
      ctx.fillRect(82, 68, 18, 5);
      ctx.fillStyle = '#d97706';
      ctx.fillRect(84, 65, 14, 3);
    }

    // 矿崖区 [322, 68]
    if ((b.quarry_pit || 0) > 0 || (b.copper_mine || 0) > 0) {
      ctx.fillStyle = '#78716c';
      ctx.fillRect(312, 66, 18, 9);
      if ((b.copper_mine || 0) > 0) {
        ctx.fillStyle = '#2dd4bf';
        ctx.fillRect(316, 68, 4, 3);
        ctx.fillRect(323, 70, 3, 3);
      }
    }

    // 河岸区 [322, 164]
    if ((b.palisade || 0) > 0) {
      ctx.fillStyle = '#78350f';
      for (let i = 0; i < 6; i++) ctx.fillRect(306 + i * 5, 154, 3, 12);
    }

    // 2. 族人活动
    drawVillagers(ctx, t, state, viewData, [
      [208, 126, 28, 14],
      [98, 162, 18, 10],
      [96, 72, 16, 10],
      [318, 72, 16, 10],
      [318, 164, 18, 10]
    ]);

    // 3. 袭扰威胁警示
    const raid = viewData.raid;
    if (raid && raid.phase !== 'none') {
      const rz = DATA.ZONE_BY_ID[raid.zone] || DATA.ZONES[0];
      const rx = rz.overviewPos[0];
      const ry = rz.overviewPos[1] - 18;
      const pulse = 0.55 + 0.45 * Math.sin(t * 8);
      ctx.strokeStyle = `rgba(225, 29, 72, ${pulse.toFixed(2)})`;
      ctx.lineWidth = 2;
      ctx.strokeRect(rx - 18, ry - 12, 36, 24);
      const rImg = getImageByKey(raid.sprite);
      if (rImg && rImg.complete && rImg.naturalWidth > 0) {
        ctx.drawImage(rImg, rx - 10, ry - 10, 20, 20);
      }
      drawPixelPill(ctx, rx, ry - 16, raid.phase === 'warn' ? `预警: ${raid.name}` : `袭扰! 点击击退`, {
        bg: 'rgba(255, 241, 242, 0.96)',
        border: '#be123c',
        fg: '#9f1239'
      });
    }

    // 4. 五区可点击标牌
    for (const z of DATA.ZONES) {
      const [zx, zy] = z.overviewPos;
      const isHov = hoveredTarget && hoveredTarget.kind === 'zone' && hoveredTarget.id === z.id;
      const label = (profile && profile.zoneNames && profile.zoneNames[z.id]) || z.defaultName;

      if (isHov) {
        ctx.save();
        ctx.strokeStyle = '#fbbf24';
        ctx.lineWidth = 2;
        ctx.setLineDash([4, 2]);
        ctx.strokeRect(zx - 32, zy - 22, 64, 44);
        ctx.restore();
      }
      if (viewData.badgesVisible !== false || isHov) {
        drawPixelPill(ctx, zx, zy + 20, label, {
          bg: isHov ? 'rgba(254, 243, 199, 0.98)' : 'rgba(255, 252, 242, 0.88)',
          border: isHov ? '#b45309' : (isOcean ? '#0f766e' : '#92400e'),
          fg: isHov ? '#78350f' : '#261e15'
        });
      }
    }
  }

  // 绘制子场景视图
  function renderSubScene(ctx, t, state, viewData) {
    const profile = viewData.profile;
    const b = (state && state.buildings) || {};
    const techs = (state && state.techs) || {};
    const isOcean = !!(profile && profile.isAquatic);

    // 柔和聚焦暗角（突出子场景内容）
    ctx.fillStyle = 'rgba(20, 16, 10, 0.10)';
    ctx.fillRect(0, 0, WORLD_W, 18);

    if (activeZone === 'hearth') {
      drawHearthFire(ctx, 208, 128, t, !!techs.fire, isOcean);
      const count = Math.min(8, b.housing || 0);
      const slots = [[116, 94], [156, 82], [260, 82], [302, 96], [84, 140], [332, 138], [154, 178], [264, 178]];
      for (let i = 0; i < count; i++) drawPixelHut(ctx, slots[i][0], slots[i][1], profile);
      if ((b.workshop || 0) > 0) {
        ctx.fillStyle = '#78716c';
        ctx.fillRect(108, 158, 20, 10);
        ctx.fillStyle = '#d97706';
        ctx.fillRect(112, 153, 12, 5);
      }
      if ((b.kiln || 0) > 0) {
        drawBayerGlow(ctx, 260, 150, 22, 'rgba(249, 115, 22, 0.6)', 0.6);
        ctx.fillStyle = '#9a3412';
        ctx.fillRect(250, 142, 20, 16);
        ctx.fillStyle = '#facc15';
        ctx.fillRect(256, 150, 8, 6);
      }
      drawVillagers(ctx, t, state, viewData, [[208, 134, 65, 28], [130, 150, 26, 14], [295, 144, 26, 14]]);
    } else if (activeZone === 'farm') {
      const plots = Math.max(2, Math.min(8, (b.farm || 0) + 1));
      for (let i = 0; i < plots; i++) {
        const px = 92 + (i % 4) * 52;
        const py = 104 + Math.floor(i / 4) * 34;
        ctx.fillStyle = isOcean ? '#0f766e' : '#713f12';
        ctx.fillRect(px, py, 42, 22);
        ctx.strokeStyle = '#292524';
        ctx.strokeRect(px + 0.5, py + 0.5, 41, 21);
        const cropColor = isOcean ? '#5eead4' : (profile.isFungi ? '#f59e0b' : (viewData.season.id === 'winter' ? '#cbd5e1' : '#65a30d'));
        ctx.fillStyle = cropColor;
        for (let r = 0; r < 3; r++) {
          ctx.fillRect(px + 4, py + 4 + r * 6, 34, 3);
        }
      }
      if ((b.irrigation || 0) > 0) {
        ctx.fillStyle = '#0ea5e9';
        ctx.fillRect(298, 92, 12, 92);
        ctx.fillStyle = '#bae6fd';
        ctx.fillRect(302, 96 + Math.floor((t * 18) % 24), 4, 8);
      }
      drawVillagers(ctx, t, state, viewData, [[180, 136, 70, 26]]);
    } else if (activeZone === 'forest') {
      const trees = [[96, 86], [146, 98], [192, 82], [250, 92], [312, 88], [118, 154]];
      for (const [tx, ty] of trees) {
        ctx.fillStyle = isOcean ? '#115e59' : '#78350f';
        ctx.fillRect(tx - 3, ty, 6, 18);
        ctx.fillStyle = isOcean ? '#14b8a6' : '#15803d';
        ctx.fillRect(tx - 12, ty - 14, 24, 16);
        ctx.fillStyle = isOcean ? '#5eead4' : '#4ade80';
        ctx.fillRect(tx - 8, ty - 18, 16, 7);
      }
      drawVillagers(ctx, t, state, viewData, [[170, 140, 62, 22]]);
    } else if (activeZone === 'quarry') {
      // 阶梯岩壁 + 蓝绿孔雀石铜脉
      ctx.fillStyle = '#57534e';
      ctx.fillRect(72, 62, 272, 58);
      ctx.fillStyle = '#78716c';
      ctx.fillRect(92, 74, 232, 34);
      if (techs.prospecting || (b.copper_mine || 0) > 0) {
        ctx.fillStyle = '#0d9488';
        ctx.fillRect(264, 84, 34, 18);
        ctx.fillStyle = '#5eead4';
        ctx.fillRect(272, 88, 6, 5);
        ctx.fillRect(284, 93, 6, 5);
      }
      drawVillagers(ctx, t, state, viewData, [[200, 148, 72, 22]]);
    } else if (activeZone === 'river') {
      // 流动河湾水纹
      ctx.fillStyle = isOcean ? 'rgba(45, 212, 191, 0.25)' : 'rgba(56, 189, 248, 0.32)';
      ctx.fillRect(46, 118, 220, 46);
      ctx.fillStyle = '#e0f2fe';
      for (let i = 0; i < 6; i++) {
        const wx = 58 + ((i * 38 + Math.floor(t * 22)) % 196);
        const wy = 128 + (i % 3) * 12;
        ctx.fillRect(wx, wy, 12, 2);
      }
      if ((b.palisade || 0) > 0) {
        ctx.fillStyle = '#78350f';
        ctx.fillRect(298, 92, 20, 32);
        ctx.fillStyle = '#b45309';
        ctx.fillRect(294, 88, 28, 7);
      }
      drawVillagers(ctx, t, state, viewData, [[178, 152, 58, 18], [306, 136, 22, 12]]);
    }

    // 子场景交互热区
    const spots = SUBSCENE_HOTSPOTS[activeZone] || [];
    for (const s of spots) {
      const isHov = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === s.id;
      const lbl = isOcean ? (s.oceanLabel || s.label) : s.label;
      ctx.save();
      ctx.strokeStyle = isHov ? '#facc15' : 'rgba(255, 251, 235, 0.72)';
      ctx.lineWidth = isHov ? 2 : 1;
      ctx.setLineDash([3, 2]);
      ctx.beginPath();
      ctx.arc(s.x, s.y, s.r * 0.72, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();

      drawPixelPill(ctx, s.x, s.y + s.r * 0.72 + 8, lbl, {
        bg: isHov ? 'rgba(254, 243, 199, 0.98)' : 'rgba(255, 252, 240, 0.90)',
        border: isHov ? '#b45309' : '#0f766e',
        fg: isHov ? '#78350f' : '#134e4a'
      });
    }
  }

  // 天气与昼夜光效（严格像素化，不糊底图）
  function renderAtmosphere(ctx, dt, t, viewData) {
    const profile = viewData.profile;
    const isOcean = !!(profile && profile.isAquatic);
    const weather = viewData.weather || DATA.WEATHERS.sunny;

    // 昼夜色调
    if (viewData.isNight) {
      ctx.fillStyle = isOcean ? 'rgba(8, 34, 54, 0.34)' : 'rgba(18, 28, 52, 0.32)';
      ctx.fillRect(0, 0, WORLD_W, WORLD_H);
    }

    // 粒子动画
    for (const p of particles) {
      if (isOcean) {
        p.y -= (8 + (p.size * 5)) * dt;
        p.x += Math.sin(t * 2 + p.phase) * 4 * dt;
        if (p.y < 0) { p.y = WORLD_H; p.x = Math.random() * WORLD_W; }
        ctx.fillStyle = 'rgba(204, 251, 241, 0.55)';
        ctx.fillRect(Math.round(p.x), Math.round(p.y), p.size, p.size);
      } else if (weather.id === 'rain' || weather.id === 'storm') {
        p.y += (weather.id === 'storm' ? 120 : 85) * dt;
        p.x -= 22 * dt;
        if (p.y > WORLD_H) { p.y = -4; p.x = Math.random() * (WORLD_W + 40); }
        ctx.fillStyle = 'rgba(186, 230, 253, 0.65)';
        ctx.fillRect(Math.round(p.x), Math.round(p.y), 1, 5);
      } else if (weather.id === 'snow' || (viewData.season && viewData.season.id === 'winter')) {
        p.y += 22 * dt;
        p.x += Math.sin(t * 1.5 + p.phase) * 8 * dt;
        if (p.y > WORLD_H) { p.y = -2; p.x = Math.random() * WORLD_W; }
        ctx.fillStyle = 'rgba(248, 250, 252, 0.85)';
        ctx.fillRect(Math.round(p.x), Math.round(p.y), p.size, p.size);
      } else if (!viewData.isNight && weather.id === 'sunny') {
        p.y -= 5 * dt;
        p.x += Math.sin(t + p.phase) * 3 * dt;
        if (p.y < 0) { p.y = WORLD_H; p.x = Math.random() * WORLD_W; }
        ctx.fillStyle = 'rgba(254, 249, 195, 0.45)';
        ctx.fillRect(Math.round(p.x), Math.round(p.y), 1, 1);
      }
    }
  }

  // Bayer 4×4 溶解转场
  function drawTransitionOverlay(ctx) {
    if (!transition.active) return;
    const p = Math.max(0, Math.min(1, transition.t / transition.dur));
    if (p >= 1) {
      transition.active = false;
      return;
    }
    const thresh = Math.floor((1 - p) * 16);
    const cell = 4;
    ctx.save();
    for (let by = 0; by < WORLD_H; by += cell) {
      const row = BAYER4[(by / cell) & 3];
      for (let bx = 0; bx < WORLD_W; bx += cell) {
        if (row[(bx / cell) & 3] < thresh) {
          ctx.drawImage(prevSnapCanvas, bx, by, cell, cell, bx, by, cell, cell);
        }
      }
    }
    ctx.restore();
  }

  function renderFloatingHints(ctx, dt) {
    for (let i = floatingHints.length - 1; i >= 0; i--) {
      const h = floatingHints[i];
      h.age += dt;
      if (h.age >= h.life) {
        floatingHints.splice(i, 1);
        continue;
      }
      const alpha = Math.max(0, 1 - h.age / h.life);
      const yy = h.y - h.age * 24;
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.font = 'bold 10px "PingFang SC","Microsoft YaHei",sans-serif';
      ctx.textAlign = 'center';
      ctx.fillStyle = '#261e15';
      ctx.fillText(h.text, Math.round(h.x) + 1, Math.round(yy) + 1);
      ctx.fillStyle = h.color;
      ctx.fillText(h.text, Math.round(h.x), Math.round(yy));
      ctx.restore();
    }
  }

  function hitTest(wx, wy) {
    if (!lastView) return null;
    const profile = lastView.profile;
    const isOcean = !!(profile && profile.isAquatic);

    if (activeZone === 'overview') {
      // 先测袭扰目标
      const raid = lastView.raid;
      if (raid && raid.phase === 'active') {
        const rz = DATA.ZONE_BY_ID[raid.zone] || DATA.ZONES[0];
        const rx = rz.overviewPos[0];
        const ry = rz.overviewPos[1] - 18;
        if (Math.hypot(wx - rx, wy - ry) <= 26) {
          return {
            kind: 'raid',
            id: 'repel_raid',
            label: `击退 ${raid.name}`,
            desc: '点击直接协助守卫驱赶袭扰野兽！',
            x: rx,
            y: ry
          };
        }
      }
      for (const z of DATA.ZONES) {
        const [zx, zy] = z.overviewPos;
        if (Math.hypot(wx - zx, wy - zy) <= z.hotspotR) {
          const name = (profile && profile.zoneNames && profile.zoneNames[z.id]) || z.defaultName;
          return {
            kind: 'zone',
            id: z.id,
            label: name,
            desc: z.hint + '（点击进入子场景）',
            x: zx,
            y: zy
          };
        }
      }
      return null;
    }

    const spots = SUBSCENE_HOTSPOTS[activeZone] || [];
    for (const s of spots) {
      if (Math.hypot(wx - s.x, wy - s.y) <= s.r) {
        return {
          kind: 'action',
          id: s.id,
          label: isOcean ? (s.oceanLabel || s.label) : s.label,
          desc: s.desc,
          x: s.x,
          y: s.y
        };
      }
    }
    return null;
  }

  function clientToWorld(evt) {
    if (!displayCanvas) return { x: -999, y: -999 };
    const rect = displayCanvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return { x: -999, y: -999 };
    return {
      x: ((evt.clientX - rect.left) / rect.width) * WORLD_W,
      y: ((evt.clientY - rect.top) / rect.height) * WORLD_H
    };
  }

  function emitHover(hit) {
    const key = hit ? `${hit.kind}:${hit.id}` : '';
    if (key === lastHoverKey) return;
    lastHoverKey = key;
    if (displayCanvas) {
      displayCanvas.style.cursor = hit ? 'pointer' : 'default';
    }
    if (callbacks.onHoverChange) {
      if (hit) {
        callbacks.onHoverChange({
          title: hit.label,
          tag: hit.kind === 'zone' ? '区域入口' : (hit.kind === 'raid' ? '紧急防卫' : '场景交互'),
          desc: hit.desc,
          meta: hit.kind === 'zone' ? '左键切入该区精细视图' : '点击立即执行互动收获'
        });
      } else {
        callbacks.onHoverChange(null);
      }
    }
  }

  function resize() {
    if (!displayCanvas) return;
    const stageEl = displayCanvas.parentElement;
    if (!stageEl) return;
    const dpr = Math.min(3, Math.max(1, window.devicePixelRatio || 1));
    const w = Math.max(200, stageEl.clientWidth || 416);
    const h = Math.max(112, stageEl.clientHeight || 234);
    displayCanvas.width = Math.round(w * dpr);
    displayCanvas.height = Math.round(h * dpr);
    if (displayCtx) displayCtx.imageSmoothingEnabled = false;
  }

  function init(canvas, cbs) {
    displayCanvas = canvas;
    callbacks = cbs || {};
    displayCtx = displayCanvas.getContext('2d');
    displayCtx.imageSmoothingEnabled = false;

    worldCanvas = document.createElement('canvas');
    worldCanvas.width = WORLD_W;
    worldCanvas.height = WORLD_H;
    worldCtx = worldCanvas.getContext('2d');
    worldCtx.imageSmoothingEnabled = false;

    prevSnapCanvas = document.createElement('canvas');
    prevSnapCanvas.width = WORLD_W;
    prevSnapCanvas.height = WORLD_H;
    prevSnapCtx = prevSnapCanvas.getContext('2d');
    prevSnapCtx.imageSmoothingEnabled = false;

    displayCanvas.addEventListener('pointermove', (evt) => {
      const p = clientToWorld(evt);
      pointerWorld.x = p.x;
      pointerWorld.y = p.y;
      pointerWorld.inside = true;
      hoveredTarget = hitTest(p.x, p.y);
      emitHover(hoveredTarget);
    });

    displayCanvas.addEventListener('pointerleave', () => {
      pointerWorld.inside = false;
      hoveredTarget = null;
      emitHover(null);
    });

    displayCanvas.addEventListener('click', (evt) => {
      const p = clientToWorld(evt);
      pointerWorld.x = p.x;
      pointerWorld.y = p.y;
      pointerWorld.inside = true;
      const hit = hitTest(p.x, p.y);
      if (!hit) return;
      if (hit.kind === 'zone') {
        enterZone(hit.id);
      } else if (hit.kind === 'raid') {
        if (callbacks.onZoneAction) callbacks.onZoneAction(activeZone, 'repel_raid', { x: p.x, y: p.y });
      } else if (hit.kind === 'action') {
        if (callbacks.onZoneAction) callbacks.onZoneAction(activeZone, hit.id, { x: p.x, y: p.y });
      }
    });

    resize();
  }

  function render(nowMs, dt, state, viewData) {
    if (!worldCtx || !displayCtx) return;
    lastState = state;
    lastView = viewData;
    const t = nowMs * 0.001;
    const safeDt = Math.min(0.1, Math.max(0.001, dt || 0.016));
    const profile = viewData && viewData.profile;

    if (transition.active) {
      transition.t += safeDt;
    }

    // 1. 底图
    const bgImg = pickMapImage(activeZone, profile);
    if (bgImg) {
      worldCtx.drawImage(bgImg, 0, 0, WORLD_W, WORLD_H);
    } else {
      worldCtx.fillStyle = profile && profile.isAquatic ? '#134e4a' : '#5f6f52';
      worldCtx.fillRect(0, 0, WORLD_W, WORLD_H);
    }

    // 2. 总览或子场景内容
    if (activeZone === 'overview') {
      renderOverview(worldCtx, t, state, viewData);
    } else {
      renderSubScene(worldCtx, t, state, viewData);
    }

    // 3. 大气/昼夜/天气粒子
    renderAtmosphere(worldCtx, safeDt, t, viewData);

    // 4. Bayer 溶解转场
    drawTransitionOverlay(worldCtx);

    // 5. 飘字提示
    renderFloatingHints(worldCtx, safeDt);

    // 6. 最近邻无模糊输出到显示画布
    displayCtx.imageSmoothingEnabled = false;
    displayCtx.clearRect(0, 0, displayCanvas.width, displayCanvas.height);
    displayCtx.drawImage(worldCanvas, 0, 0, displayCanvas.width, displayCanvas.height);
  }

  window.STARFIRE_STONE_SCENE = {
    init,
    render,
    resize,
    enterZone,
    exitToOverview,
    getActiveZone,
    getZoneList,
    spawnInteractiveHint
  };
})();
