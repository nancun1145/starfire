/* exp_harbor_m1b / replay / state_gate_e2.js
 * Read-only upstream build-state gate (strictly aligned with exp_visual_states_d C13 & exp_harbor_e2).
 * NEVER falls back to full-build plate on unbuilt/locked states; NEVER triggers simulation logic (simDispatch=0).
 */
window.M1bStateGate = (() => {
  const ALLOWED_STATES = new Set(["C13_wonder_100pct_complete"]);
  const STATE_META = {
    C13_wonder_100pct_complete: {
      id: "C13_wonder_100pct_complete",
      label: "C13 满建终态（太阳神殿 100% 竣工）",
      allowed: true,
      simDispatch: 0,
      reason: "满建终态已验收：允许修前/修后作业镜头、E6 B 抽帧校验与双镜旧动作往返同步（只读消费，simDispatch=0）",
    },
    C01_river_locked_s0: {
      id: "C01_river_locked_s0",
      label: "C01 河港未建态（S0 锁定态 · 阻断对照）",
      allowed: false,
      simDispatch: 0,
      reason: "未建态严格阻断：清空三拱桥补绘、船/工人/木箱/阴影/倒影层，严禁显示建成内容或退回满建底图（simDispatch=0）",
    },
  };
  return {
    evaluate(stateId) {
      if (STATE_META[stateId]) return { ...STATE_META[stateId] };
      return {
        id: String(stateId || "unknown"),
        label: "未知态（默认阻断）",
        allowed: ALLOWED_STATES.has(stateId),
        simDispatch: 0,
        reason: "未知建造态：保守阻断并清空全部建成画面与动态层",
      };
    },
    listStates() {
      return Object.values(STATE_META);
    },
  };
})();
