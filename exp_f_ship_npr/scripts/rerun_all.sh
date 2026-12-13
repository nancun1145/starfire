#!/usr/bin/env bash
# End-to-end reproducibility pipeline for Experiment F (exp_f_ship_npr).
# Runs input verification, landmark verification/generation, QA + capture + MP4 videos,
# 720p & 1080p 3-round benchmarks, package rebuild, and pass/fail checklist summary.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXP_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${EXP_DIR}"

REF_REPO="${EXP_F_REF_REPO:-/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/57a24932-f907-4ee0-8d68-d771be78e053/scratch/starfire_ref}"
PACKAGE_ZIP="exp_f_ship_npr_package.zip"

SKIP_CAPTURE=0
SKIP_BENCHMARKS=0
SKIP_ZIP=0
BENCH_EXTRA_ARGS=()
CAPTURE_EXTRA_ARGS=()

usage() {
  cat <<'EOF'
Usage: scripts/rerun_all.sh [options]

Reproduces the complete Experiment F (exp_f_ship_npr) pipeline end-to-end:
  1. Verify pinned inputs & SHA-256 hashes (via prepare_inputs.py or inputs_manifest.json)
  2. Verify/regenerate logs/landmarks.json (via select_landmarks.py)
  3. Run QA, mask audit, F3 surface tracking, keyframes & 30fps MP4 videos
  4. Run 720p & 1080p 3-round WebGL2 benchmarks
  5. Rebuild exp_f_ship_npr_package.zip (excluding *.zip and __pycache__)
  6. Print concise PASS/FAIL checklist summary

Options:
  --skip-capture       Skip step 3 (run_capture_and_qa.py)
  --skip-benchmarks    Skip step 4 (run_benchmarks.py)
  --skip-zip           Skip step 5 (package zip rebuild)
  -h, --help           Show this help message

Environment variables:
  EXP_F_REF_REPO       Optional path to pinned starfire reference git clone
  EXP_F_BENCH_ARGS     Optional extra whitespace-separated flags for run_benchmarks.py
  EXP_F_CAPTURE_ARGS   Optional extra whitespace-separated flags for run_capture_and_qa.py
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --skip-capture)
      SKIP_CAPTURE=1
      shift
      ;;
    --skip-benchmarks)
      SKIP_BENCHMARKS=1
      shift
      ;;
    --skip-zip)
      SKIP_ZIP=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "[ERROR] Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ -n "${EXP_F_BENCH_ARGS:-}" ]]; then
  # shellcheck disable=SC2206
  BENCH_EXTRA_ARGS=(${EXP_F_BENCH_ARGS})
fi
if [[ -n "${EXP_F_CAPTURE_ARGS:-}" ]]; then
  # shellcheck disable=SC2206
  CAPTURE_EXTRA_ARGS=(${EXP_F_CAPTURE_ARGS})
fi

mkdir -p logs

STEP1_STATUS="PENDING"
STEP2_STATUS="PENDING"
STEP3_STATUS="PENDING"
STEP4_STATUS="PENDING"
STEP5_STATUS="PENDING"
OVERALL_FAIL=0

START_EPOCH="$(date +%s)"

echo "========================================================================"
echo " Experiment F (exp_f_ship_npr) — Full End-to-End Reproduction Pipeline"
echo " Workspace : ${EXP_DIR}"
echo " Timestamp : $(date -u '+%Y-%m-%dT%H:%M:%SZ')"
echo " Python    : $(python3 --version 2>&1)"
echo "========================================================================"
echo

# ------------------------------------------------------------------------------
# Step 1: Verify pinned inputs & SHA-256 hashes
# ------------------------------------------------------------------------------
echo "[Step 1/5] Verifying pinned inputs and SHA-256 hashes..."
if [[ -d "${REF_REPO}/.git" && -f "scripts/prepare_inputs.py" ]]; then
  echo "  -> Pinned reference repo found at ${REF_REPO}; running scripts/prepare_inputs.py"
  if python3 scripts/prepare_inputs.py; then
    STEP1_PREP_OK=1
  else
    STEP1_PREP_OK=0
  fi
