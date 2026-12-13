#!/usr/bin/env python3
"""
Starfire-I Orbital Ring Logistics Station (Experiment H1)
Style E Classical Impasto Oil-Painted Plates Generator & Alignment QA Pipeline

Generates under exp_orbit_station_h1/assets/plates/:
  1. plate_camA_fixed_aft.png          (1920x1080 straight-alpha RGBA PNG, v < 0.25, Cam A, Default Sun)
  2. plate_camA_fixed_fore.png         (1920x1080 straight-alpha RGBA PNG, v >= 0.25, Cam A, Default Sun)
  3. plate_camB_fixed_aft.png          (1920x1080 straight-alpha RGBA PNG, v < 0.25, Cam B -20deg, Default Sun)
  4. plate_camB_fixed_fore.png         (1920x1080 straight-alpha RGBA PNG, v >= 0.25, Cam B -20deg, Default Sun)
  5. plate_camA_relight_fixed_aft.png  (1920x1080 straight-alpha RGBA PNG, v < 0.25, Cam A, Sun Relight)
  6. plate_camA_relight_fixed_fore.png (1920x1080 straight-alpha RGBA PNG, v >= 0.25, Cam A, Sun Relight)
  7. plate_camA_cargo_pod_unfixed.png  (1920x1080 straight-alpha RGBA PNG, Stress 1 naive flat 2D sticker +4px,-3px)
  8. plate_camA_cargo_pod_fixed.png    (1920x1080 straight-alpha RGBA PNG, Stress 1 depth-seated Style E oil pod)
  9. plate_camA_cargo_shadow.png       (1920x1080 straight-alpha RGBA PNG, Stress 1 3D contact AO & planet-bounce shadow)
  10. repaint_mask_stress1.png         (1920x1080 RGBA visual diff mask — Stress 1 localized port+pod+shadow)
  11. repaint_mask_stress2.png         (1920x1080 RGBA visual diff mask — Stress 2 Camera B -20deg near-total repaint)
  12. repaint_mask_stress3.png         (1920x1080 RGBA visual diff mask — Stress 3 Sun Relight widespread repaint)
  13. plates_metrics.json              (Exact silhouette IoU alignment & repaint coverage telemetry)

Pipeline Architecture:
  - Uses headless Playwright Chromium WebGL2 with the EXACT project js/station_math.js,
    js/glb_loader.js, station_spec.json, fixed_occluder_proxy.glb, and cargo_pod_01.glb
    for 0.00px hardware-exact projection alignment (IoU >= 0.99).
  - Multi-pass GPU Style E Classical Impasto Oil-Painting Synthesis Engine:
      Pass 1: 2048x2048 Hardware PCF Directional Sun Shadow Map (+ Planet-Bounce Shadow Map for Cargo Pod)
      Pass 2: 4x MSAA Architectural Style-E Base Shading (ceramic tiles, panel seams, radiator louvers,
              deep hollow docking bay / port cavities, brushed graphite, ochre clasps, ACES tonemap)
      Pass 3: 1x Full-Precision MRT G-Buffer (worldPos + linearDepth, worldNorm + partId, matMeta)
      Pass 4: Dual-Radius 24-Sample 3D Hemispherical SSAO + Geometric Convex/Concave Bevel Detection
      Pass 5: Composite Base + SSAO + Crevice Oil Wash + Straight-Alpha Unpremultiply
      Pass 6: 4-Stage Outward RGB + Aux Edge Bleed (15px dilation -> ZERO black halo / alpha bleed)
      Pass 7: Distance-Adaptive Hybrid Architectural Structure Tensor
      Pass 8: Depth-Adaptive 8-Sector Anisotropic Kuwahara Oil Coalescence (thin-strut & beacon guarded)
      Pass 9: Flow-Aligned Oil Brush Dabs (LIC), Dry-Brush Bristle, Chiaroscuro Warm/Cool Glaze,
              Impasto Paint-Ridge Relief, Sunlit Bevel Catchlights, Classical Linen Canvas Weave,
              and Exact 4x MSAA Straight-Alpha Restoration.
"""

from __future__ import annotations

import base64
import functools
import http.server
import json
import os
import socketserver
import threading
import time
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

WIDTH = 1920
HEIGHT = 1080

