#!/usr/bin/env node
'use strict';

// 将 tools/balance_sim/demo.html 与 js/data/* + js/sim/*（含 evolution.js）精确打包为单文件自包含纯文字试玩 HTML（零代码漂移）
const fs = require('fs');
const path = require('path');

const repoRoot = path.resolve(__dirname, '../..');
const templatePath = path.join(__dirname, 'demo.html');
const outPath = process.argv[2] ? path.resolve(process.argv[2]) : path.join(__dirname, 'demo_standalone.html');

const modules = [
  'js/data/evolution.js',
  'js/data/species.js',
  'js/data/resources.js',
  'js/data/buildings.js',
  'js/data/techs.js',
  'js/data/mechanics.js',
  'js/data/index.js',
  'js/sim/prestige.js',
  'js/sim/formulas.js',
  'js/sim/visibility.js',
  'js/sim/engine.js',
  'js/sim/index.js'
];

const tpl = fs.readFileSync(templatePath, 'utf8');
const startMarker = '<!-- SIM_CORE_SCRIPTS_START -->';
const endMarker = '<!-- SIM_CORE_SCRIPTS_END -->';
const sIdx = tpl.indexOf(startMarker);
const eIdx = tpl.indexOf(endMarker);
if (sIdx < 0 || eIdx < 0 || eIdx <= sIdx) {
  throw new Error('Could not find SIM_CORE_SCRIPTS markers in demo.html');
}

const inlineScripts = modules.map(rel => {
  const code = fs.readFileSync(path.join(repoRoot, rel), 'utf8')
    .replace(/<\/script>/gi, '<\\/script>');
  return `<script data-module="${rel}">\n${code}\n</script>`;
}).join('\n');

const output = tpl.slice(0, sIdx) + inlineScripts + tpl.slice(eIdx + endMarker.length);
fs.writeFileSync(outPath, output, 'utf8');
console.log(`Built standalone V3 demo: ${outPath} (${(Buffer.byteLength(output) / 1024).toFixed(1)} KB)`);