else
  echo "  -> Reference repo not mounted; validating existing inputs_manifest.json against assets/*"
  STEP1_PREP_OK=1
fi

if [[ "${STEP1_PREP_OK}" -eq 1 ]] && python3 - <<'PY'
import hashlib
import json
import os
import sys

manifest_path = "inputs_manifest.json"
if not os.path.isfile(manifest_path):
    print(f"  [FAIL] Missing {manifest_path}", file=sys.stderr)
    sys.exit(1)

with open(manifest_path, "r", encoding="utf-8") as f:
    manifest = json.load(f)

expected_commit = "0061284fb0228e5b521bb60feac5420ca502f799"
pinned = manifest.get("pinned_commit")
if pinned != expected_commit:
    print(f"  [FAIL] pinned_commit mismatch: {pinned} != {expected_commit}", file=sys.stderr)
    sys.exit(1)

copied = manifest.get("copied_inputs", [])
if not copied:
    print("  [FAIL] inputs_manifest.json has empty copied_inputs", file=sys.stderr)
    sys.exit(1)

for item in copied:
    rel = item["local_path"]
    if not os.path.isfile(rel):
        print(f"  [FAIL] Missing asset file: {rel}", file=sys.stderr)
        sys.exit(1)
    actual_size = os.path.getsize(rel)
    if actual_size != item["bytes"]:
        print(f"  [FAIL] Size mismatch for {rel}: {actual_size} != {item['bytes']}", file=sys.stderr)
        sys.exit(1)
    h = hashlib.sha256()
    with open(rel, "rb") as af:
        for chunk in iter(lambda: af.read(65536), b""):
            h.update(chunk)
    actual_sha = h.hexdigest()
    if actual_sha != item["sha256"]:
        print(f"  [FAIL] SHA-256 mismatch for {rel}: {actual_sha} != {item['sha256']}", file=sys.stderr)
        sys.exit(1)
    print(f"  [OK]   {rel} ({actual_size:,} B) sha256={actual_sha[:16]}...")

print(f"  [OK]   Pinned commit verified: {pinned}")
PY
then
  STEP1_STATUS="PASS"
else
  STEP1_STATUS="FAIL"
  OVERALL_FAIL=1
  echo "  [ERROR] Step 1 failed; aborting remaining steps." >&2
fi
echo

# ------------------------------------------------------------------------------
# Step 2: Verify/regenerate logs/landmarks.json
# ------------------------------------------------------------------------------
if [[ "${OVERALL_FAIL}" -eq 0 ]]; then
  echo "[Step 2/5] Verifying/regenerating logs/landmarks.json..."
  if [[ -f "${REF_REPO}/exp_concept_proxy/assets/l3/l3_object_id.png" && -f "scripts/select_landmarks.py" ]]; then
    echo "  -> Running scripts/select_landmarks.py (with Harbor 29mm open-water validation)"
    if python3 scripts/select_landmarks.py; then
      STEP2_RUN_OK=1
    else
      STEP2_RUN_OK=0
    fi
  elif [[ -f "logs/landmarks.json" ]]; then
    echo "  -> Reference l3_object_id.png not mounted; validating existing logs/landmarks.json"
    STEP2_RUN_OK=1
  elif [[ -f "scripts/select_landmarks.py" ]]; then
    echo "  -> Regenerating logs/landmarks.json directly from assets/hero_ship_lod.glb"
    if python3 - <<'PY'
import json
import os
import sys

sys.path.insert(0, os.path.abspath("scripts"))
import select_landmarks as sl

pos, nrm, uv, idx = sl.load_glb_mesh(os.path.abspath("assets/hero_ship_lod.glb"))
lm_data = sl.select_landmarks(pos, nrm, uv, idx)
os.makedirs("logs", exist_ok=True)
with open("logs/landmarks.json", "w", encoding="utf-8") as f:
    json.dump(lm_data, f, indent=2, ensure_ascii=False)
print("  [OK]   Regenerated logs/landmarks.json without external object-id map")
PY
    then
      STEP2_RUN_OK=1
    else
      STEP2_RUN_OK=0
    fi
  else
    echo "  [FAIL] Neither logs/landmarks.json nor scripts/select_landmarks.py exists" >&2
    STEP2_RUN_OK=0
  fi

  if [[ "${STEP2_RUN_OK}" -eq 1 ]] && python3 - <<'PY'