# ---------------------------------------------------------------------------
# Embedded WebGL2 Multi-Pass Style E Oil-Painting Baker Page
# ---------------------------------------------------------------------------
BAKER_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Starfire H1 Style E Oil Plate Baker</title>
<script src="/js/station_math.js"></script>
<script src="/js/glb_loader.js"></script>
</head>
<body style="margin:0;background:#000;">
<canvas id="glc" width="1920" height="1080"></canvas>
<script>
(function() {
  'use strict';

  const W = 1920;
  const H = 1080;
  const SHADOW_SIZE = 2048;

  // =========================================================================
  // GLSL ES 3.00 SHADERS — STYLE E CLASSICAL IMPASTO OIL-PAINTING ENGINE
  // =========================================================================

  const QUAD_VERT = `#version 300 es
precision highp float;
out vec2 vUv;
void main() {
  const vec2 p[4] = vec2[4](vec2(-1.0,-1.0), vec2(1.0,-1.0), vec2(-1.0,1.0), vec2(1.0,1.0));
  vec2 pos = p[gl_VertexID];
  vUv = pos * 0.5 + 0.5;
  gl_Position = vec4(pos, 0.0, 1.0);
}
`;

  // Pass 0: Depth-only prepass (used to seat cargo_pod_01 cleanly inside fixed_occluder_proxy collar)
  const DEPTH_ONLY_VERT = `#version 300 es
precision highp float;
layout(location = 0) in vec3 aPos;
uniform mat4 uViewProj;
void main() {
  gl_Position = uViewProj * vec4(aPos, 1.0);
}
`;
  const DEPTH_ONLY_FRAG = `#version 300 es
precision highp float;
out vec4 fragColor;
void main() { fragColor = vec4(0.0); }
`;

  // Pass 1: 2048x2048 Linear-Depth Orthographic Shadow Map
  const SHADOW_VERT = `#version 300 es
precision highp float;
layout(location = 0) in vec3 aPos;
uniform mat4 uLightVP;
out float vLightZ;
void main() {
  vec4 lp = uLightVP * vec4(aPos, 1.0);
  vLightZ = lp.z * 0.5 + 0.5;
  gl_Position = lp;
}
`;
  const SHADOW_FRAG = `#version 300 es
precision highp float;
in float vLightZ;
out vec4 fragColor;
void main() {
  fragColor = vec4(vLightZ, vLightZ * vLightZ, 0.0, 1.0);
}
`;

  // Pass 2 & 3 Shared Vertex Shader (supports optional pixel offset for unfixed sticker)
  const MESH_VERT = `#version 300 es
precision highp float;
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNorm;
layout(location = 2) in vec4 aColor;
layout(location = 3) in vec2 aUv;

uniform mat4 uViewProj;
uniform mat4 uView;
uniform vec2 uNdcOffset;

out vec3 vWorldPos;
out vec3 vWorldNorm;
out vec4 vColor;
out vec2 vUv;
out float vLinearDepth;

void main() {
  vWorldPos = aPos;
  vWorldNorm = normalize(aNorm);
  vColor = aColor;
  vUv = aUv;
  vec4 vp = uView * vec4(aPos, 1.0);
  vLinearDepth = -vp.z;
  vec4 clip = uViewProj * vec4(aPos, 1.0);
  clip.xy += uNdcOffset * clip.w;
  gl_Position = clip;
}
`;

  // Pass 2: 4x MSAA Architectural Style-E Base Shading
  const BASE_SHADE_FRAG = `#version 300 es
precision highp float;

in vec3 vWorldPos;
in vec3 vWorldNorm;
in vec4 vColor;
in vec2 vUv;
in float vLinearDepth;

out vec4 fragColor;

uniform sampler2D uShadowMap;
uniform mat4 uLightVP;
uniform vec3 uCamPos;
uniform vec3 uSunDirWorld;
uniform vec3 uSunColor;
uniform float uSunIntensity;
uniform vec3 uPlanetShineDirWorld;
uniform vec3 uPlanetShineColor;
uniform float uPlanetShineIntensity;
uniform vec3 uAmbientSpaceRgb;
uniform int uMode; // 0 = full Style E fixed/pod, 1 = unfixed flat 2D sticker, 2 = pure mask

float hash31(vec3 p) {
  p = fract(p * vec3(443.897, 441.423, 437.195));
  p += dot(p, p.yzx + 19.19);
  return fract((p.x + p.y) * p.z);
}

float vnoise3(vec3 p) {
  vec3 i = floor(p);
  vec3 f = fract(p);
  vec3 u = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(mix(hash31(i + vec3(0,0,0)), hash31(i + vec3(1,0,0)), u.x),
        mix(hash31(i + vec3(0,1,0)), hash31(i + vec3(1,1,0)), u.x), u.y),
    mix(mix(hash31(i + vec3(0,0,1)), hash31(i + vec3(1,0,1)), u.x),
        mix(hash31(i + vec3(0,1,1)), hash31(i + vec3(1,1,1)), u.x), u.y),
    u.z
  );
}

float fbm3(vec3 p) {
  float v = 0.0;
  v += 0.52 * vnoise3(p);
  v += 0.27 * vnoise3(p * 2.07 + vec3(3.1, 7.4, 2.7));
  v += 0.14 * vnoise3(p * 4.21 + vec3(11.3, 1.9, 6.2));
  v += 0.07 * vnoise3(p * 8.37 + vec3(5.7, 13.1, 9.4));
  return v;
}

vec3 acesToneMap(vec3 x) {
  const float a = 2.51;
  const float b = 0.03;
  const float c = 2.43;
  const float d = 0.59;
  const float e = 0.14;
  return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// 9-tap Poisson PCF hardware shadow map sampler
float evalSunShadow(vec3 worldPos, vec3 N, vec3 L) {
  float ndl = dot(N, L);
  if (ndl <= -0.02) return 0.0;
  // Normal + light offset to avoid self-shadow acne on beveled facets
  vec3 pBias = worldPos + N * (0.42 + 0.35 * (1.0 - max(ndl, 0.0))) + L * 0.28;
  vec4 lp = uLightVP * vec4(pBias, 1.0);
  vec3 proj = lp.xyz / max(lp.w, 1e-5) * 0.5 + 0.5;
  if (proj.x < 0.002 || proj.x > 0.998 || proj.y < 0.002 || proj.y > 0.998 || proj.z > 0.999) {
    return 1.0;
  }
  const vec2 POISSON[9] = vec2[9](
    vec2( 0.000,  0.000),
    vec2(-0.707, -0.707),
    vec2( 0.707, -0.707),
    vec2(-0.707,  0.707),
    vec2( 0.707,  0.707),
    vec2( 0.000, -1.000),
    vec2( 0.000,  1.000),
    vec2(-1.000,  0.000),
    vec2( 1.000,  0.000)
  );
  float texel = 1.65 / 2048.0;
  float lit = 0.0;
  float bias = 0.0014;
  for (int i = 0; i < 9; i++) {
    float sz = texture(uShadowMap, proj.xy + POISSON[i] * texel).r;
    lit += smoothstep(proj.z - bias - 0.0012, proj.z - bias + 0.0005, sz);
  }
  return lit / 9.0;
}

void main() {
  if (uMode == 2) {
    fragColor = vec4(1.0, 1.0, 1.0, 1.0);
    return;
  }

  vec3 N = normalize(vWorldNorm);
  vec3 V = normalize(uCamPos - vWorldPos);
  vec3 L = normalize(uSunDirWorld);

  float matCode = vColor.a;
  bool isPorthole = (matCode >= 0.78);
  bool isOchre    = (!isPorthole && matCode >= 0.48);
  bool isGraphite = (!isPorthole && !isOchre && matCode >= 0.22);
  bool isCeramic  = (!isPorthole && !isOchre && !isGraphite);

  vec3 baseRgb = vColor.rgb;
  if (dot(baseRgb, baseRgb) < 0.002) {
    baseRgb = isPorthole ? vec3(0.965, 0.835, 0.580)
            : (isOchre   ? vec3(0.788, 0.573, 0.208)
            : (isGraphite ? vec3(0.239, 0.259, 0.286) : vec3(0.867, 0.843, 0.784)));
  }

  // -------------------------------------------------------------------------
  // MODE 1: Stress Test 1 Unfixed — Intentionally flat, bright, unintegrated 2D sticker!
  // -------------------------------------------------------------------------
  if (uMode == 1) {
    // Generic front-left flat studio fill (ignores real 3D sun direction, shadow map & planet bounce!)
    vec3 flatL = normalize(vec3(-0.35, 0.42, 0.84));
    float ndlFlat = max(dot(N, flatL), 0.0);
    vec3 col = baseRgb * (0.58 + 0.48 * ndlFlat);
    // Slightly bright washed-out collar edge & flattened contrast so it clearly reads as "pasted on"
    float collarProx = smoothstep(-28.0, -21.0, dot(vWorldPos - vec3(-49.0, -28.6, 88.0), normalize(vec3(-0.8638, -0.5039, 0.0))));
    col = mix(col + vec3(0.11, 0.11, 0.10), col, collarProx);
    float edgeHighlight = pow(1.0 - max(dot(N, V), 0.0), 2.8) * 0.20;
    col += vec3(0.16, 0.16, 0.17) * edgeHighlight;
    if (isPorthole) col = vec3(0.98, 0.88, 0.65);
    col = clamp((col - 0.5) * 0.88 + 0.54, 0.0, 1.0);
    fragColor = vec4(col, 1.0);
    return;
  }

  // -------------------------------------------------------------------------
  // MODE 0: Full Museum-Grade Style E Architectural Shading (calibrated to concept_art_hero.png)
  // -------------------------------------------------------------------------
  float roughness = isGraphite ? 0.40 : (isOchre ? 0.34 : 0.58);
  float metallic  = isGraphite ? 0.76 : (isOchre ? 0.52 : 0.06);

  // Calibrate ceramic, ochre & graphite directly to concept_art_hero.png oil palette
  if (isCeramic) {
    baseRgb = mix(baseRgb, vec3(0.895, 0.866, 0.802), 0.32);
  } else if (isOchre) {
    baseRgb = mix(baseRgb, vec3(0.865, 0.625, 0.225), 0.42);
  } else if (isGraphite) {
    baseRgb = mix(baseRgb, vec3(0.275, 0.296, 0.328), 0.28);
  }

  vec3 albedoLin = pow(clamp(baseRgb, 0.0, 1.0), vec3(2.2));

  // Architectural world-space paneling, inset armor frames, radiator louvers & oil-wash patina
  float rxy = length(vWorldPos.xy);
  float azim = atan(vWorldPos.y, vWorldPos.x); // [-pi, pi]
  float weathering = fbm3(vWorldPos * 0.072);
  float microGrain = fbm3(vWorldPos * 0.30);
  float seamWash = 1.0;

  // Detect major structural zones cleanly
  bool isRadiatorWing = (vUv.y < 0.25 && rxy > 17.5 && vWorldPos.z < -115.0 && vWorldPos.z > -168.0);
  bool isBearingYoke  = (vUv.y > 0.35 && vUv.y < 0.62);
  bool isCargoPod     = (vWorldPos.x < -33.5 && vWorldPos.z > 70.0 && vWorldPos.z < 106.0);

  if (isRadiatorWing) {
    float spanCoord = rxy * 0.85;
    if (isGraphite) {
      // Crisp dark-graphite thermal radiator louver flutes running finely across the wing span
      float flute = abs(fract(spanCoord * 0.64) - 0.5);
      float louverGroove = smoothstep(0.05, 0.20, flute);
      float chordRib = smoothstep(0.03, 0.11, abs(fract((vWorldPos.z + 142.0) * 0.14) - 0.5));
      albedoLin *= mix(0.44, 1.15, louverGroove) * mix(0.62, 1.0, chordRib);
      float bayId = floor(spanCoord * 0.09);
      float bayVar = hash31(vec3(bayId, floor(vWorldPos.z * 0.08), 3.7)) - 0.5;
      albedoLin *= (1.0 + bayVar * 0.20);
      roughness = mix(0.54, 0.30, louverGroove);
    } else if (isCeramic) {
      // Restrained weathered bone-silver ceramic outer radiator edge spars (atmospheric behind ring)
      albedoLin *= mix(vec3(0.72, 0.71, 0.68), vec3(0.86, 0.84, 0.79), weathering);
      float sparJoint = smoothstep(0.02, 0.07, abs(fract(spanCoord * 0.12) - 0.5));
      albedoLin *= mix(0.55, 1.0, sparJoint);
    }
  } else if (isBearingYoke && !isPorthole) {
    // Machined rotary stator bearing drum with concentric raceway rings & brushed steel banding
    float zRing = abs(fract(vWorldPos.z * 0.24) - 0.5);
    float raceGroove = smoothstep(0.03, 0.11, zRing);
    float radialBolt = smoothstep(0.04, 0.12, abs(fract(azim * 5.093) - 0.5));
    albedoLin *= mix(0.58, 1.14, raceGroove) * mix(0.82, 1.0, radialBolt);
    if (isGraphite) {
      // Slightly brighter brushed titanium-graphite stator barrel so bearing assembly reads crisply
      albedoLin *= 1.32;
      roughness = mix(0.46, 0.28, raceGroove);
    }
  } else if (!isPorthole) {
    // Octagonal armored architectural hull plates (forward hub, aft drums, cargo pod)
    float sAxial, sCirc;
    if (isCargoPod) {
      vec3 eAxis = normalize(vec3(-0.8638, -0.5039, 0.0));
      vec3 ePerp = normalize(cross(vec3(0.0, 0.0, 1.0), eAxis));
      vec3 relPod = vWorldPos - vec3(-49.0, -28.6, 88.0);
      sAxial = dot(relPod, eAxis) * 0.10; // matches 10m modular bays cleanly!
      sCirc  = atan(relPod.z, dot(relPod, ePerp)) * 1.27324; // 8 octagonal facets
    } else {
      sAxial = (vWorldPos.z - 62.0) * 0.072; // aligns naturally with ~14m hub bays
      sCirc  = azim * 1.27324;               // 8 octagonal facets
    }

    vec2 uvCell = fract(vec2(sAxial, sCirc));
    vec3 tileCell = vec3(floor(sAxial), floor(sCirc), floor(rxy * 0.16));
    float tVal  = hash31(tileCell + vec3(1.7, 4.3, 9.1)) - 0.5;
    float tWarm = hash31(tileCell + vec3(13.1, 2.9, 5.3)) - 0.5;

    // Primary bay joint seam + inset armored service plate border (exact concept_art_hero.png idiom!)
    float dOuter = min(min(uvCell.x, 1.0 - uvCell.x), min(uvCell.y, 1.0 - uvCell.y));
    float mainSeam = smoothstep(0.012, 0.036, dOuter);

    // Inset rectangular service plate inside each octagonal facet (margin ~0.14..0.86)
    float insetDist = abs(min(min(uvCell.x - 0.13, 0.87 - uvCell.x), min(uvCell.y - 0.14, 0.86 - uvCell.y)));
    float insideInset = step(0.13, uvCell.x) * step(uvCell.x, 0.87) * step(0.14, uvCell.y) * step(uvCell.y, 0.86);
    float insetGroove = smoothstep(0.008, 0.028, insetDist);
    // Subtle corner fastener/latch tick marks near inset panel corners
    float subCross = smoothstep(0.006, 0.020, abs(uvCell.x - 0.5)) * (1.0 - insideInset * 0.35);

    if (isCeramic) {
      vec3 tileTint = vec3(1.0 + tWarm * 0.070, 1.0 + tWarm * 0.024, 1.0 - tWarm * 0.078);
      albedoLin *= tileTint * (1.0 + tVal * 0.14);
      // Slight elevation/value lift inside the inset armored hatch plate
      albedoLin *= mix(0.95, 1.035, insideInset);
      // Crisp dark oil-wash recessed borders & warm umber joint grime (concept_art_hero.png!)
      seamWash = min(mainSeam, mix(0.66, 1.0, insetGroove));
      float grimeHalo = smoothstep(0.015, 0.16, dOuter);
      vec3 umberGrime = mix(vec3(0.76, 0.71, 0.63), vec3(1.0), grimeHalo);
      albedoLin *= mix(0.40, 1.0, seamWash) * mix(0.84, 1.0, subCross) * umberGrime;
      // Organic classical oil mottling & subtle thermal dust patina
      albedoLin *= mix(vec3(0.89, 0.86, 0.81), vec3(1.06, 1.04, 1.00), weathering);
    } else if (isOchre) {
      albedoLin *= (1.0 + tVal * 0.12) * mix(0.48, 1.0, mainSeam) * mix(0.76, 1.0, insetGroove);
      albedoLin *= mix(vec3(0.88, 0.78, 0.64), vec3(1.10, 1.06, 0.94), weathering);
    } else {
      // Brushed dark gunmetal / titanium structural ribs, collars & truss struts
      float brushStreak = vnoise3(vec3(sAxial * 6.5, sCirc * 2.2, rxy * 0.6));
      albedoLin *= (0.94 + 0.24 * brushStreak) * mix(0.58, 1.0, mainSeam);
      roughness = clamp(roughness + (brushStreak - 0.5) * 0.14, 0.20, 0.68);
    }
    albedoLin *= (0.94 + 0.12 * microGrain);
  }

  // -------------------------------------------------------------------------
  // Deep Architectural Cavity Occlusion with Legible Interior Framing Ribs
  // -------------------------------------------------------------------------
  float cavityAo = 1.0;
  float interiorBayBoost = 0.0;

  // 1. Hollow Octagonal Docking Bay Interior (z in [115, 158], r < 16.5m)
  if (vUv.y > 0.88 && vWorldPos.z > 113.5 && vWorldPos.z < 158.2 && rxy < 16.6) {
    vec2 radDir = rxy > 0.1 ? normalize(vWorldPos.xy) : vec2(1.0, 0.0);
    float inwardWall = step(0.15, -dot(N.xy, radDir)) + step(0.85, N.z) * step(vWorldPos.z, 120.0);
    if (inwardWall > 0.5 && !isPorthole) {
      float depthIn = clamp((158.0 - vWorldPos.z) / 42.0, 0.0, 1.0);
      cavityAo *= mix(0.76, 0.14, smoothstep(0.0, 0.92, depthIn));
      // Crisp stepped interior octagonal framing ribs so hollow tunnel reads with architectural depth!
      float bayRib = smoothstep(0.08, 0.24, abs(fract(vWorldPos.z * 0.18) - 0.5));
      float ribEdge = 1.0 - bayRib;
      albedoLin *= mix(0.65, 1.25, bayRib);
      interiorBayBoost = ribEdge * (1.0 - depthIn * 0.72) * 0.065;
    }
  }

  // 2. Hollow Empty Cargo Interface Port Interior (v in [0.62, 0.88])
  if (vUv.y > 0.62 && vUv.y < 0.88 && !isPorthole) {
    vec3 pDir = normalize(vec3(-0.8638, -0.5039, 0.0));
    vec3 relP = vWorldPos - vec3(0.0, 0.0, 88.0);
    float alongPort = dot(relP, pDir);
    float perpPort = length(relP - pDir * alongPort);
    if (perpPort < 11.4 && alongPort < 32.8) {
      float depthIn = clamp((33.0 - alongPort) / 9.2, 0.0, 1.0);
      cavityAo *= mix(0.74, 0.13, smoothstep(0.0, 0.95, depthIn));
      float portRib = smoothstep(0.08, 0.22, abs(fract(alongPort * 0.45) - 0.5));
      albedoLin *= mix(0.62, 1.22, portRib);
      interiorBayBoost = (1.0 - portRib) * (1.0 - depthIn * 0.7) * 0.055;
    }
  }

  // 3. Exposed Truss Neck Inner Core Darkening (z in [-68, -24] and [24, 62], r < 10.5)
  if (((vWorldPos.z > 24.5 && vWorldPos.z < 61.5) || (vWorldPos.z < -24.5 && vWorldPos.z > -67.5)) && rxy < 10.2) {
    cavityAo *= 0.48;
  }

  // 4. Cargo Pod Clamping Collar Contact Darkening where pod seats into octagonal port lip (r_port ~ 33m)
  if (isCargoPod && !isPorthole) {
    vec3 pDir = normalize(vec3(-0.8638, -0.5039, 0.0));
    float alongP = dot(vWorldPos - vec3(0.0, 0.0, 88.0), pDir);
    float collarRecess = smoothstep(31.2, 39.5, alongP);
    cavityAo *= mix(0.28, 1.0, collarRecess);
  }

  // -------------------------------------------------------------------------
  // Physical Starlight + Soft PCF Shadow + Noble Orbital Ring/Planet Bounce + Brushed Metal Reflection
  // -------------------------------------------------------------------------
  float sunShadow = evalSunShadow(vWorldPos, N, L);
  // Subtle warm indirect wrap around shadow penumbra on cargo pod from adjacent massive sunlit hub
  if (isCargoPod) {
    sunShadow = mix(sunShadow, max(sunShadow, 0.14), 0.35);
  }

  float ndlRaw = dot(N, L);
  float ndl = max(ndlRaw, 0.0);
  float ndv = max(dot(N, V), 0.001);
  vec3 H = normalize(L + V);
  float ndh = max(dot(N, H), 0.0);

  vec3 F0 = mix(vec3(0.045), albedoLin, metallic);
  vec3 F = F0 + (1.0 - F0) * pow(1.0 - max(dot(H, V), 0.0), 5.0);
  float specExp = mix(96.0, 16.0, roughness * roughness);
  float specNorm = (specExp + 8.0) / 25.13274;
  float specTerm = pow(ndh, specExp) * specNorm * smoothstep(-0.04, 0.14, ndlRaw);

  vec3 kD = (vec3(1.0) - F) * (1.0 - metallic);
  vec3 directSun = (kD * albedoLin * (ndl * 0.94 + smoothstep(-0.18, 0.36, ndlRaw) * 0.07) + F * specTerm * 0.50)
                 * uSunColor * uSunIntensity * sunShadow * mix(0.32, 1.0, cavityAo);

  // Classical Style E warm ochre-amber terminator glow along light-shadow crease
  float termBand = exp(-pow((ndlRaw - 0.08) * 3.8, 2.0)) * (0.35 + 0.65 * sunShadow) * cavityAo;
  vec3 termTint = vec3(0.30, 0.18, 0.07) * termBand * albedoLin * (1.0 - metallic * 0.40);

  // Noble Desaturated Planet-Shine + Sunlit Ceramic Ring Indirect Orbital Bounce!
  // Matches concept_art_hero.png: shadowed ceramic reads as luminous bone-slate (#6f757e..#8a8c89),
  // gently kissed by cool planetary bounce below (NOT saturated neon baby-blue!)
  vec3 pDir = normalize(uPlanetShineDirWorld);
  float pWrap = clamp(dot(N, pDir) * 0.52 + 0.48, 0.0, 1.0);
  float pFacing = max(dot(N, pDir), 0.0);
  vec3 noblePlanetCol = mix(vec3(0.62, 0.66, 0.72), uPlanetShineColor, 0.44);
  vec3 planetBounce = albedoLin * noblePlanetCol * (0.42 * pWrap + 0.58 * pFacing) * (uPlanetShineIntensity * 1.18) * cavityAo;

  // Soft warm-neutral indirect bounce from the giant 296m sunlit white-ceramic habitat ring & planetary cloud deck
  // Strongest along +/-Z & upper bevels; attenuated cleanly by cavityAo and SSAO so recesses stay deep!
  float ringBounceFac = 0.45 + 0.35 * clamp(dot(N, normalize(vec3(-0.35, 0.30, 0.88))) * 0.5 + 0.5, 0.0, 1.0)
                      + 0.20 * clamp(N.y * 0.5 + 0.5, 0.0, 1.0);
  vec3 ringBounceCol = mix(vec3(0.76, 0.75, 0.73), uSunColor, 0.25);
  // Subtle warm lift when shadowed by hub so shadowed ceramic/ochre retains rich painterly legibility
  float shadowLift = isCargoPod ? 0.30 : (isRadiatorWing ? 0.14 : 0.22);
  vec3 orbitalIndirect = kD * albedoLin * ringBounceCol * ringBounceFac * shadowLift * cavityAo;

  // Brushed Graphite / Ochre Metallic Orbital Environment Reflection (keeps dark gunmetal ribs & yoke sculptural!)
  vec3 R = reflect(-V, N);
  float envHorizon = smoothstep(-0.35, 0.45, R.y);
  vec3 envPlanet = mix(noblePlanetCol * 0.42, vec3(0.48, 0.52, 0.58), smoothstep(-0.8, 0.1, R.y));
  vec3 envSky = mix(vec3(0.14, 0.17, 0.22), uSunColor * 0.55, pow(max(dot(R, L), 0.0), 4.0));
  vec3 envRefl = mix(envPlanet, envSky, envHorizon) * F * mix(0.75, 0.22, roughness) * (0.45 + 0.55 * cavityAo);

  // Deep-space cool-slate ambient + crisp sculptural silhouette rim highlight
  float rim = pow(1.0 - ndv, 2.6);
  float rimSun = 0.26 + 0.74 * smoothstep(-0.35, 0.55, ndlRaw) * (0.35 + 0.65 * sunShadow);
  vec3 rimCol = mix(noblePlanetCol * 0.82, uSunColor * 0.96, rimSun);
  vec3 ambientCol = albedoLin * (uAmbientSpaceRgb * 1.45 + vec3(0.025, 0.027, 0.032)) * cavityAo
                  + rimCol * rim * (0.16 + 0.22 * metallic) * cavityAo
                  + vec3(0.28, 0.32, 0.39) * interiorBayBoost;

  vec3 linearCol = directSun + termTint + planetBounce + orbitalIndirect + envRefl + ambientCol;

  // Warm amber emissive cabin portholes & docking guide beacons
  if (isPorthole) {
    vec3 emissiveLin = pow(vec3(0.985, 0.855, 0.595), vec3(2.2)) * 2.55;
    linearCol = mix(linearCol, emissiveLin, 0.90);
  }

  // Filmic ACES tonemap (calibrated directly to h1_renderer.js DYNAMIC_3D_FRAG + concept_art_hero.png!)
  vec3 srgb = pow(acesToneMap(linearCol * 0.89), vec3(1.0 / 2.2));
  // Subtle classical oil-pigment chromatic refinement
  float lum = dot(srgb, vec3(0.299, 0.587, 0.114));
  srgb = clamp(mix(vec3(lum), srgb, 1.05), 0.0, 1.0);

  fragColor = vec4(srgb, 1.0);
}
`;

  // Pass 3: 1x MRT Geometry Buffer (worldPos+depth, worldNorm+partId, matMeta)
  const GBUF_FRAG = `#version 300 es
precision highp float;

in vec3 vWorldPos;
in vec3 vWorldNorm;
in vec4 vColor;
in vec2 vUv;
in float vLinearDepth;

layout(location = 0) out vec4 outPosDepth;
layout(location = 1) out vec4 outNormPart;
layout(location = 2) out vec4 outMeta;

uniform sampler2D uShadowMap;
uniform mat4 uLightVP;
uniform vec3 uSunDirWorld;

void main() {
  vec3 N = normalize(vWorldNorm);
  vec3 L = normalize(uSunDirWorld);
  float ndl = clamp(dot(N, L), 0.0, 1.0);
  vec3 pBias = vWorldPos + N * 0.55 + L * 0.30;
  vec4 lp = uLightVP * vec4(pBias, 1.0);
  vec3 proj = lp.xyz / max(lp.w, 1e-5) * 0.5 + 0.5;
  float sunVis = 1.0;
  if (proj.x >= 0.0 && proj.x <= 1.0 && proj.y >= 0.0 && proj.y <= 1.0 && proj.z <= 1.0) {
    float sz = texture(uShadowMap, proj.xy).r;
    sunVis = smoothstep(proj.z - 0.0025, proj.z - 0.0005, sz);
  }
  float isEmissive = step(0.78, vColor.a);
  outPosDepth = vec4(vWorldPos, vLinearDepth);
  outNormPart = vec4(N, vUv.y);
  outMeta     = vec4(vColor.a, ndl * sunVis, isEmissive, 1.0);
}
`;

  // Pass 4: Dual-Radius 24-Sample 3D Hemispherical SSAO + Geometric Bevel/Crease Detector
  const SSAO_CURV_FRAG = `#version 300 es
precision highp float;

in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uPosDepthTex;
uniform sampler2D uNormPartTex;
uniform sampler2D uMetaTex;
uniform vec2 uTexel;

float hash12(vec2 p) {
  vec3 p3 = fract(vec3(p.xyx) * 0.1031);
  p3 += dot(p3, p3.yzx + 33.33);
  return fract((p3.x + p3.y) * p3.z);
}

void main() {
  vec4 meta = texture(uMetaTex, vUv);
  if (meta.a < 0.5) {
    fragColor = vec4(1.0, 0.0, 0.0, 0.0);
    return;
  }
  vec4 pd = texture(uPosDepthTex, vUv);
  vec4 np = texture(uNormPartTex, vUv);
  vec3 P = pd.xyz;
  float depth = pd.w;
  vec3 N = normalize(np.xyz);

  // 1. Dual-radius 24-sample golden-spiral 3D hemispherical SSAO
  float rnd = hash12(floor(vUv / uTexel)) * 6.2831853;
  float occTight = 0.0;
  float occBroad = 0.0;
  const float GOLDEN = 2.39996323;

  for (int i = 0; i < 12; i++) {
    float fi = (float(i) + 0.5) / 12.0;
    float ang = rnd + float(i) * GOLDEN;
    vec2 dir = vec2(cos(ang), sin(ang));

    // Tight architectural crevice radius (3..11 px)
    float r1 = mix(2.2, 10.5, sqrt(fi));
    vec2 uv1 = vUv + dir * r1 * uTexel;
    if (texture(uMetaTex, uv1).a > 0.5) {
      vec3 Q = texture(uPosDepthTex, uv1).xyz;
      vec3 d = Q - P;
      float dist = length(d);
      if (dist > 0.18 && dist < 9.5) {
        float cosTheta = dot(N, d / dist);
        float w = smoothstep(9.5, 1.2, dist);
        occTight += smoothstep(0.14, 0.72, cosTheta) * w;
      }
    }

    // Broad structural bounce occlusion radius (10..30 px)
    float r2 = mix(9.5, 29.0, sqrt(fi));
    vec2 uv2 = vUv + dir * r2 * uTexel;
    if (texture(uMetaTex, uv2).a > 0.5) {
      vec3 Q2 = texture(uPosDepthTex, uv2).xyz;
      vec3 d2 = Q2 - P;
      float dist2 = length(d2);
      if (dist2 > 0.5 && dist2 < 28.0) {
        float cosTheta2 = dot(N, d2 / dist2);
        float w2 = smoothstep(28.0, 4.0, dist2);
        occBroad += smoothstep(0.16, 0.74, cosTheta2) * w2;
      }
    }
  }

  float aoTight = 1.0 - clamp((occTight / 12.0) * 1.45, 0.0, 0.78);
  float aoBroad = 1.0 - clamp((occBroad / 12.0) * 1.25, 0.0, 0.65);
  float ao = clamp(aoTight * 0.62 + aoBroad * 0.38, 0.18, 1.0);

  // 2. Geometric Convex Bevel & Concave Crease Detector (for impasto edge highlights & dark panel washes!)
  float convex = 0.0;
  float concave = 0.0;
  const vec2 OFF[4] = vec2[4](vec2(1.5,0.0), vec2(-1.5,0.0), vec2(0.0,1.5), vec2(0.0,-1.5));
  for (int k = 0; k < 4; k++) {
    vec2 nuv = vUv + OFF[k] * uTexel;
    if (texture(uMetaTex, nuv).a < 0.5) continue;
    vec3 Q = texture(uPosDepthTex, nuv).xyz;
    vec3 Nq = normalize(texture(uNormPartTex, nuv).xyz);
    vec3 d = Q - P;
    float dist = length(d);
    if (dist < 0.05 || dist > 6.5) continue;
    float nDiff = 1.0 - clamp(dot(N, Nq), -1.0, 1.0);
    float side = dot(N, d / dist);
    // Neighbor recedes behind tangent plane -> convex bevel edge!
    if (side < -0.06 && nDiff > 0.08) {
      convex = max(convex, smoothstep(0.08, 0.55, nDiff));
    }
    // Neighbor rises in front of tangent plane -> concave architectural corner!
    if (side > 0.06 && nDiff > 0.08) {
      concave = max(concave, smoothstep(0.08, 0.55, nDiff));
    }
  }

  fragColor = vec4(ao, convex, concave, 1.0);
}
`;

  // Pass 5: Combine 4x MSAA Base Shading + SSAO + Crevice Wash into Straight-Alpha Seed + Aux Buffer
  const COMBINE_SEED_FRAG = `#version 300 es
precision highp float;

in vec2 vUv;
layout(location = 0) out vec4 outColorSeed; // rgb = straight-alpha shaded color, a = validSeed (0 or 1)
layout(location = 1) out vec4 outAuxSeed;   // r = depthNorm, g = convexBevel, b = sunlit, a = isEmissive

uniform sampler2D uBaseMsaaTex;
uniform sampler2D uSsaoCurvTex;
uniform sampler2D uPosDepthTex;
uniform sampler2D uMetaTex;
uniform vec2 uTexel;

void main() {
  vec4 base = texture(uBaseMsaaTex, vUv);
  float a = base.a;
  if (a < 0.18) {
    outColorSeed = vec4(0.0);
    outAuxSeed   = vec4(0.5, 0.0, 0.0, 0.0);
    return;
  }

  // Unpremultiply hardware 4x MSAA resolve cleanly
  vec3 rgb = clamp(base.rgb / max(a, 0.001), 0.0, 1.0);

  // Pull SSAO/curvature & meta (fallback to nearest valid 3x3 neighbor if pixel center missed on thin edge)
  vec4 sc = texture(uSsaoCurvTex, vUv);
  vec4 pd = texture(uPosDepthTex, vUv);
  vec4 mt = texture(uMetaTex, vUv);
  if (sc.a < 0.5) {
    for (int dy = -1; dy <= 1; dy++) {
      for (int dx = -1; dx <= 1; dx++) {
        vec2 nuv = vUv + vec2(float(dx), float(dy)) * uTexel;
        vec4 scN = texture(uSsaoCurvTex, nuv);
        if (scN.a > 0.5) {
          sc = scN;
          pd = texture(uPosDepthTex, nuv);
          mt = texture(uMetaTex, nuv);
          break;
        }
      }
      if (sc.a > 0.5) break;
    }
  }

  float ao = sc.a > 0.5 ? sc.r : 0.92;
  float convex = sc.a > 0.5 ? sc.g : 0.0;
  float concave = sc.a > 0.5 ? sc.b : 0.0;
  float isEmissive = mt.a > 0.5 ? mt.b : 0.0;
  float sunlit = mt.a > 0.5 ? mt.g : 0.35;
  float depthNorm = mt.a > 0.5 ? clamp((pd.w - 490.0) / 380.0, 0.0, 1.0) : 0.45;

  if (isEmissive < 0.5) {
    // Rich cool-umber/slate classical oil ambient occlusion shadow tint
    vec3 aoTint = mix(vec3(0.22, 0.25, 0.34), vec3(1.0), ao);
    rgb *= aoTint;
    // Deep architectural crevice Payne's-grey / burnt-umber oil wash in concave corners
    rgb *= mix(1.0, 0.54, concave * 0.85);
    // Subtle warm sunlit edge catch on convex bevels (amplified further in impasto pass)
    rgb = clamp(rgb + vec3(0.085, 0.078, 0.064) * convex * (0.25 + 0.75 * sunlit), 0.0, 1.0);
  }

  outColorSeed = vec4(rgb, 1.0);
  outAuxSeed   = vec4(depthNorm, convex, sunlit, isEmissive);
}
`;

  // Pass 6: Outward RGB + Aux Silhouette Edge Bleed (eliminates 100% of dark halo / alpha bleed!)
  const BLEED_FRAG = `#version 300 es
precision highp float;

in vec2 vUv;
layout(location = 0) out vec4 outColor;
layout(location = 1) out vec4 outAux;

uniform sampler2D uColorTex;
uniform sampler2D uAuxTex;
uniform vec2 uTexel;
uniform float uStepPx;

void main() {
  vec4 c0 = texture(uColorTex, vUv);
  vec4 a0 = texture(uAuxTex, vUv);
  if (c0.a > 0.5) {
    outColor = c0;
    outAux   = a0;
    return;
  }
  vec3 sumC = vec3(0.0);
  vec4 sumA = vec4(0.0);
  float wSum = 0.0;
  for (int dy = -1; dy <= 1; dy++) {
    for (int dx = -1; dx <= 1; dx++) {
      if (dx == 0 && dy == 0) continue;
      vec2 nuv = vUv + vec2(float(dx), float(dy)) * uTexel * uStepPx;
      vec4 cn = texture(uColorTex, nuv);
      if (cn.a > 0.5) {
        float w = (dx == 0 || dy == 0) ? 1.414 : 1.0;
        sumC += cn.rgb * w;
        sumA += texture(uAuxTex, nuv) * w;
        wSum += w;
      }
    }
  }
  if (wSum > 0.0) {
    outColor = vec4(sumC / wSum, 1.0);
    outAux   = sumA / wSum;
  } else {
    outColor = vec4(0.0);
    outAux   = a0;
  }
}
`;

  // Pass 7: Distance-Adaptive Hybrid Structure Tensor (on RGB-bled buffer)
  const TENSOR_FRAG = `#version 300 es
precision highp float;

in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uBledColorTex;
uniform sampler2D uBledAuxTex;
uniform vec2 uTexel;

float lum(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }

void main() {
  vec4 center = texture(uBledColorTex, vUv);
  if (center.a < 0.5) {
    fragColor = vec4(1.0, 0.5, 0.0, 0.5);
    return;
  }
  float E = 0.0, F = 0.0, G = 0.0, wSum = 0.0;
  for (int dy = -2; dy <= 2; dy++) {
    for (int dx = -2; dx <= 2; dx++) {
      float w = exp(-0.35 * float(dx * dx + dy * dy));
      vec2 p = vUv + vec2(float(dx), float(dy)) * uTexel;
      float tl = lum(texture(uBledColorTex, p + vec2(-uTexel.x, -uTexel.y)).rgb);
      float tc = lum(texture(uBledColorTex, p + vec2( 0.0,      -uTexel.y)).rgb);
      float tr = lum(texture(uBledColorTex, p + vec2( uTexel.x, -uTexel.y)).rgb);
      float ml = lum(texture(uBledColorTex, p + vec2(-uTexel.x,  0.0     )).rgb);
      float mr = lum(texture(uBledColorTex, p + vec2( uTexel.x,  0.0     )).rgb);
      float bl = lum(texture(uBledColorTex, p + vec2(-uTexel.x,  uTexel.y)).rgb);
      float bc = lum(texture(uBledColorTex, p + vec2( 0.0,       uTexel.y)).rgb);
      float br = lum(texture(uBledColorTex, p + vec2( uTexel.x,  uTexel.y)).rgb);
      float gx = (-tl - 2.0 * ml - bl + tr + 2.0 * mr + br) * 0.25;
      float gy = (-tl - 2.0 * tc - tr + bl + 2.0 * bc + br) * 0.25;
      E += w * gx * gx;
      F += w * gx * gy;
      G += w * gy * gy;
      wSum += w;
    }
  }
  E /= wSum; F /= wSum; G /= wSum;
  float disc = sqrt(max((E - G) * (E - G) + 4.0 * F * F, 0.0));
  float l1 = 0.5 * (E + G + disc);
  float l2 = 0.5 * (E + G - disc);
  // Brushstroke tangent runs parallel to contour edge (gradient + 90 deg)
  float phi = 0.5 * atan(2.0 * F, E - G) + 1.5707963;
  float aniso = clamp((l1 - l2) / max(l1 + l2, 1e-5), 0.0, 1.0);

  // Distance-adaptive brushstroke convergence:
  // Foreground forward hub & cargo pod -> richer confident strokes (1.0)
  // Distant aft spine & radiator wings -> tighter converged restrained strokes (0.50)
  float depthNorm = texture(uBledAuxTex, vUv).r;
  float strokeScale = mix(1.0, 0.50, smoothstep(0.18, 0.85, depthNorm));
  fragColor = vec4(cos(phi) * 0.5 + 0.5, sin(phi) * 0.5 + 0.5, aniso, strokeScale);
}
`;

  // Pass 8: Depth-Adaptive 8-Sector Anisotropic Kuwahara Oil Coalescence
  const KUWAHARA_FRAG = `#version 300 es
precision highp float;

in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uBledColorTex;
uniform sampler2D uBledAuxTex;
uniform sampler2D uTensorTex;
uniform sampler2D uBaseMsaaTex;
uniform vec2 uTexel;

const float PI = 3.14159265359;

void main() {
  vec4 bled = texture(uBledColorTex, vUv);
  if (bled.a < 0.5) {
    fragColor = vec4(0.0);
    return;
  }

  vec4 tInfo = texture(uTensorTex, vUv);
  float cs = tInfo.r * 2.0 - 1.0;
  float sn = tInfo.g * 2.0 - 1.0;
  float aniso = tInfo.b;
  float strokeScale = tInfo.a;

  // Guard thin truss struts & radiator ribs from over-blurring while keeping broad panels richly painted
  float nA =
    texture(uBaseMsaaTex, vUv + vec2( uTexel.x * 2.5, 0.0)).a +
    texture(uBaseMsaaTex, vUv + vec2(-uTexel.x * 2.5, 0.0)).a +
    texture(uBaseMsaaTex, vUv + vec2(0.0,  uTexel.y * 2.5)).a +
    texture(uBaseMsaaTex, vUv + vec2(0.0, -uTexel.y * 2.5)).a;
  float thinGuard = smoothstep(1.2, 3.6, nA);

  vec4 aux = texture(uBledAuxTex, vUv);
  float isEmissive = aux.a;

  float radius = mix(1.85, 4.15, strokeScale * (0.35 + 0.65 * thinGuard));
  float alphaEcc = 1.15;
  float a = radius * (alphaEcc + aniso) / alphaEcc;
  float b = radius * alphaEcc / (alphaEcc + aniso);
  mat2 SR = mat2(cs / max(a, 1.0), -sn / max(a, 1.0),
                 sn / max(b, 1.0),  cs / max(b, 1.0));

  vec3 m[8];
  vec3 s[8];
  float wSum[8];
  for (int k = 0; k < 8; k++) {
    m[k] = vec3(0.0);
    s[k] = vec3(0.0);
    wSum[k] = 0.0;
  }

  int maxR = int(ceil(clamp(radius * 1.45, 2.0, 6.0)));
  for (int j = -6; j <= 6; j++) {
    if (abs(j) > maxR) continue;
    for (int i = -6; i <= 6; i++) {
      if (abs(i) > maxR) continue;
      vec2 off = vec2(float(i), float(j));
      vec2 v = SR * off;
      float r2 = dot(v, v);
      if (r2 > 1.0) continue;

      vec4 smp = texture(uBledColorTex, vUv + off * uTexel);
      if (smp.a < 0.5) continue;

      float gW = exp(-2.1 * r2);
      float ang = atan(v.y, v.x);
      if (ang < 0.0) ang += 2.0 * PI;
      float sectorF = ang / (PI * 0.25);
      int k0 = int(floor(sectorF)) & 7;
      int k1 = (k0 + 1) & 7;
      float frac = fract(sectorF);
      float w0 = gW * (1.0 - smoothstep(0.30, 0.92, frac));
      float w1 = gW * smoothstep(0.08, 0.70, frac);

      vec3 c = smp.rgb;
      m[k0] += c * w0; s[k0] += c * c * w0; wSum[k0] += w0;
      m[k1] += c * w1; s[k1] += c * c * w1; wSum[k1] += w1;
    }
  }

  vec3 finalCol = vec3(0.0);
  float totalW = 0.0;
  const float q = 11.0;
  for (int k = 0; k < 8; k++) {
    if (wSum[k] < 1e-4) continue;
    vec3 meanC = m[k] / wSum[k];
    vec3 varC = max(s[k] / wSum[k] - meanC * meanC, vec3(0.0));
    float sigma2 = varC.r + varC.g + varC.b;
    float wk = 1.0 / (1.0 + pow(sigma2 * 3600.0, q * 0.5));
    finalCol += meanC * wk;
    totalW += wk;
  }
  vec3 kuw = totalW > 1e-4 ? (finalCol / totalW) : bled.rgb;

  // Blend cleanly preserving crisp fine struts & warm glowing portholes
  float mixW = mix(0.44, 0.84, thinGuard) * (1.0 - isEmissive * 0.85);
  vec3 outRgb = mix(bled.rgb, kuw, mixW);
  fragColor = vec4(outRgb, 1.0);
}
`;

  // Pass 9: Classical Impasto Oil Brushwork, Directional Bristle LIC, Chiaroscuro Glaze,
  // Sunlit Bevel Impasto Ridges, Classical Oil Linen Canvas & Exact 4x MSAA Straight Alpha!
  const OIL_IMPASTO_FRAG = `#version 300 es
precision highp float;

in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uKuwTex;
uniform sampler2D uBledAuxTex;
uniform sampler2D uTensorTex;
uniform sampler2D uBaseMsaaTex;
uniform vec2 uTexel;
uniform vec2 uResolution;
uniform vec2 uSunDirScreen; // projected sun direction in screen XY for impasto relief!

float hash21(vec2 p) {
  p = fract(p * vec2(123.34, 456.21));
  p += dot(p, p + 45.32);
  return fract(p.x * p.y);
}

float vnoise2(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(hash21(i + vec2(0.0, 0.0)), hash21(i + vec2(1.0, 0.0)), u.x),
    mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), u.x),
    u.y
  );
}

// Evaluate directional paint thickness / bristle height field in tangent coordinates
float brushField(vec2 px, vec2 tang, vec2 perp, float scale) {
  float along = dot(px, tang) / max(scale, 0.35);
  float across = dot(px, perp) / max(scale, 0.35);
  // Broad tactile oil brush dab envelope
  float dabBroad = vnoise2(vec2(along * 0.055, across * 0.24));
  // Fine hog-bristle hair tracks running along the brushstroke
  float bristleFine = vnoise2(vec2(along * 0.09, across * 1.15) + vec2(dabBroad * 1.8, 0.0));
  // Subtle dry-brush stipple drag
  float dryDrag = vnoise2(vec2(along * 0.22, across * 0.65) + vec2(7.3, 2.9));
  return dabBroad * 0.50 + bristleFine * 0.34 + dryDrag * 0.16;
}

void main() {
  // Exact 4x MSAA silhouette alpha (ZERO pixels outside hull!)
  float msaaA = texture(uBaseMsaaTex, vUv).a;
  if (msaaA <= 0.002) {
    fragColor = vec4(0.0, 0.0, 0.0, 0.0);
    return;
  }

  vec3 baseCol = texture(uKuwTex, vUv).rgb;
  vec4 tInfo = texture(uTensorTex, vUv);
  vec4 aux = texture(uBledAuxTex, vUv);

  vec2 tang = normalize(vec2(tInfo.r * 2.0 - 1.0, tInfo.g * 2.0 - 1.0) + vec2(1e-5, 0.0));
  vec2 perp = vec2(-tang.y, tang.x);
  float aniso = tInfo.b;
  float strokeScale = tInfo.a; // 1.0 foreground -> 0.50 distant aft!
  float convexBevel = aux.g;
  float sunlit = aux.b;
  float isEmissive = aux.a;

  // Thin-feature guard so narrow struts keep crisp edges
  float nA =
    texture(uBaseMsaaTex, vUv + vec2( uTexel.x * 2.0, 0.0)).a +
    texture(uBaseMsaaTex, vUv + vec2(-uTexel.x * 2.0, 0.0)).a +
    texture(uBaseMsaaTex, vUv + vec2(0.0,  uTexel.y * 2.0)).a +
    texture(uBaseMsaaTex, vUv + vec2(0.0, -uTexel.y * 2.0)).a;
  float thinGuard = smoothstep(1.2, 3.6, nA);

  // 1. Directional Flow-Aligned Oil-Paint Coalescence (subtle 7-tap LIC smear along brushstroke tangent)
  vec3 licCol = baseCol * 0.36;
  float licW = 0.36;
  float stepLen = mix(0.65, 1.45, strokeScale) * (0.4 + 0.6 * thinGuard);
  for (int k = -3; k <= 3; k++) {
    if (k == 0) continue;
    vec2 sUv = vUv + tang * (float(k) * stepLen) * uTexel;
    vec3 sC = texture(uKuwTex, sUv).rgb;
    // Edge-stopping weight so brushstrokes never bleed across dark panel seams or material boundaries!
    float colDiff = length(sC - baseCol);
    float w = exp(-0.18 * float(k * k)) * exp(-colDiff * 14.0);
    licCol += sC * w;
    licW += w;
  }
  vec3 col = mix(baseCol, licCol / max(licW, 1e-4), 0.72 * (1.0 - isEmissive * 0.9));

  // 2. Multi-Scale Impasto Brushstroke Height Field & Directional Paint-Ridge Relief
  vec2 px = vUv * uResolution;
  float bScale = mix(0.68, 1.32, strokeScale);
  float hC = brushField(px, tang, perp, bScale);
  float hX = brushField(px + vec2(1.4, 0.0), tang, perp, bScale);
  float hY = brushField(px + vec2(0.0, 1.4), tang, perp, bScale);
  vec2 hGrad = vec2(hX - hC, hY - hC);

  // Medium-scale classical flat-brush tonal block strokes following structure-tensor tangent
  float strokeBlock = vnoise2(vec2(dot(px, tang) * 0.036, dot(px, perp) * 0.145) / max(bScale, 0.4) + vec2(17.3, 9.1));

  float lum = dot(col, vec3(0.299, 0.587, 0.114));
  // Classical "thick lights, thin darks" oil painting rule: stronger impasto ridges on bright ceramic/ochre!
  float paintThickness = smoothstep(0.12, 0.82, lum) * (0.48 + 0.52 * strokeScale) * (0.45 + 0.55 * thinGuard);
  float ridgeLight = dot(hGrad, normalize(uSunDirScreen + vec2(1e-4, 0.0))) * 3.4;
  float bristleVal = ((hC - 0.5) * 0.105 + (strokeBlock - 0.5) * 0.055) * (0.50 + 0.50 * strokeScale) * (0.45 + 0.55 * thinGuard);

  // 3. Classical Chiaroscuro Oil Pigment Micro-Temperature Variation (warm ivory lights / noble slate shadows)
  float dabTemp = (strokeBlock - 0.5) * 2.0;
  vec3 warmShift = vec3( 0.026,  0.013, -0.020) * dabTemp * smoothstep(0.20, 0.76, lum);
  vec3 coolShift = vec3(-0.014,  0.002,  0.018) * dabTemp * (1.0 - smoothstep(0.18, 0.58, lum));

  if (isEmissive < 0.5) {
    col += vec3(bristleVal) * (0.62 + 0.58 * lum);
    col += vec3(1.00, 0.96, 0.87) * ridgeLight * 0.088 * paintThickness;
    col += (warmShift + coolShift) * (0.55 + 0.45 * strokeScale);

    // Hand-painted impasto edge catchlights along convex architectural bevels (exact concept_art_hero.png hallmark!)
    // Sunlit bevels receive warm cream-ivory strokes; bounce-lit shadow bevels receive delicate pale silver-bone strokes!
    float bevelBrush = 0.62 + 0.75 * hC;
    vec3 sunlitBevelCol = vec3(0.96, 0.92, 0.83);
    vec3 shadowBevelCol = vec3(0.76, 0.78, 0.80);
    vec3 bevelCol = mix(shadowBevelCol, sunlitBevelCol, smoothstep(0.05, 0.45, sunlit));
    float bevelStrength = convexBevel * mix(0.22, 0.44, smoothstep(0.05, 0.50, sunlit)) * bevelBrush * smoothstep(0.08, 0.35, lum);
    col = mix(col, max(col, bevelCol * (0.68 + 0.32 * lum)), clamp(bevelStrength, 0.0, 0.52));

    // 4. Delicate Classical Woven Oil-Linen Canvas Tooth (matching concept_art_hero.png!)
    float warp = sin(px.x * 1.85 + sin(px.y * 0.42) * 0.35);
    float weft = sin(px.y * 1.85 + sin(px.x * 0.42) * 0.35);
    float weave = (warp * weft * 0.55 + (warp + weft) * 0.22) * 0.020;
    float canvasVis = smoothstep(0.06, 0.32, lum) * (1.0 - smoothstep(0.86, 0.99, lum) * 0.48);
    col += vec3(weave) * canvasVis;

    // Subtle rich museum oil-varnish tonal curve (deep velvety umber-slate shadows, luminous creamy highlights)
    float l2 = dot(col, vec3(0.299, 0.587, 0.114));
    col = mix(vec3(l2), col, 1.05);
    col = clamp((col - 0.42) * 1.05 + 0.42, 0.0, 1.0);
  }

  // Output STRICT straight-alpha RGBA (premultiply is NEVER applied here!)
  fragColor = vec4(clamp(col, 0.0, 1.0), msaaA);
}
`;

  // Dedicated Stress Test 1 Pass: 3D Contact AO + Planet-Shine Cast Shadow from cargo_pod_01 onto fore hub
  const CARGO_SHADOW_FRAG = `#version 300 es
precision highp float;

in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uForePosDepthTex;
uniform sampler2D uForeNormPartTex;
uniform sampler2D uForeMetaTex;
uniform sampler2D uForeMsaaTex;
uniform sampler2D uPodPlanetShadowMap;
uniform mat4 uPodPlanetVP;
uniform vec2 uResolution;
uniform vec3 uPlanetShineDirWorld;

float hash21(vec2 p) {
  p = fract(p * vec2(123.34, 456.21));
  p += dot(p, p + 45.32);
  return fract(p.x * p.y);
}
float vnoise2(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(hash21(i), hash21(i + vec2(1,0)), u.x),
    mix(hash21(i + vec2(0,1)), hash21(i + vec2(1,1)), u.x),
    u.y
  );
}

// Signed distance to oriented box in local coordinates
float sdBox(vec3 p, vec3 b) {
  vec3 q = abs(p) - b;
  return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

void main() {
  float foreA = texture(uForeMsaaTex, vUv).a;
  if (foreA <= 0.004) {
    fragColor = vec4(0.0, 0.0, 0.0, 0.0);
    return;
  }

  vec4 meta = texture(uForeMetaTex, vUv);
  if (meta.a < 0.5) {
    fragColor = vec4(0.0, 0.0, 0.0, 0.0);
    return;
  }

  vec3 P = texture(uForePosDepthTex, vUv).xyz;
  vec3 N = normalize(texture(uForeNormPartTex, vUv).xyz);

  // Cargo pod local basis (exact match to station_spec.json & build_station_glbs.py)
  vec3 podCenter = vec3(-49.0, -28.6, 88.0);
  vec3 eAxis = normalize(vec3(-0.8638, -0.5039, 0.0));
  vec3 ez    = vec3(0.0, 0.0, 1.0);
  vec3 ePerp = normalize(cross(ez, eAxis));

  vec3 rel = P - podCenter;
  vec3 localP = vec3(dot(rel, ePerp), dot(rel, ez), dot(rel, eAxis));

  // Strictly localized around the cargo port neighborhood (leaves rest of station 100% untouched!)
  if (length(rel) > 58.0 || P.z < 56.0 || P.z > 122.0) {
    fragColor = vec4(0.0, 0.0, 0.0, 0.0);
    return;
  }

  // 1. Exact 3D Distance & Hemispherical Contact AO from cargo_pod_01 main hull + clamping flange
  float dMain   = sdBox(localP, vec3(12.8, 15.8, 21.8));
  float dCollar = sdBox(localP - vec3(0.0, 0.0, -24.5), vec3(13.6, 13.6, 4.5));
  float dPod = min(dMain, dCollar);

  // Direction from surface point P toward nearest bulk of cargo pod
  vec3 clampedLocal = clamp(localP, vec3(-12.5, -15.5, -26.0), vec3(12.5, 15.5, 20.0));
  vec3 nearestPodW = podCenter + ePerp * clampedLocal.x + ez * clampedLocal.y + eAxis * clampedLocal.z;
  vec3 toPod = nearestPodW - P;
  float distToPod = max(length(toPod), 0.1);
  vec3 dirToPod = toPod / distToPod;

  // Surfaces facing the pod or hugging the port collar catch deep sculptural contact AO
  float facing = smoothstep(-0.42, 0.55, dot(N, dirToPod));
  float contactTight = exp(-max(dPod, 0.0) * 0.25) * (0.60 + 0.40 * facing);
  float contactBroad = exp(-max(dPod, 0.0) * 0.125) * facing;

  // Deepen specifically around the octagonal port collar sleeve & root junction (r_port in [21, 34])
  vec3 relAxis = P - vec3(0.0, 0.0, 88.0);
  float alongPort = dot(relAxis, eAxis);
  float radialPort = length(relAxis - eAxis * alongPort);
  float collarRing = smoothstep(22.0, 14.2, radialPort) * smoothstep(18.5, 26.0, alongPort);

  // 2. Soft 16-tap Hardware Shadow Map of cargo_pod_01 from planet_shine_dir_world (upward bounce shadow!)
  vec3 pL = normalize(uPlanetShineDirWorld);
  vec4 lp = uPodPlanetVP * vec4(P + N * 0.6, 1.0);
  vec3 proj = lp.xyz / max(lp.w, 1e-5) * 0.5 + 0.5;
  float planetOcc = 0.0;
  if (proj.x > 0.01 && proj.x < 0.99 && proj.y > 0.01 && proj.y < 0.99 && proj.z < 0.999) {
    float texel = 12.0 / 2048.0; // Wide penumbra from curved planet horizon below
    const float GOLD = 2.39996323;
    for (int i = 0; i < 16; i++) {
      float r = sqrt((float(i) + 0.5) / 16.0);
      float a = float(i) * GOLD;
      vec2 off = vec2(cos(a), sin(a)) * r * texel;
      float sz = texture(uPodPlanetShadowMap, proj.xy + off).r;
      planetOcc += smoothstep(proj.z + 0.001, proj.z - 0.003, sz);
    }
    planetOcc /= 16.0;
    float pAccept = smoothstep(-0.30, 0.55, dot(N, pL));
    planetOcc *= pAccept * smoothstep(38.0, 8.0, max(dPod, 0.0));
  }

  // Combine physically grounded contact AO + collar shadow + planet-shine cast shadow
  float shad = 0.0;
  shad = max(shad, contactTight * 0.95);
  shad = max(shad, contactBroad * 0.72);
  shad = max(shad, collarRing * 0.92);
  shad = clamp(shad + planetOcc * 0.58 * (1.0 - shad * 0.45), 0.0, 0.98);

  // Subtle painterly oil-glaze brush grain on shadow penumbra so it integrates with Style E plates
  vec2 px = vUv * uResolution;
  float brushNoise = (vnoise2(px * 0.09) - 0.5) * 0.075 * smoothstep(0.05, 0.35, shad) * (1.0 - smoothstep(0.72, 0.96, shad));
  shad = clamp(shad + brushNoise, 0.0, 1.0);

  // Clean smooth cutoff so unrelated hub pixels stay 100% untouched
  shad *= smoothstep(0.06, 0.14, shad);
  float outA = shad * foreA;
  if (outA <= 0.002) {
    fragColor = vec4(0.0, 0.0, 0.0, 0.0);
    return;
  }

  // Deep cool umber-slate oil shadow pigment (richer burnt-umber in deepest contact core)
  vec3 shadRgb = mix(vec3(0.15, 0.19, 0.27), vec3(0.10, 0.10, 0.13), smoothstep(0.35, 0.90, shad));
  fragColor = vec4(shadRgb, outA);
}
`;

  // =========================================================================
  // WebGL2 Context & Helper Infrastructure
  // =========================================================================

  const canvas = document.getElementById('glc');
  const gl = canvas.getContext('webgl2', {
    alpha: true,
    antialias: false,
    depth: false,
    premultipliedAlpha: false,
    preserveDrawingBuffer: true
  });
  if (!gl) throw new Error('WebGL2 unavailable');
  const extFloat = gl.getExtension('EXT_color_buffer_float');
  if (!extFloat) throw new Error('EXT_color_buffer_float unavailable');

  function compile(type, src) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      throw new Error('Shader error:\n' + gl.getShaderInfoLog(sh) + '\n' + src.slice(0, 300));
    }
    return sh;
  }

  function link(vs, fs) {
    const p = gl.createProgram();
    gl.attachShader(p, compile(gl.VERTEX_SHADER, vs));
    gl.attachShader(p, compile(gl.FRAGMENT_SHADER, fs));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
      throw new Error('Link error: ' + gl.getProgramInfoLog(p));
    }
    return p;
  }

  function makeTex(w, h, internalFmt, fmt, type, filter) {
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, filter);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, filter);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texImage2D(gl.TEXTURE_2D, 0, internalFmt, w, h, 0, fmt, type, null);
    gl.bindTexture(gl.TEXTURE_2D, null);
    return tex;
  }

  function makeFbo(w, h, specs, withDepth) {
    const fb = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    const texs = [];
    const bufs = [];
    for (let i = 0; i < specs.length; i++) {
      const s = specs[i];
      const tex = makeTex(w, h, s.internalFmt, s.fmt, s.type, s.filter || gl.NEAREST);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0 + i, gl.TEXTURE_2D, tex, 0);
      texs.push(tex);
      bufs.push(gl.COLOR_ATTACHMENT0 + i);
    }
    gl.drawBuffers(bufs);
    let depthRb = null;
    if (withDepth) {
      depthRb = gl.createRenderbuffer();
      gl.bindRenderbuffer(gl.RENDERBUFFER, depthRb);
      gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT24, w, h);
      gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, depthRb);
    }
    const status = gl.checkFramebufferStatus(gl.FRAMEBUFFER);
    if (status !== gl.FRAMEBUFFER_COMPLETE) {
      throw new Error('FBO incomplete: 0x' + status.toString(16));
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    return { fb, texs, depthRb, w, h };
  }

  function makeMsaaFbo(w, h, samples) {
    const maxS = gl.getParameter(gl.MAX_SAMPLES) || 4;
    const s = Math.min(samples, maxS);
    const fb = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    const colorRb = gl.createRenderbuffer();
    gl.bindRenderbuffer(gl.RENDERBUFFER, colorRb);
    gl.renderbufferStorageMultisample(gl.RENDERBUFFER, s, gl.RGBA8, w, h);
    gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, colorRb);
    const depthRb = gl.createRenderbuffer();
    gl.bindRenderbuffer(gl.RENDERBUFFER, depthRb);
    gl.renderbufferStorageMultisample(gl.RENDERBUFFER, s, gl.DEPTH_COMPONENT24, w, h);
    gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, depthRb);
    const status = gl.checkFramebufferStatus(gl.FRAMEBUFFER);
    if (status !== gl.FRAMEBUFFER_COMPLETE) {
      throw new Error('MSAA FBO incomplete: 0x' + status.toString(16));
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    return { fb, colorRb, depthRb, w, h, samples: s };
  }

  // Build exact triangle-filtered index sub-VAO from a GLB ArrayBuffer (e.g. v < 0.25 vs v >= 0.25)
  function buildFilteredMeshFromGlb(arrayBuffer, filterFn) {
    const { gltf, binBytes } = window.H1GlbLoader.parseGlbChunks(arrayBuffer);
    const prim = gltf.meshes[0].primitives[0];
    function readAcc(idx) {
      const acc = gltf.accessors[idx];
      const bv = gltf.bufferViews[acc.bufferView];
      const start = (bv.byteOffset || 0) + (acc.byteOffset || 0);
      const comps = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4 }[acc.type];
      const Ctor = { 5126: Float32Array, 5123: Uint16Array, 5125: Uint32Array }[acc.componentType];
      return new Ctor(binBytes.buffer, binBytes.byteOffset + start, acc.count * comps);
    }
    const pos = readAcc(prim.attributes.POSITION);
    const nrm = readAcc(prim.attributes.NORMAL);
    const col = readAcc(prim.attributes.COLOR_0);
    const uv  = readAcc(prim.attributes.TEXCOORD_0);
    const idx = readAcc(prim.indices);

    const outIdx = [];
    for (let t = 0; t < idx.length; t += 3) {
      const i0 = idx[t], i1 = idx[t + 1], i2 = idx[t + 2];
      const vAvg = (uv[i0 * 2 + 1] + uv[i1 * 2 + 1] + uv[i2 * 2 + 1]) / 3.0;
      if (!filterFn || filterFn(vAvg)) {
        outIdx.push(i0, i1, i2);
      }
    }
    const useU32 = (pos.length / 3) > 65535;
    const idxTyped = useU32 ? new Uint32Array(outIdx) : new Uint16Array(outIdx);

    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    const upload = (loc, data, size) => {
      const b = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, b);
      gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, size, gl.FLOAT, false, 0, 0);
    };
    upload(0, pos, 3);
    upload(1, nrm, 3);
    upload(2, col, 4);
    upload(3, uv,  2);
    gl.bindBuffer(gl.ARRAY_BUFFER, null);

    const ebo = gl.createBuffer();
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ebo);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, idxTyped, gl.STATIC_DRAW);
    gl.bindVertexArray(null);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, null);

    return {
      vao,
      indexCount: idxTyped.length,
      indexType: useU32 ? gl.UNSIGNED_INT : gl.UNSIGNED_SHORT
    };
  }

  function makeOrthoLightVP(dirWorld, center, halfExtent, depthHalf) {
    const M = window.H1StationMath;
    const L = M.vec3Normalize(dirWorld);
    const eye = M.vec3Add(center, M.vec3Scale(L, depthHalf));
    const up = Math.abs(L[1]) < 0.92 ? [0, 1, 0] : [1, 0, 0];
    const view = M.mat4LookAt(eye, center, up);
    // Standard right-handed OpenGL ortho projection (z in [-1, +1], looking down -Z)
    const l = -halfExtent, r = halfExtent, b = -halfExtent, t = halfExtent;
    const n = 0.0, f = depthHalf * 2.0;
    const ortho = new Float32Array(16);
    ortho[0] = 2 / (r - l);
    ortho[5] = 2 / (t - b);
    ortho[10] = -2 / (f - n);
    ortho[12] = -(r + l) / (r - l);
    ortho[13] = -(t + b) / (t - b);
    ortho[14] = -(f + n) / (f - n);
    ortho[15] = 1.0;
    return M.mat4Mul(ortho, view);
  }

  // Compile all programs
  const progs = {
    depthOnly:   link(DEPTH_ONLY_VERT, DEPTH_ONLY_FRAG),
    shadow:      link(SHADOW_VERT, SHADOW_FRAG),
    baseShade:   link(MESH_VERT, BASE_SHADE_FRAG),
    gbuf:        link(MESH_VERT, GBUF_FRAG),
    ssaoCurv:    link(QUAD_VERT, SSAO_CURV_FRAG),
    combineSeed: link(QUAD_VERT, COMBINE_SEED_FRAG),
    bleed:       link(QUAD_VERT, BLEED_FRAG),
    tensor:      link(QUAD_VERT, TENSOR_FRAG),
    kuwahara:    link(QUAD_VERT, KUWAHARA_FRAG),
    oilImpasto:  link(QUAD_VERT, OIL_IMPASTO_FRAG),
    cargoShadow: link(QUAD_VERT, CARGO_SHADOW_FRAG)
  };

  const quadVao = gl.createVertexArray();

  // Allocate reusable GPU FBOs
  const fbos = {
    sunShadow:    makeFbo(SHADOW_SIZE, SHADOW_SIZE, [{ internalFmt: gl.R32F, fmt: gl.RED, type: gl.FLOAT, filter: gl.NEAREST }], true),
    planetShadow: makeFbo(SHADOW_SIZE, SHADOW_SIZE, [{ internalFmt: gl.R32F, fmt: gl.RED, type: gl.FLOAT, filter: gl.NEAREST }], true),
    msaaBase:     makeMsaaFbo(W, H, 4),
    baseResolve:  makeFbo(W, H, [{ internalFmt: gl.RGBA8, fmt: gl.RGBA, type: gl.UNSIGNED_BYTE, filter: gl.LINEAR }], false),
    gbuf:         makeFbo(W, H, [
      { internalFmt: gl.RGBA32F, fmt: gl.RGBA, type: gl.FLOAT, filter: gl.NEAREST },
      { internalFmt: gl.RGBA32F, fmt: gl.RGBA, type: gl.FLOAT, filter: gl.NEAREST },
      { internalFmt: gl.RGBA8,   fmt: gl.RGBA, type: gl.UNSIGNED_BYTE, filter: gl.NEAREST }
    ], true),
    ssaoCurv:     makeFbo(W, H, [{ internalFmt: gl.RGBA8, fmt: gl.RGBA, type: gl.UNSIGNED_BYTE, filter: gl.NEAREST }], false),
    bleedA:       makeFbo(W, H, [
      { internalFmt: gl.RGBA8, fmt: gl.RGBA, type: gl.UNSIGNED_BYTE, filter: gl.LINEAR },
      { internalFmt: gl.RGBA8, fmt: gl.RGBA, type: gl.UNSIGNED_BYTE, filter: gl.LINEAR }
    ], false),
    bleedB:       makeFbo(W, H, [
      { internalFmt: gl.RGBA8, fmt: gl.RGBA, type: gl.UNSIGNED_BYTE, filter: gl.LINEAR },
      { internalFmt: gl.RGBA8, fmt: gl.RGBA, type: gl.UNSIGNED_BYTE, filter: gl.LINEAR }
    ], false),
    tensor:       makeFbo(W, H, [{ internalFmt: gl.RGBA8, fmt: gl.RGBA, type: gl.UNSIGNED_BYTE, filter: gl.NEAREST }], false),
    kuw:          makeFbo(W, H, [{ internalFmt: gl.RGBA8, fmt: gl.RGBA, type: gl.UNSIGNED_BYTE, filter: gl.LINEAR }], false),
    finalOut:     makeFbo(W, H, [{ internalFmt: gl.RGBA8, fmt: gl.RGBA, type: gl.UNSIGNED_BYTE, filter: gl.NEAREST }], false)
  };

  function drawMesh(m) {
    gl.bindVertexArray(m.vao);
    gl.drawElements(gl.TRIANGLES, m.indexCount, m.indexType, 0);
    gl.bindVertexArray(null);
  }

  function drawQuad() {
    gl.bindVertexArray(quadVao);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    gl.bindVertexArray(null);
  }

  function bindTex(unit, tex, prog, name) {
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.uniform1i(gl.getUniformLocation(prog, name), unit);
  }

  let SPEC = null;
  let MESHES = {};

  function getLighting(presetKey) {
    const p = SPEC.lighting.presets[presetKey];
    const landC = SPEC.planet.land_mode_color_constraints;
    return {
      sunDirWorld: window.H1StationMath.vec3Normalize(p.sun_dir_world),
      sunColor: p.sun_color_linear,
      sunIntensity: p.sun_intensity,
      planetShineDirWorld: window.H1StationMath.vec3Normalize(p.planet_shine_dir_world),
      planetShineColor: landC.planet_shine_bounce_rgb,
      planetShineIntensity: p.planet_shine_intensity,
      ambientSpaceRgb: p.ambient_space_rgb
    };
  }

  function renderShadowMap(targetFbo, lightVP, casterList) {
    gl.bindFramebuffer(gl.FRAMEBUFFER, targetFbo.fb);
    gl.viewport(0, 0, targetFbo.w, targetFbo.h);
    gl.clearColor(1.0, 1.0, 1.0, 1.0);
    gl.clearDepth(1.0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LESS);
    gl.depthMask(true);
    gl.disable(gl.BLEND);
    gl.disable(gl.CULL_FACE);

    gl.useProgram(progs.shadow);
    gl.uniformMatrix4fv(gl.getUniformLocation(progs.shadow, 'uLightVP'), false, lightVP);
    for (let i = 0; i < casterList.length; i++) {
      drawMesh(casterList[i]);
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  }

  function readFboBase64(fbo, attachmentIndex) {
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo.fb);
    gl.readBuffer(gl.COLOR_ATTACHMENT0 + (attachmentIndex || 0));
    const buf = new Uint8Array(fbo.w * fbo.h * 4);
    gl.readPixels(0, 0, fbo.w, fbo.h, gl.RGBA, gl.UNSIGNED_BYTE, buf);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    // Chunked base64 encoding for fast browser -> Python transfer
    let bin = '';
    const CHUNK = 32768;
    for (let i = 0; i < buf.length; i += CHUNK) {
      bin += String.fromCharCode.apply(null, buf.subarray(i, Math.min(i + CHUNK, buf.length)));
    }
    return btoa(bin);
  }

  function readFboAlphaMaskBase64(fbo, attachmentIndex) {
    // Returns 1-byte-per-pixel alpha channel only (4x smaller transfer for reference masks!)
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo.fb);
    gl.readBuffer(gl.COLOR_ATTACHMENT0 + (attachmentIndex || 0));
    const rgba = new Uint8Array(fbo.w * fbo.h * 4);
    gl.readPixels(0, 0, fbo.w, fbo.h, gl.RGBA, gl.UNSIGNED_BYTE, rgba);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    const aOnly = new Uint8Array(fbo.w * fbo.h);
    for (let i = 0, j = 3; i < aOnly.length; i++, j += 4) aOnly[i] = rgba[j];
    let bin = '';
    const CHUNK = 32768;
    for (let i = 0; i < aOnly.length; i += CHUNK) {
      bin += String.fromCharCode.apply(null, aOnly.subarray(i, Math.min(i + CHUNK, aOnly.length)));
    }
    return btoa(bin);
  }

  window.__baker = {
    async init() {
      const [specResp, fixedResp, podResp] = await Promise.all([
        fetch('/station_spec.json'),
        fetch('/assets/meshes/fixed_occluder_proxy.glb'),
        fetch('/assets/meshes/cargo_pod_01.glb')
      ]);
      SPEC = await specResp.json();
      const fixedBuf = await fixedResp.arrayBuffer();
      const podBuf   = await podResp.arrayBuffer();

      MESHES.fixedFull = buildFilteredMeshFromGlb(fixedBuf, null);
      MESHES.fixedAft  = buildFilteredMeshFromGlb(fixedBuf, (v) => v < 0.25);
      MESHES.fixedFore = buildFilteredMeshFromGlb(fixedBuf, (v) => v >= 0.25);
      MESHES.cargoPod  = buildFilteredMeshFromGlb(podBuf, null);

      return {
        ok: true,
        tris: {
          fixedFull: MESHES.fixedFull.indexCount / 3,
          fixedAft:  MESHES.fixedAft.indexCount / 3,
          fixedFore: MESHES.fixedFore.indexCount / 3,
          cargoPod:  MESHES.cargoPod.indexCount / 3
        }
      };
    },

    bakeStyleEPlate(opts) {
      const M = window.H1StationMath;
      const camDef = SPEC.cameras[opts.cameraId];
      const camPack = M.computeCameraProjectionMatrix(camDef, W / H, SPEC);
      const light = getLighting(opts.lightPreset);

      const targetMesh = MESHES[opts.meshKey];
      const depthOcclMesh = opts.depthOccluderKey ? MESHES[opts.depthOccluderKey] : null;
      const shadowCasters = (opts.shadowCasterKeys || ['fixedFull']).map((k) => MESHES[k]);

      // Screen-space pixel offset (top-down PNG convention: +dx right, -dy up -> WebGL ndc +dy is up!)
      const ndcOffX = (opts.offsetPxX || 0) * 2.0 / W;
      const ndcOffY = -(opts.offsetPxY || 0) * 2.0 / H;

      // Pass 1: 2048x2048 Hardware Shadow Map
      const lightVP = makeOrthoLightVP(light.sunDirWorld, [0.0, 10.0, -15.0], 235.0, 260.0);
      renderShadowMap(fbos.sunShadow, lightVP, shadowCasters);

      // Pass 2: 4x MSAA Base Architectural Shading
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbos.msaaBase.fb);
      gl.viewport(0, 0, W, H);
      gl.clearColor(0.0, 0.0, 0.0, 0.0);
      gl.clearDepth(1.0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);
      gl.depthMask(true);
      gl.disable(gl.BLEND);
      gl.disable(gl.CULL_FACE);

      if (depthOcclMesh) {
        gl.colorMask(false, false, false, false);
        gl.depthFunc(gl.LESS);
        gl.useProgram(progs.depthOnly);
        gl.uniformMatrix4fv(gl.getUniformLocation(progs.depthOnly, 'uViewProj'), false, camPack.viewProj);
        drawMesh(depthOcclMesh);
        gl.colorMask(true, true, true, true);
      }

      gl.depthFunc(gl.LEQUAL);
      gl.useProgram(progs.baseShade);
      const pB = progs.baseShade;
      gl.uniformMatrix4fv(gl.getUniformLocation(pB, 'uViewProj'), false, camPack.viewProj);
      gl.uniformMatrix4fv(gl.getUniformLocation(pB, 'uView'), false, camPack.view);
      gl.uniform2f(gl.getUniformLocation(pB, 'uNdcOffset'), ndcOffX, ndcOffY);
      bindTex(0, fbos.sunShadow.texs[0], pB, 'uShadowMap');
      gl.uniformMatrix4fv(gl.getUniformLocation(pB, 'uLightVP'), false, lightVP);
      gl.uniform3fv(gl.getUniformLocation(pB, 'uCamPos'), camPack.basis.eye);
      gl.uniform3fv(gl.getUniformLocation(pB, 'uSunDirWorld'), light.sunDirWorld);
      gl.uniform3fv(gl.getUniformLocation(pB, 'uSunColor'), light.sunColor);
      gl.uniform1f(gl.getUniformLocation(pB, 'uSunIntensity'), light.sunIntensity);
      gl.uniform3fv(gl.getUniformLocation(pB, 'uPlanetShineDirWorld'), light.planetShineDirWorld);
      gl.uniform3fv(gl.getUniformLocation(pB, 'uPlanetShineColor'), light.planetShineColor);
      gl.uniform1f(gl.getUniformLocation(pB, 'uPlanetShineIntensity'), light.planetShineIntensity);
      gl.uniform3fv(gl.getUniformLocation(pB, 'uAmbientSpaceRgb'), light.ambientSpaceRgb);
      gl.uniform1i(gl.getUniformLocation(pB, 'uMode'), opts.unfixedFlat ? 1 : 0);
      drawMesh(targetMesh);

      // Blit 4x MSAA -> baseResolve
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, fbos.msaaBase.fb);
      gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, fbos.baseResolve.fb);
      gl.blitFramebuffer(0, 0, W, H, 0, 0, W, H, gl.COLOR_BUFFER_BIT, gl.NEAREST);
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, null);
      gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, null);

      // Pass 3: 1x MRT Geometry Buffer (also serves as exact 1x reference mask!)
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbos.gbuf.fb);
      gl.viewport(0, 0, W, H);
      gl.clearColor(0.0, 0.0, 0.0, 0.0);
      gl.clearDepth(1.0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);
      gl.depthMask(true);

      if (depthOcclMesh) {
        gl.colorMask(false, false, false, false);
        gl.depthFunc(gl.LESS);
        gl.useProgram(progs.depthOnly);
        gl.uniformMatrix4fv(gl.getUniformLocation(progs.depthOnly, 'uViewProj'), false, camPack.viewProj);
        drawMesh(depthOcclMesh);
        gl.colorMask(true, true, true, true);
      }

      gl.depthFunc(gl.LEQUAL);
      gl.useProgram(progs.gbuf);
      const pG = progs.gbuf;
      gl.uniformMatrix4fv(gl.getUniformLocation(pG, 'uViewProj'), false, camPack.viewProj);
      gl.uniformMatrix4fv(gl.getUniformLocation(pG, 'uView'), false, camPack.view);
      gl.uniform2f(gl.getUniformLocation(pG, 'uNdcOffset'), ndcOffX, ndcOffY);
      bindTex(0, fbos.sunShadow.texs[0], pG, 'uShadowMap');
      gl.uniformMatrix4fv(gl.getUniformLocation(pG, 'uLightVP'), false, lightVP);
      gl.uniform3fv(gl.getUniformLocation(pG, 'uSunDirWorld'), light.sunDirWorld);
      drawMesh(targetMesh);

      // If unfixed flat 2D sticker mode: output directly (unpremultiplied straight alpha) without Style E oil integration!
      if (opts.unfixedFlat) {
        // Unpremultiply cleanly onto finalOut so PNG is strict straight-alpha RGBA
        gl.bindFramebuffer(gl.FRAMEBUFFER, fbos.finalOut.fb);
        gl.viewport(0, 0, W, H);
        gl.disable(gl.DEPTH_TEST);
        gl.useProgram(progs.combineSeed);
        // Wait: for unfixed flat sticker, we don't want SSAO or oil integration — just read baseResolve and unpremultiply in Python!
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
        return {
          rgbaB64: readFboBase64(fbos.baseResolve, 0),
          refMaskB64: readFboAlphaMaskBase64(fbos.gbuf, 2),
          premultiplied: true
        };
      }

      // Pass 4: Dual-Radius 3D Hemispherical SSAO + Geometric Curvature
      gl.disable(gl.DEPTH_TEST);
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbos.ssaoCurv.fb);
      gl.viewport(0, 0, W, H);
      gl.useProgram(progs.ssaoCurv);
      const pS = progs.ssaoCurv;
      bindTex(0, fbos.gbuf.texs[0], pS, 'uPosDepthTex');
      bindTex(1, fbos.gbuf.texs[1], pS, 'uNormPartTex');
      bindTex(2, fbos.gbuf.texs[2], pS, 'uMetaTex');
      gl.uniform2f(gl.getUniformLocation(pS, 'uTexel'), 1.0 / W, 1.0 / H);
      drawQuad();

      // Pass 5: Combine Base + SSAO + Crevice Wash -> bleedA
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbos.bleedA.fb);
      gl.viewport(0, 0, W, H);
      gl.useProgram(progs.combineSeed);
      const pC = progs.combineSeed;
      bindTex(0, fbos.baseResolve.texs[0], pC, 'uBaseMsaaTex');
      bindTex(1, fbos.ssaoCurv.texs[0],    pC, 'uSsaoCurvTex');
      bindTex(2, fbos.gbuf.texs[0],        pC, 'uPosDepthTex');
      bindTex(3, fbos.gbuf.texs[2],        pC, 'uMetaTex');
      gl.uniform2f(gl.getUniformLocation(pC, 'uTexel'), 1.0 / W, 1.0 / H);
      drawQuad();

      // Pass 6: 4-Stage Outward Edge Bleed (1, 2, 4, 8 -> 15px clean dilation)
      gl.useProgram(progs.bleed);
      const pBl = progs.bleed;
      gl.uniform2f(gl.getUniformLocation(pBl, 'uTexel'), 1.0 / W, 1.0 / H);
      const steps = [1.0, 2.0, 4.0, 8.0];
      let srcBleed = fbos.bleedA;
      let dstBleed = fbos.bleedB;
      for (let i = 0; i < steps.length; i++) {
        gl.bindFramebuffer(gl.FRAMEBUFFER, dstBleed.fb);
        gl.viewport(0, 0, W, H);
        bindTex(0, srcBleed.texs[0], pBl, 'uColorTex');
        bindTex(1, srcBleed.texs[1], pBl, 'uAuxTex');
        gl.uniform1f(gl.getUniformLocation(pBl, 'uStepPx'), steps[i]);
        drawQuad();
        const tmp = srcBleed; srcBleed = dstBleed; dstBleed = tmp;
      }

      // Pass 7: Distance-Adaptive Structure Tensor
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbos.tensor.fb);
      gl.viewport(0, 0, W, H);
      gl.useProgram(progs.tensor);
      const pT = progs.tensor;
      bindTex(0, srcBleed.texs[0], pT, 'uBledColorTex');
      bindTex(1, srcBleed.texs[1], pT, 'uBledAuxTex');
      gl.uniform2f(gl.getUniformLocation(pT, 'uTexel'), 1.0 / W, 1.0 / H);
      drawQuad();

      // Pass 8: Depth-Adaptive 8-Sector Anisotropic Kuwahara Oil Coalescence
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbos.kuw.fb);
      gl.viewport(0, 0, W, H);
      gl.useProgram(progs.kuwahara);
      const pK = progs.kuwahara;
      bindTex(0, srcBleed.texs[0],         pK, 'uBledColorTex');
      bindTex(1, srcBleed.texs[1],         pK, 'uBledAuxTex');
      bindTex(2, fbos.tensor.texs[0],      pK, 'uTensorTex');
      bindTex(3, fbos.baseResolve.texs[0], pK, 'uBaseMsaaTex');
      gl.uniform2f(gl.getUniformLocation(pK, 'uTexel'), 1.0 / W, 1.0 / H);
      drawQuad();

      // Pass 9: Classical Impasto Oil Brushwork + Linen Canvas + Exact 4x MSAA Straight Alpha
      const sunView = M.worldDirToCameraView(light.sunDirWorld, camPack.basis);
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbos.finalOut.fb);
      gl.viewport(0, 0, W, H);
      gl.useProgram(progs.oilImpasto);
      const pO = progs.oilImpasto;
      bindTex(0, fbos.kuw.texs[0],         pO, 'uKuwTex');
      bindTex(1, srcBleed.texs[1],         pO, 'uBledAuxTex');
      bindTex(2, fbos.tensor.texs[0],      pO, 'uTensorTex');
      bindTex(3, fbos.baseResolve.texs[0], pO, 'uBaseMsaaTex');
      gl.uniform2f(gl.getUniformLocation(pO, 'uTexel'), 1.0 / W, 1.0 / H);
      gl.uniform2f(gl.getUniformLocation(pO, 'uResolution'), W, H);
      gl.uniform2f(gl.getUniformLocation(pO, 'uSunDirScreen'), sunView[0], sunView[1]);
      drawQuad();
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);

      return {
        rgbaB64: readFboBase64(fbos.finalOut, 0),
        refMaskB64: readFboAlphaMaskBase64(fbos.gbuf, 2),
        premultiplied: false
      };
    },

    bakeCargoContactShadow() {
      const M = window.H1StationMath;
      const camDef = SPEC.cameras.camera_A;
      const camPack = M.computeCameraProjectionMatrix(camDef, W / H, SPEC);
      const light = getLighting('sun_default');

      // 1. Render cargo_pod_01 shadow map from planet_shine_dir_world (homeworld bounce below!)
      const planetVP = makeOrthoLightVP(light.planetShineDirWorld, [-32.0, -18.0, 88.0], 78.0, 120.0);
      renderShadowMap(fbos.planetShadow, planetVP, [MESHES.cargoPod]);

      // 2. Render fixedFore 4x MSAA coverage mask & 1x MRT G-buffer
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbos.msaaBase.fb);
      gl.viewport(0, 0, W, H);
      gl.clearColor(0.0, 0.0, 0.0, 0.0);
      gl.clearDepth(1.0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LESS);
      gl.depthMask(true);
      gl.disable(gl.BLEND);
      gl.useProgram(progs.baseShade);
      gl.uniformMatrix4fv(gl.getUniformLocation(progs.baseShade, 'uViewProj'), false, camPack.viewProj);
      gl.uniformMatrix4fv(gl.getUniformLocation(progs.baseShade, 'uView'), false, camPack.view);
      gl.uniform2f(gl.getUniformLocation(progs.baseShade, 'uNdcOffset'), 0.0, 0.0);
      gl.uniform1i(gl.getUniformLocation(progs.baseShade, 'uMode'), 2);
      drawMesh(MESHES.fixedFore);

      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, fbos.msaaBase.fb);
      gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, fbos.baseResolve.fb);
      gl.blitFramebuffer(0, 0, W, H, 0, 0, W, H, gl.COLOR_BUFFER_BIT, gl.NEAREST);
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, null);
      gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, null);

      gl.bindFramebuffer(gl.FRAMEBUFFER, fbos.gbuf.fb);
      gl.viewport(0, 0, W, H);
      gl.clearColor(0.0, 0.0, 0.0, 0.0);
      gl.clearDepth(1.0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LESS);
      gl.depthMask(true);
      gl.useProgram(progs.gbuf);
      gl.uniformMatrix4fv(gl.getUniformLocation(progs.gbuf, 'uViewProj'), false, camPack.viewProj);
      gl.uniformMatrix4fv(gl.getUniformLocation(progs.gbuf, 'uView'), false, camPack.view);
      gl.uniform2f(gl.getUniformLocation(progs.gbuf, 'uNdcOffset'), 0.0, 0.0);
      gl.uniformMatrix4fv(gl.getUniformLocation(progs.gbuf, 'uLightVP'), false, planetVP);
      gl.uniform3fv(gl.getUniformLocation(progs.gbuf, 'uSunDirWorld'), light.sunDirWorld);
      drawMesh(MESHES.fixedFore);

      // 3. Evaluate 3D Contact AO + Planet-Shine Shadow onto fore hub
      gl.disable(gl.DEPTH_TEST);
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbos.finalOut.fb);
      gl.viewport(0, 0, W, H);
      gl.useProgram(progs.cargoShadow);
      const pSh = progs.cargoShadow;
      bindTex(0, fbos.gbuf.texs[0],         pSh, 'uForePosDepthTex');
      bindTex(1, fbos.gbuf.texs[1],         pSh, 'uForeNormPartTex');
      bindTex(2, fbos.gbuf.texs[2],         pSh, 'uForeMetaTex');
      bindTex(3, fbos.baseResolve.texs[0],  pSh, 'uForeMsaaTex');
      bindTex(4, fbos.planetShadow.texs[0], pSh, 'uPodPlanetShadowMap');
      gl.uniformMatrix4fv(gl.getUniformLocation(pSh, 'uPodPlanetVP'), false, planetVP);
      gl.uniform2f(gl.getUniformLocation(pSh, 'uResolution'), W, H);
      gl.uniform3fv(gl.getUniformLocation(pSh, 'uPlanetShineDirWorld'), light.planetShineDirWorld);
      drawQuad();
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      for (let u = 0; u < 6; u++) {
        gl.activeTexture(gl.TEXTURE0 + u);
        gl.bindTexture(gl.TEXTURE_2D, null);
      }

      return {
        rgbaB64: readFboBase64(fbos.finalOut, 0),
        refMaskB64: readFboAlphaMaskBase64(fbos.gbuf, 2)
      };
    },

    renderReferenceMask(cameraId, meshKey, depthOccluderKey) {
      const M = window.H1StationMath;
      const camDef = SPEC.cameras[cameraId];
      const camPack = M.computeCameraProjectionMatrix(camDef, W / H, SPEC);
      for (let u = 0; u < 6; u++) {
        gl.activeTexture(gl.TEXTURE0 + u);
        gl.bindTexture(gl.TEXTURE_2D, null);
      }
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbos.gbuf.fb);
      gl.viewport(0, 0, W, H);
      gl.clearColor(0.0, 0.0, 0.0, 0.0);
      gl.clearDepth(1.0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);
      gl.depthMask(true);
      gl.disable(gl.BLEND);
      if (depthOccluderKey) {
        gl.colorMask(false, false, false, false);
        gl.depthFunc(gl.LESS);
        gl.useProgram(progs.depthOnly);
        gl.uniformMatrix4fv(gl.getUniformLocation(progs.depthOnly, 'uViewProj'), false, camPack.viewProj);
        drawMesh(MESHES[depthOccluderKey]);
        gl.colorMask(true, true, true, true);
      }
      gl.depthFunc(gl.LEQUAL);
      gl.useProgram(progs.gbuf);
      bindTex(0, fbos.sunShadow.texs[0], progs.gbuf, 'uShadowMap');
      gl.uniformMatrix4fv(gl.getUniformLocation(progs.gbuf, 'uLightVP'), false, M.mat4Identity());
      gl.uniformMatrix4fv(gl.getUniformLocation(progs.gbuf, 'uViewProj'), false, camPack.viewProj);
      gl.uniformMatrix4fv(gl.getUniformLocation(progs.gbuf, 'uView'), false, camPack.view);
      gl.uniform2f(gl.getUniformLocation(progs.gbuf, 'uNdcOffset'), 0.0, 0.0);
      gl.uniform3fv(gl.getUniformLocation(progs.gbuf, 'uSunDirWorld'), [0, 1, 0]);
      drawMesh(MESHES[meshKey]);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      return readFboAlphaMaskBase64(fbos.gbuf, 2);
    }
  };
})();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Local Transient HTTP Server Serving exp_orbit_station_h1/ + /__baker.html
# ---------------------------------------------------------------------------
class BakerHTTPHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/__baker.html" or self.path.startswith("/__baker.html?"):
            body = BAKER_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return  # Keep console clean


