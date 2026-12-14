/* exp_harbor_m1 / replay / state_gate_e2.js
 * Read-only upstream build-state gate (strictly aligned with exp_visual_states_d C13 & exp_harbor_e2).
 * NEVER falls back to full-build plate on unbuilt/locked states; NEVER triggers simulation logic (simDispatch=0).
 */
window.M1StateGate = (() => {
  const ALLOWED_STATES = new Set(["C13_wonder_100pct_complete"]);
  const STATE_META = {
    C13_wonder_100pct_complete: {
      id: "C13_wonder_100pct_complete",
      label: "C13 满建终态（太阳神殿 100% 竣工）",
      allowed: true,
      simDispatch: 0,
      reason: "满建终态已验收：允许双机位同步演示与单次装卸事件计数（只读消费，不回写逻辑）",
    },
    C01_river_locked_s0: {
      id: "C01_river_locked_s0",
      label: "C01 河港未建态（S0 锁定态 · 阻断对照）",
      allowed: false,
      simDispatch: 0,
      reason: "未建态严格阻断：清空船/工人/木箱/阴影/倒影层，严禁退回满建底图（simDispatch=0）",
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
        reason: "未知建造态：保守阻断并清空全部动态层",
      };
    },
    listStates() {
      return Object.values(STATE_META);
    },
  };
})();