import json
import os
import sys

path = "logs/landmarks.json"
if not os.path.isfile(path):
    print(f"  [FAIL] Missing {path}", file=sys.stderr)
    sys.exit(1)
with open(path, "r", encoding="utf-8") as f:
    data = json.load(f)
lms = data.get("landmarks", [])
if not lms:
    print("  [FAIL] logs/landmarks.json has 0 landmarks", file=sys.stderr)
    sys.exit(1)
cats = {}
for lm in lms:
    c = lm.get("category", "unknown")
    cats[c] = cats.get(c, 0) + 1
print(f"  [OK]   logs/landmarks.json: {len(lms)} landmarks ({cats}), tris={data.get('total_triangles')}")
PY
  then
    STEP2_STATUS="PASS"
  else
    STEP2_STATUS="FAIL"
    OVERALL_FAIL=1
  fi
  echo
fi

# ------------------------------------------------------------------------------
# Step 3: Full QA, mask audit, F3 surface tracking, keyframes & 30fps MP4 videos
# ------------------------------------------------------------------------------
if [[ "${OVERALL_FAIL}" -eq 0 ]]; then
  if [[ "${SKIP_CAPTURE}" -eq 1 ]]; then
    echo "[Step 3/5] Skipping capture & QA (--skip-capture)"
    STEP3_STATUS="SKIP"
  else
    echo "[Step 3/5] Running QA, mask audit, F3 surface tracking, keyframes & 30fps MP4 videos..."
    if [[ ! -f "scripts/run_capture_and_qa.py" ]]; then
      echo "  [FAIL] scripts/run_capture_and_qa.py not found!" >&2
      STEP3_STATUS="FAIL"
      OVERALL_FAIL=1
    else
      if python3 scripts/run_capture_and_qa.py ${CAPTURE_EXTRA_ARGS[@]+"${CAPTURE_EXTRA_ARGS[@]}"} 2>&1 | tee logs/capture_run.log; then
        STEP3_STATUS="PASS"
      else
        STEP3_STATUS="FAIL"
        OVERALL_FAIL=1
      fi
    fi
  fi
  echo
fi

# ------------------------------------------------------------------------------
# Step 4: Full 720p & 1080p 3-round benchmarks
# ------------------------------------------------------------------------------
if [[ "${OVERALL_FAIL}" -eq 0 ]]; then
  if [[ "${SKIP_BENCHMARKS}" -eq 1 ]]; then
    echo "[Step 4/5] Skipping 720p & 1080p benchmarks (--skip-benchmarks)"
    STEP4_STATUS="SKIP"
  else
    echo "[Step 4/5] Running 720p & 1080p 3-round WebGL2 benchmarks..."
    if [[ ! -f "scripts/run_benchmarks.py" ]]; then
      echo "  [FAIL] scripts/run_benchmarks.py not found!" >&2
      STEP4_STATUS="FAIL"
      OVERALL_FAIL=1
    else
      if python3 scripts/run_benchmarks.py ${BENCH_EXTRA_ARGS[@]+"${BENCH_EXTRA_ARGS[@]}"} 2>&1 | tee logs/benchmark_run.log; then
        STEP4_STATUS="PASS"
      else
        STEP4_STATUS="FAIL"
        OVERALL_FAIL=1
      fi
    fi
  fi
  echo
fi

