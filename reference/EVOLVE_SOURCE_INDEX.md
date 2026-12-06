# Evolve (`pmotschmann/Evolve`) 完整源码素材库索引

- **源码压缩包位置（持久化）**: `artifacts/file_generation/ttl=63d/intermediate/evolve_source/Evolve-master.zip`（5.74 MB，共 121 个源码与多语言词典文件）
- **结构化解析数据库**: `artifacts/file_generation/ttl=63d/intermediate/evolve_parsed_database.json`（含 64 个原版种族、特质映射、38 个史前演化动作节点及官方简体中文翻译）

## 核心源码模块地图（供后续石器时代至星际时代随时调阅）

1. **`src/races.js` (329 KB)**
   - `genus_def`：21 类生物纲属共性特质（`humanoid`, `carnivore`, `herbivore`, `omnivore`, `reptilian`, `avian`, `insectoid`, `plant`, `fungi`, `aquatic`, `polar`, `sand`, `synthetic` 等）及互斥纲属关系（`oppose`）。
   - `traits`：所有正负种族特质等级与数值曲线。
   - `races`：64 个种族完整定义、母星命名与扇区词库。
   - `biomes` & `planetTraits`：12 种行星生态群系（`grassland`, `oceanic`, `forest`, `desert`, `volcanic`, `tundra`, `savanna`, `swamp`, `ashland`, `taiga` 等）与磁场/臭氧/风暴等行星词缀的真实乘区。
2. **`src/actions.js` (419 KB)**
   - `actions.evolution`：38 个史前演化节点（RNA/DNA -> 细胞膜 -> 细胞器 -> 细胞核 -> 真核 -> 线粒体 -> 有性生殖 -> 吞噬/叶绿体/几丁质 -> 左右对称/节肢/哺乳/卵生 -> 感知）。
   - `actions.city`：石器时代至全球化时代的全部聚落建筑、造价递增系数（Cost Creep）与解锁条件。
3. **`src/tech.js` (498 KB)**
   - 从原始石斧、日晷、农耕、青铜冶炼、铁器、火药、工业化到曲率航行的完整科技树依赖与消耗表。
4. **`src/jobs.js` (45 KB) & `src/civics.js` (106 KB)**
   - 采集者、猎人、农夫、伐木工、采石工、矿工、冶炼工、工匠、学者等人口岗位分配，以及税率、士气（Morale）、政体（Government）与军事劫掠计算公式。
5. **`src/seasons.js` (17 KB) & `src/events.js` (46 KB)**
   - 春夏秋冬四季温湿度与晴雨风雪天气对农耕、狩猎、变温种族（`cold_blooded`）及士气的动态影响，以及随机自然/文明事件。
6. **`strings/strings.zh-CN.json` (821 KB)**
   - 官方简体中文完整词条库，可直接检索任意建筑、科技、特质、星球生态的原版译名与数值占位说明。