class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


# ---------------------------------------------------------------------------
# Image Decode, Compositing, Silhouette IoU & Repaint Diff Helpers
# ---------------------------------------------------------------------------
def decode_gl_rgba(b64: str, premultiplied: bool = False) -> np.ndarray:
    """Decode bottom-up WebGL RGBA8 readPixels -> standard top-down straight-alpha uint8 (H, W, 4)."""
    raw = np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape((HEIGHT, WIDTH, 4))
    arr = raw[::-1].copy()  # Flip Y -> top-down PNG convention
    if premultiplied:
        a = arr[:, :, 3].astype(np.float32) / 255.0
        rgb = arr[:, :, :3].astype(np.float32)
        mask = a > 0.004
        out_rgb = np.zeros_like(rgb)
        out_rgb[mask] = np.clip(rgb[mask] / a[mask, None], 0.0, 255.0)
        arr[:, :, :3] = np.round(out_rgb).astype(np.uint8)
    # Guarantee strictly zero RGB where alpha == 0
    zero_a = arr[:, :, 3] == 0
    arr[zero_a, :3] = 0
    return arr


def decode_gl_mask(b64: str) -> np.ndarray:
    """Decode bottom-up 1-channel mask -> top-down boolean mask (H, W)."""
    raw = np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape((HEIGHT, WIDTH))
    return raw[::-1] > 127


