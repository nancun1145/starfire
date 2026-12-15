/* exp_harbor_m4 / replay / state_gate_e2.js
 * Read-only upstream build-state gate (aligned with C13 full-build vs C01 locked unbuilt state).
 * NEVER falls back to built harbor/bridge/shelter plate on unbuilt states; simDispatch=0 strictly!
 */
window.M4StateGate = (() => {
  const ALLOWED = new Set(["C13_wonder_100pct_complete"]);
  const META = {
    C13_wonder_100pct_complete: {
      id: "C13_wonder_100pct_complete",
      label: "C13 满建终态（允许展示棚内净底与 3D 占位校验）",
      allowed: true,
      simDispatch: 0,
      reason: "满建终态已验收：允许审阅 Cam_M4_Shelter Style E 净底、对齐通道、f111/f136 3D 占位与三镜对应（只读，simDispatch=0）",
    },
    C01_river_locked_s0: {
      id: "C01_river_locked_s0",
      label: "C01 河港未建态（S0 锁定态 · 阻断清画）",
      allowed: false,
      simDispatch: 0,
      reason: "未建态严格阻断：清空木棚净底、栈桥、三拱桥与 3D 占位层，严禁回退满建画面（simDispatch=0）",
    },
  };
  return {
    evaluate(stateId) {
      if (META[stateId]) return { ...META[stateId] };
      return {
        id: String(stateId || "unknown"),
        label: "未知态（保守阻断）",
        allowed: ALLOWED.has(stateId),
        simDispatch: 0,
        reason: "未知建造态：阻断并清空全部建成画面",
      };
    },
  };
})();