# ------------------------------------------------------------------------------
# Step 5: Rebuild exp_f_ship_npr_package.zip (excluding *.zip and __pycache__)
# ------------------------------------------------------------------------------
if [[ "${OVERALL_FAIL}" -eq 0 ]]; then
  if [[ "${SKIP_ZIP}" -eq 1 ]]; then
    echo "[Step 5/5] Skipping package zip rebuild (--skip-zip)"
    STEP5_STATUS="SKIP"
  else
    echo "[Step 5/5] Rebuilding ${PACKAGE_ZIP} (excluding *.zip and __pycache__)..."
    TMP_ZIP="${PACKAGE_ZIP}.tmp"
    rm -f "${TMP_ZIP}" "${PACKAGE_ZIP}"

    if command -v zip >/dev/null 2>&1; then
      if zip -r -q "${TMP_ZIP}" . \
        -x "*.zip" "*.zip.tmp" "*__pycache__*" "*.pyc" "*.pyo" ".DS_Store" "*/.DS_Store" ".git/*"; then
        mv -f "${TMP_ZIP}" "${PACKAGE_ZIP}"
        ZIP_BUILD_OK=1
      else
        rm -f "${TMP_ZIP}"
        ZIP_BUILD_OK=0
      fi
    else
      if python3 - "${TMP_ZIP}" <<'PY'
import os
import sys
import zipfile

out_zip = sys.argv[1]
with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
    for root, dirs, files in os.walk("."):
        dirs[:] = sorted(d for d in dirs if d not in ("__pycache__", ".git"))
        for fn in sorted(files):
            if fn.endswith((".zip", ".zip.tmp", ".pyc", ".pyo")) or fn == ".DS_Store":
                continue
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, ".")
            zf.write(full, arcname=rel)
PY
      then
        mv -f "${TMP_ZIP}" "${PACKAGE_ZIP}"
        ZIP_BUILD_OK=1
      else
        rm -f "${TMP_ZIP}"
        ZIP_BUILD_OK=0
      fi
    fi

    if [[ "${ZIP_BUILD_OK}" -eq 1 ]] && python3 - "${PACKAGE_ZIP}" <<'PY'
import os
import sys
import zipfile

pkg = sys.argv[1]
if not os.path.isfile(pkg):
    print(f"  [FAIL] {pkg} was not created", file=sys.stderr)
    sys.exit(1)
with zipfile.ZipFile(pkg, "r") as zf:
    bad = zf.testzip()
    if bad is not None:
        print(f"  [FAIL] Corrupt zip entry: {bad}", file=sys.stderr)
        sys.exit(1)
    names = zf.namelist()
    nested = [n for n in names if n.endswith(".zip") or "__pycache__" in n or n.endswith(".pyc")]
    if nested:
        print(f"  [FAIL] Forbidden entries found inside zip: {nested[:5]}", file=sys.stderr)
        sys.exit(1)
size_mb = os.path.getsize(pkg) / (1024 * 1024)
print(f"  [OK]   {pkg}: {len(names)} files, {size_mb:.2f} MiB (integrity verified, zero nested zips/__pycache__)")
PY
    then
      STEP5_STATUS="PASS"
    else
      STEP5_STATUS="FAIL"
      OVERALL_FAIL=1
    fi
  fi
  echo
fi

# ------------------------------------------------------------------------------
# Step 6: Concise PASS / FAIL Checklist Summary
# ------------------------------------------------------------------------------
END_EPOCH="$(date +%s)"
ELAPSED_SEC=$((END_EPOCH - START_EPOCH))

echo "========================================================================"
echo " Experiment F — Pipeline & Deliverable Checklist Summary (${ELAPSED_SEC}s)"
echo "========================================================================"
printf "  %-48s [%s]\n" "1. Pinned inputs & SHA-256 verification" "${STEP1_STATUS}"
printf "  %-48s [%s]\n" "2. Surface landmarks (logs/landmarks.json)" "${STEP2_STATUS}"
printf "  %-48s [%s]\n" "3. QA, mask audit, F3 tracking & 30fps MP4s" "${STEP3_STATUS}"
printf "  %-48s [%s]\n" "4. 720p & 1080p 3-round WebGL2 benchmarks" "${STEP4_STATUS}"
printf "  %-48s [%s]\n" "5. Deliverable archive (${PACKAGE_ZIP})" "${STEP5_STATUS}"
echo "------------------------------------------------------------------------"

python3 - "${PACKAGE_ZIP}" <<'PY' || OVERALL_FAIL=1
import glob
import json
import os
import sys

pkg = sys.argv[1]
checks = []

def add_check(name, ok, detail):
    checks.append((name, ok, detail))