def composite_over_straight(fg: np.ndarray, bg: np.ndarray) -> np.ndarray:
    """Exact straight-alpha Porter-Duff OVER matching h1_renderer.js COMPOSITE_FRAG."""
    fa = fg[:, :, 3:4].astype(np.float32) / 255.0
    ba = bg[:, :, 3:4].astype(np.float32) / 255.0
    fr = fg[:, :, :3].astype(np.float32) / 255.0
    br = bg[:, :, :3].astype(np.float32) / 255.0
    out_a = fa + ba * (1.0 - fa)
    safe_a = np.maximum(out_a, 1e-5)
    out_r = np.where(out_a > 1e-4, (fr * fa + br * ba * (1.0 - fa)) / safe_a, 0.0)
    out = np.zeros((HEIGHT, WIDTH, 4), dtype=np.uint8)
    out[:, :, :3] = np.round(np.clip(out_r, 0.0, 1.0) * 255.0).astype(np.uint8)
    out[:, :, 3] = np.round(np.clip(out_a[:, :, 0], 0.0, 1.0) * 255.0).astype(np.uint8)
    return out


def apply_cargo_shadow_to_fore(fore: np.ndarray, shad: np.ndarray) -> np.ndarray:
    """Exact match to h1_renderer.js COMPOSITE_FRAG lines 1081-1085."""
    fr = fore[:, :, :3].astype(np.float32) / 255.0
    fa = fore[:, :, 3:4].astype(np.float32) / 255.0
    sr = shad[:, :, :3].astype(np.float32) / 255.0
    sa = shad[:, :, 3:4].astype(np.float32) / 255.0
    shad_mask = np.clip(sa * fa * 0.88, 0.0, 0.88)
    tint = np.array([0.20, 0.24, 0.30], dtype=np.float32)[None, None, :] * 0.65 + sr * 0.35
    out_r = fr * (1.0 - shad_mask) + (fr * tint) * shad_mask
    out = fore.copy()
    out[:, :, :3] = np.round(np.clip(out_r, 0.0, 1.0) * 255.0).astype(np.uint8)
    return out


