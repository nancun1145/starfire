/* exp_harbor_m4b / replay / state_gate_e2.js
 * Read-only upstream build-state gate (C13 full-build allowed vs C01 S0 unbuilt blocked & cleared).
 * simDispatch=0 strictly; NEVER falls back to built harbor/ship/worker frames on unbuilt states!
 */
window.M4bStateGate = (() => {
  const META = {
    C13_wonder_100pct_complete: {
      id: "C13_wonder_100pct_complete",
      label: "C13 满建终态（允许棚下船水与搬运工返程审片）",
      allowed: true,
      simDispatch: 0,
      reason: "满建终态已验收：允许按层合成审阅 Cam_M4_Shelter 净底、船水（B档）与人物返程（C档）（只读，simDispatch=0）",
    },
    C01_river_locked_s0: {
      id: "C01_river_locked_s0",
      label: "C01 河港未建态（S0 锁定态 · 阻断清画）",
      allowed: false,
      simDispatch: 0,
      reason: "未建态严格阻断：清空净底、船体、水线倒影、人物与短片输出，严禁回退满建画面（simDispatch=0）",
    },
  };
  return {
    evaluate(stateId) {
      if (META[stateId]) return { ...META[stateId] };
      return {
        id: String(stateId || "unknown"),
        label: "未知态（保守阻断）",
        allowed: false,
        simDispatch: 0,
        reason: "未知建造态：阻断并清空全部建成画面",
      };
    },
  };
})();