# 1. Core viewer + manifest + assets
add_check("Viewer entry (index.html)", os.path.isfile("index.html"), "present" if os.path.isfile("index.html") else "missing")
add_check("Inputs manifest", os.path.isfile("inputs_manifest.json"), "present" if os.path.isfile("inputs_manifest.json") else "missing")
glb_ok = os.path.isfile("assets/hero_ship_lod.glb") and os.path.getsize("assets/hero_ship_lod.glb") == 1862804
add_check("LOD GLB (1,862,804 B)", glb_ok, f"{os.path.getsize('assets/hero_ship_lod.glb'):,} B" if os.path.isfile("assets/hero_ship_lod.glb") else "missing")
bg_ok = os.path.isfile("assets/l3_river_clean_base.webp") and os.path.getsize("assets/l3_river_clean_base.webp") == 353304
add_check("Harbor 29mm base.webp (353,304 B)", bg_ok, f"{os.path.getsize('assets/l3_river_clean_base.webp'):,} B" if os.path.isfile("assets/l3_river_clean_base.webp") else "missing")

# 2. Landmarks
lm_ok = False
lm_detail = "missing"
if os.path.isfile("logs/landmarks.json"):
    with open("logs/landmarks.json", "r", encoding="utf-8") as f:
        lm_d = json.load(f)
    n_lm = len(lm_d.get("landmarks", []))
    lm_ok = n_lm > 0
    lm_detail = f"{n_lm} landmarks"
add_check("Landmarks JSON", lm_ok, lm_detail)

# 3. QA artifacts (keyframes, videos, QA logs)
kf_files = sorted(glob.glob("keyframes/**/*.png", recursive=True))
vid_files = sorted(glob.glob("videos/**/*.mp4", recursive=True))
add_check("Lossless PNG keyframes", len(kf_files) > 0, f"{len(kf_files)} PNGs")
add_check("Reference 30fps MP4 videos", len(vid_files) > 0, f"{len(vid_files)} MP4s")

required_qa = [
    "logs/qa_summary.json",
    "logs/mask_audit.json",
    "logs/tracking_report.json",
]
found_qa = [p for p in required_qa if os.path.isfile(p)]
missing_qa = [p for p in required_qa if not os.path.isfile(p)]
add_check(
    "QA / Mask / Tracking JSON logs",
    len(missing_qa) == 0,
    ", ".join(found_qa) if not missing_qa else f"missing: {', '.join(missing_qa)}",
)

# 4. Benchmark JSON
bench_path = "logs/benchmark_720p_1080p.json"
bench_ok = False
bench_detail = "missing"
if os.path.isfile(bench_path):
    with open(bench_path, "r", encoding="utf-8") as f:
        bd = json.load(f)
    entries = bd.get("results", [])
    res_set = sorted({e.get("resolution_label") for e in entries})
    total_rounds = sum(len(e.get("rounds", [])) for e in entries)
    backend = bd.get("environment", {}).get("webgl2", {}).get("rendering_backend", "unknown")
    bench_ok = ("720p" in res_set and "1080p" in res_set and len(entries) >= 8 and total_rounds >= 24)
    bench_detail = f"{len(entries)} runs / {total_rounds} rounds ({','.join(res_set)}, backend={backend})"
add_check("Benchmark JSON (720p+1080p x 4 x 3)", bench_ok, bench_detail)

# 5. Zip package
zip_ok = os.path.isfile(pkg) and os.path.getsize(pkg) > 0
zip_detail = f"{os.path.getsize(pkg) / (1024 * 1024):.2f} MiB" if zip_ok else "missing"
add_check(f"Package archive ({pkg})", zip_ok, zip_detail)

for label, ok, detail in checks:
    tag = "PASS" if ok else "FAIL"
    print(f"  [{tag}] {label:<38s} : {detail}")

failed = [c for c in checks if not c[1]]
if failed:
    sys.exit(1)
PY

echo "========================================================================"
if [[ "${OVERALL_FAIL}" -eq 0 ]]; then
  echo " OVERALL STATUS: PASS"
  echo "========================================================================"
  exit 0
else
  echo " OVERALL STATUS: FAIL (inspect logs/capture_run.log & logs/benchmark_run.log)"
  echo "========================================================================"
  exit 1
fi