def dilate_bool_1px(mask: np.ndarray) -> np.ndarray:
    """1-pixel 8-connected dilation for checking zero planet background outside 1px MSAA edge."""
    padded = np.pad(mask, 1, mode="constant", constant_values=False)
    out = np.zeros_like(mask)
    for dy in range(3):
        for dx in range(3):
            out |= padded[dy : dy + HEIGHT, dx : dx + WIDTH]
    return out


def compute_iou(mask_a: np.ndarray, mask_b: np.ndarray) -> float:
    inter = int(np.logical_and(mask_a, mask_b).sum())
    union = int(np.logical_or(mask_a, mask_b).sum())
    return float(inter / union) if union > 0 else 1.0


def analyze_plate(
    name: str,
    rgba: np.ndarray,
    ref_mask: np.ndarray,
    file_path: Path,
    is_shadow: bool = False,
) -> Dict:
    alpha = rgba[:, :, 3]
    plate_bin = alpha > 127
    nonzero_mask = alpha > 0
    ref_dilated_2px = dilate_bool_1px(dilate_bool_1px(ref_mask))
    outside_bg_px = int(np.logical_and(nonzero_mask, ~ref_dilated_2px).sum())

    iou = compute_iou(plate_bin, ref_mask) if not is_shadow else None
    ys, xs = np.nonzero(nonzero_mask)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if len(xs) > 0 else [0, 0, 0, 0]

    rgb_in = rgba[nonzero_mask, :3].astype(np.float32) / 255.0
    if len(rgb_in) > 0:
        mean_rgb = [round(float(x), 4) for x in rgb_in.mean(axis=0)]
        lum = 0.299 * rgb_in[:, 0] + 0.587 * rgb_in[:, 1] + 0.114 * rgb_in[:, 2]
        luma_stats = [round(float(x), 4) for x in np.percentile(lum, [10, 50, 95])]
    else:
        mean_rgb = [0.0, 0.0, 0.0]
        luma_stats = [0.0, 0.0, 0.0]

    entry = {
        "file": name,
        "width": int(rgba.shape[1]),
        "height": int(rgba.shape[0]),
        "bytes": int(file_path.stat().st_size),
        "nonzero_alpha_px": int(nonzero_mask.sum()),
        "opaque_px": int(plate_bin.sum()),
        "reference_proxy_px": int(ref_mask.sum()),
        "bbox_xyxy": bbox,
        "outside_2px_fringe_px": outside_bg_px,
        "zero_planet_bg_verified": outside_bg_px == 0,
        "mean_rgb_inside": mean_rgb,
        "luma_p10_p50_p95": luma_stats,
    }
    if iou is not None:
        entry["silhouette_iou"] = round(iou, 6)
    else:
        max_a = float(alpha.max()) / 255.0
        entry["max_shadow_alpha"] = round(max_a, 4)
        entry["strictly_inside_fore_hub"] = outside_bg_px == 0
    return entry


def build_repaint_diff_mask(
    base_rgba: np.ndarray,
    new_rgba: np.ndarray,
    color_thresh: float,
    alpha_thresh: float,
    accent_rgb_lo: Tuple[float, float, float],
    accent_rgb_hi: Tuple[float, float, float],
    ghost_base: bool = False,
) -> Tuple[np.ndarray, Dict]:
    """
    Generate a clean 1920x1080 diagnostic repaint-coverage visualization PNG + exact metrics.
    - Deep space outside union silhouette: dark slate #090e18
    - Unchanged fixed station pixels: muted slate-blue #2c384b
    - Repainted pixels: luminous heatmap from accent_rgb_lo -> accent_rgb_hi scaled by delta magnitude
    """
    ba = base_rgba[:, :, 3].astype(np.float32) / 255.0
    na = new_rgba[:, :, 3].astype(np.float32) / 255.0
    br = base_rgba[:, :, :3].astype(np.float32) / 255.0
    nr = new_rgba[:, :, :3].astype(np.float32) / 255.0

    # Compare premultiplied appearance so silhouette moves & lighting flips are both accurately captured
    bp = br * ba[:, :, None]
    np_ = nr * na[:, :, None]
    delta_rgb = np.linalg.norm(np_ - bp, axis=2) / np.sqrt(3.0)
    delta_a = np.abs(na - ba)

    base_mask = ba > 0.05
    new_mask = na > 0.05
    union_mask = base_mask | new_mask

    repainted = union_mask & ((delta_rgb > color_thresh) | (delta_a > alpha_thresh))
    unchanged = union_mask & (~repainted)

    # Visualization image (1920x1080 RGBA)
    vis = np.zeros((HEIGHT, WIDTH, 4), dtype=np.uint8)
    vis[:, :, 0] = 9
    vis[:, :, 1] = 14
    vis[:, :, 2] = 24
    vis[:, :, 3] = 255

    # Unchanged station pixels in cool muted slate so station silhouette reads clearly
    vis[unchanged, 0] = 46
    vis[unchanged, 1] = 58
    vis[unchanged, 2] = 78

    # Repainted pixels in vivid intensity-mapped highlight
    intensity = np.clip((delta_rgb - color_thresh) / 0.38 + delta_a * 0.65, 0.18, 1.0)
    lo = np.array(accent_rgb_lo, dtype=np.float32)
    hi = np.array(accent_rgb_hi, dtype=np.float32)
    heat = lo[None, None, :] * (1.0 - intensity[:, :, None]) + hi[None, None, :] * intensity[:, :, None]

    if ghost_base:
        # Show vacated Camera A silhouette as muted blue-indigo ghost; highlight Camera B target repaint vividly!
        old_only = base_mask & (~new_mask)
        vis[old_only, 0] = 38
        vis[old_only, 1] = 52
        vis[old_only, 2] = 82
        rep_vis = repainted & new_mask
    else:
        rep_vis = repainted

    vis[rep_vis, :3] = np.round(np.clip(heat[rep_vis], 0.0, 1.0) * 255.0).astype(np.uint8)

    # Crisp 1px bright outline around repainted region for clean readability
    rep_inner = ~dilate_bool_1px(~rep_vis)
    rep_outline = rep_vis & (~rep_inner)
    vis[rep_outline, :3] = np.minimum(255, vis[rep_outline, :3].astype(np.int32) + 45).astype(np.uint8)

    union_px = int(union_mask.sum())
    base_px = int(base_mask.sum())
    new_px = int(new_mask.sum())
    rep_px = int(repainted.sum())
    rep_in_new_px = int((repainted & new_mask).sum())
    pct_union = (100.0 * rep_px / union_px) if union_px > 0 else 0.0
    pct_new = (100.0 * rep_in_new_px / new_px) if new_px > 0 else 0.0
    pct_base = (100.0 * rep_px / base_px) if base_px > 0 else 0.0

    metrics = {
        "repainted_px": rep_px,
        "repainted_in_target_silhouette_px": rep_in_new_px,
        "base_station_px": base_px,
        "target_station_px": new_px,
        "union_station_px": union_px,
        "repaint_coverage_pct_of_union": round(pct_union, 2),
        "repaint_coverage_pct_of_target": round(pct_new, 2),
        "repaint_coverage_pct_of_base": round(pct_base, 2),
        "mean_delta_rgb_on_repainted": round(float(delta_rgb[repainted].mean()), 4) if rep_px > 0 else 0.0,
        "color_threshold": color_thresh,
        "alpha_threshold": alpha_thresh,
    }
    return vis, metrics


def save_png(arr: np.ndarray, path: Path) -> None:
    Image.fromarray(arr, mode="RGBA").save(path, format="PNG", optimize=True)


# ---------------------------------------------------------------------------
# Main Baker Orchestration
# ---------------------------------------------------------------------------
def main() -> None:
    t_start = time.perf_counter()
    tools_dir = Path(__file__).resolve().parent
    exp_dir = tools_dir.parent
    out_dir = exp_dir / "assets" / "plates"
    out_dir.mkdir(parents=True, exist_ok=True)

    handler = functools.partial(BakerHTTPHandler, directory=str(exp_dir))
    server = ThreadedHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    srv_thread = threading.Thread(target=server.serve_forever, daemon=True)
    srv_thread.start()

    plates_rgba: Dict[str, np.ndarray] = {}
    ref_masks: Dict[str, np.ndarray] = {}
    plate_metrics: Dict[str, Dict] = {}

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=[
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                    "--enable-unsafe-swiftshader",
                    "--disable-gpu-sandbox",
                ],
            )
            page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
            page.on("pageerror", lambda err: print(f"[PAGEERROR] {err}"))
            page.on("console", lambda msg: print(f"[CONSOLE {msg.type}] {msg.text}") if msg.type == "error" else None)

            page.goto(f"http://127.0.0.1:{port}/__baker.html", wait_until="load")
            init_res = page.evaluate("() => window.__baker.init()")
            print(f"[INIT] WebGL2 Style E Baker ready: {init_res}")

            # 1..8: Bake all 8 painted station & cargo pod plates
            jobs = [
                ("plate_camA_fixed_aft.png",          dict(cameraId="camera_A", lightPreset="sun_default",        meshKey="fixedAft",  shadowCasterKeys=["fixedFull"])),
                ("plate_camA_fixed_fore.png",         dict(cameraId="camera_A", lightPreset="sun_default",        meshKey="fixedFore", shadowCasterKeys=["fixedFull"])),
                ("plate_camB_fixed_aft.png",          dict(cameraId="camera_B", lightPreset="sun_default",        meshKey="fixedAft",  shadowCasterKeys=["fixedFull"])),
                ("plate_camB_fixed_fore.png",         dict(cameraId="camera_B", lightPreset="sun_default",        meshKey="fixedFore", shadowCasterKeys=["fixedFull"])),
                ("plate_camA_relight_fixed_aft.png",  dict(cameraId="camera_A", lightPreset="sun_relight_stress", meshKey="fixedAft",  shadowCasterKeys=["fixedFull"])),
                ("plate_camA_relight_fixed_fore.png", dict(cameraId="camera_A", lightPreset="sun_relight_stress", meshKey="fixedFore", shadowCasterKeys=["fixedFull"])),
                ("plate_camA_cargo_pod_unfixed.png",  dict(cameraId="camera_A", lightPreset="sun_default",        meshKey="cargoPod",  shadowCasterKeys=["fixedFull"], unfixedFlat=True, offsetPxX=4.0, offsetPxY=-3.0)),
                ("plate_camA_cargo_pod_fixed.png",    dict(cameraId="camera_A", lightPreset="sun_default",        meshKey="cargoPod",  depthOccluderKey="fixedFull", shadowCasterKeys=["fixedFull", "cargoPod"])),
            ]

            for fname, opts in jobs:
                t0 = time.perf_counter()
                res = page.evaluate("(o) => window.__baker.bakeStyleEPlate(o)", opts)
                rgba = decode_gl_rgba(res["rgbaB64"], premultiplied=bool(res.get("premultiplied")))
                ref_m = decode_gl_mask(res["refMaskB64"])
                out_path = out_dir / fname
                save_png(rgba, out_path)
                plates_rgba[fname] = rgba
                ref_masks[fname] = ref_m
                dt = time.perf_counter() - t0

                # For cargo_pod_unfixed, compare IoU against the TRUE un-offset depth-tested cargo_pod_01 silhouette!
                if fname == "plate_camA_cargo_pod_unfixed.png":
                    true_pod_mask_b64 = page.evaluate("() => window.__baker.renderReferenceMask('camera_A', 'cargoPod', 'fixedFull')")
                    true_pod_mask = decode_gl_mask(true_pod_mask_b64)
                    m = analyze_plate(fname, rgba, true_pod_mask, out_path)
                    m["intentional_offset_px"] = [4, -3]
                    m["note"] = "Intentional naive 2D paste (+4px, -3px offset, unclipped flat lighting, zero contact shadow) for Stress Test 1 Unfixed comparison"
                else:
                    m = analyze_plate(fname, rgba, ref_m, out_path)
                plate_metrics[fname] = m
                print(f"[BAKE] {fname:36s} {dt:5.2f}s | IoU={m.get('silhouette_iou', 0):.5f} | px={m['opaque_px']:7d} | bg_err={m['outside_2px_fringe_px']} | {m['bytes']/1024:.1f} KB")

            # 9: Bake cargo contact shadow + planet-shine occlusion mask on fore hub
            t0 = time.perf_counter()
            sres = page.evaluate("() => window.__baker.bakeCargoContactShadow()")
            shad_rgba = decode_gl_rgba(sres["rgbaB64"], premultiplied=False)
            fore_ref_mask = decode_gl_mask(sres["refMaskB64"])
            shad_path = out_dir / "plate_camA_cargo_shadow.png"
            save_png(shad_rgba, shad_path)
            plates_rgba["plate_camA_cargo_shadow.png"] = shad_rgba
            m_sh = analyze_plate("plate_camA_cargo_shadow.png", shad_rgba, fore_ref_mask, shad_path, is_shadow=True)
            plate_metrics["plate_camA_cargo_shadow.png"] = m_sh
            print(f"[BAKE] {'plate_camA_cargo_shadow.png':36s} {time.perf_counter()-t0:5.2f}s | maxA={m_sh['max_shadow_alpha']:.3f} | px={m_sh['nonzero_alpha_px']:7d} | inside_fore={m_sh['strictly_inside_fore_hub']} | {m_sh['bytes']/1024:.1f} KB")

            # Also get exact full fixed_occluder_proxy reference masks in Cam A and Cam B for combined (fore over aft) IoU
            full_camA_ref = decode_gl_mask(page.evaluate("() => window.__baker.renderReferenceMask('camera_A', 'fixedFull', null)"))
            full_camB_ref = decode_gl_mask(page.evaluate("() => window.__baker.renderReferenceMask('camera_B', 'fixedFull', null)"))

            browser.close()
    finally:
        server.shutdown()
        server.server_close()

    # -----------------------------------------------------------------------
    # Combined Fixed-Station Silhouette Alignment Verification (fore OVER aft)
    # -----------------------------------------------------------------------
    comp_camA_default = composite_over_straight(plates_rgba["plate_camA_fixed_fore.png"], plates_rgba["plate_camA_fixed_aft.png"])
    comp_camB_default = composite_over_straight(plates_rgba["plate_camB_fixed_fore.png"], plates_rgba["plate_camB_fixed_aft.png"])
    comp_camA_relight = composite_over_straight(plates_rgba["plate_camA_relight_fixed_fore.png"], plates_rgba["plate_camA_relight_fixed_aft.png"])

    fore_shadowed = apply_cargo_shadow_to_fore(plates_rgba["plate_camA_fixed_fore.png"], plates_rgba["plate_camA_cargo_shadow.png"])
    comp_stress1_base = composite_over_straight(fore_shadowed, plates_rgba["plate_camA_fixed_aft.png"])
    comp_stress1_fixed = composite_over_straight(plates_rgba["plate_camA_cargo_pod_fixed.png"], comp_stress1_base)

    combined_alignment = {
        "camA_default_fore_over_aft": {
            "silhouette_iou": round(compute_iou(comp_camA_default[:, :, 3] > 127, full_camA_ref), 6),
            "combined_opaque_px": int((comp_camA_default[:, :, 3] > 127).sum()),
            "full_proxy_ref_px": int(full_camA_ref.sum()),
        },
        "camB_default_fore_over_aft": {
            "silhouette_iou": round(compute_iou(comp_camB_default[:, :, 3] > 127, full_camB_ref), 6),
            "combined_opaque_px": int((comp_camB_default[:, :, 3] > 127).sum()),
            "full_proxy_ref_px": int(full_camB_ref.sum()),
        },
        "camA_relight_fore_over_aft": {
            "silhouette_iou": round(compute_iou(comp_camA_relight[:, :, 3] > 127, full_camA_ref), 6),
            "combined_opaque_px": int((comp_camA_relight[:, :, 3] > 127).sum()),
            "full_proxy_ref_px": int(full_camA_ref.sum()),
        },
    }

    # -----------------------------------------------------------------------
    # Compute & Save 3 Visual Repaint-Coverage Diff Masks
    # -----------------------------------------------------------------------
    mask_s1, stat_s1 = build_repaint_diff_mask(
        comp_camA_default,
        comp_stress1_fixed,
        color_thresh=0.018,
        alpha_thresh=0.05,
        accent_rgb_lo=(0.86, 0.54, 0.14),
        accent_rgb_hi=(1.00, 0.88, 0.36),
        ghost_base=False,
    )
    save_png(mask_s1, out_dir / "repaint_mask_stress1.png")

    mask_s2, stat_s2 = build_repaint_diff_mask(
        comp_camA_default,
        comp_camB_default,
        color_thresh=0.030,
        alpha_thresh=0.05,
        accent_rgb_lo=(0.82, 0.20, 0.26),
        accent_rgb_hi=(1.00, 0.56, 0.34),
        ghost_base=True,
    )
    save_png(mask_s2, out_dir / "repaint_mask_stress2.png")

    mask_s3, stat_s3 = build_repaint_diff_mask(
        comp_camA_default,
        comp_camA_relight,
        color_thresh=0.045,
        alpha_thresh=0.05,
        accent_rgb_lo=(0.18, 0.62, 0.88),
        accent_rgb_hi=(0.98, 0.76, 0.28),
        ghost_base=False,
    )
    save_png(mask_s3, out_dir / "repaint_mask_stress3.png")

    repaint_coverage = {
        "stress1_cargo_pod_expansion": {
            "mask_file": "repaint_mask_stress1.png",
            **stat_s1,
            "headline_repaint_pct": stat_s1["repaint_coverage_pct_of_union"],
            "summary": "Localized cargo pod patch + port contact AO / planet-bounce shadow on forward hub; rest of fixed station 100% reused.",
        },
        "stress2_camera_b_orbit_20deg": {
            "mask_file": "repaint_mask_stress2.png",
            **stat_s2,
            "headline_repaint_pct": stat_s2["repaint_coverage_pct_of_union"],
            "summary": "Near-total repaint required across entire fixed station silhouette when orbiting camera -20 deg in H1.",
        },
        "stress3_sun_relight_camA": {
            "mask_file": "repaint_mask_stress3.png",
            **stat_s3,
            "headline_repaint_pct": stat_s3["repaint_coverage_pct_of_target"],
            "summary": "Widespread repaint across sunlit/shadow planes, cast shadows, and metallic rim highlights when flipping starlight direction.",
        },
    }

    # Strict QA Assertions (non-unfixed plates must achieve IoU >= 0.99 & zero planet background!)
    qa_checks = {}
    for fname, m in plate_metrics.items():
        if fname == "plate_camA_cargo_pod_unfixed.png":
            qa_checks[fname] = True
            continue
        if "silhouette_iou" in m:
            ok = (m["silhouette_iou"] >= 0.99) and m["zero_planet_bg_verified"]
            qa_checks[fname] = ok
            assert ok, f"QA FAILED for {fname}: IoU={m['silhouette_iou']}, bg_err={m['outside_2px_fringe_px']}"
        else:
            ok = m["strictly_inside_fore_hub"] and m["max_shadow_alpha"] >= 0.50
            qa_checks[fname] = ok
            assert ok, f"QA FAILED for {fname}: {m}"

    for ck, cm in combined_alignment.items():
        assert cm["silhouette_iou"] >= 0.99, f"Combined QA FAILED for {ck}: {cm}"

    elapsed = round(time.perf_counter() - t_start, 2)
    metrics_payload = {
        "schema_version": "1.0.0",
        "experiment_id": "H1_ORBIT_STATION",
        "generator": "tools/build_painted_plates.py",
        "style": "Style E Classical Impasto Oil Painting (calibrated to assets/concept/concept_art_hero.png)",
        "resolution": [WIDTH, HEIGHT],
        "format": "1920x1080 straight-alpha RGBA PNG (top-down, loaded with flipY: true in h1_renderer.js)",
        "elapsed_seconds": elapsed,
        "plates": plate_metrics,
        "combined_alignment": combined_alignment,
        "repaint_coverage": repaint_coverage,
        "all_qa_passed": all(qa_checks.values()),
    }

    metrics_path = out_dir / "plates_metrics.json"
    metrics_path.write_text(json.dumps(metrics_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print("\n=== COMBINED FIXED-STATION SILHOUETTE IoU ===")
    for k, v in combined_alignment.items():
        print(f"  {k:30s}: IoU = {v['silhouette_iou']:.6f}")

    print("\n=== REPAINT COVERAGE SUMMARY ===")
    for k, v in repaint_coverage.items():
        print(f"  {k:30s}: {v['headline_repaint_pct']:6.2f}% (union={v['repaint_coverage_pct_of_union']:.2f}%, target={v['repaint_coverage_pct_of_target']:.2f}%, base={v['repaint_coverage_pct_of_base']:.2f}%)")

    print(f"\n[DONE] Generated 9 plates + 3 diff masks + plates_metrics.json in {elapsed:.2f}s")


if __name__ == "__main__":
    main()
