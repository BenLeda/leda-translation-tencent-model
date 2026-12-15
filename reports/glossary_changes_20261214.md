# 术语库变更说明（2026-12-14）

依据：真实客户来信 / 人工客服回复（最终 407 个会话、2698 条消息）+ 真实入站评测的 37 行术语核对单。原始正文只在本地 `.local/`，本报告只记聚合数。

当前词库：1007 条，其中可用 998 条、停用 9 条；本轮人工新增 25 条。

## 1. 修正“翻译与真实要求不一致”

| 概念 | 原来 | 现在 | 依据 |
|---|---|---|---|
| Lace | 蕾丝网底（唯一写法） | 蕾丝 / 蕾丝网底 | 真实来信 19 处写“蕾丝工艺 / 全蕾丝 / 4×4 蕾丝” |
| Front | 前部（且被飞书“前头”覆盖） | 前额 / 前部；前头只作输入别名 | 真实来信指前额发际线 / 前额密度 |
| Wear | 磨损（任何 wear 都锁成磨损） | 停用；改为 Ready-to-wear=即戴、Wear and tear=磨损 | 真实客户写 ready-to-wear，客服写 wear |
| 蕾丝 / 前头 / 中 / 密 等 8 条飞书单字词 | 与主条目共用英文键，后加载覆盖主条目 | 停用，中文简称并入主条目 aliases | `medium density` 被覆盖成“中”、`front` 成“前头”、`lace` 成“蕾丝” |
| Silk/Mono Top + Realistic Scalp | 斜杠被拆开，任何 silk 都锁整串 | 整串匹配（atomic） | 真实来信 “silk base / silk top” 会被误锁 |

## 2. 对话里有、词库原来没有：已补 25 条

| 中文 | English | 真实出现 |
|---|---|---|
| PU底 / PU基底 | PU base | 评测 ev-0013；客户写 PU base |
| 底网尺寸 | Base size | 客户 7 条 |
| 发帽尺寸 | Cap size | 客户问 cap sizes |
| 手织 | Hand-tied | 客户 3 条（fully hand-tied / hand-tied construction） |
| 无胶 | Glueless | 客户写 glueless ready-to-wear |
| 批发账户 | Wholesale account | 客服模板 81 条 + 客户 5 条 |
| 营业执照 | Business license | 资质审核 72 条 |
| 批发价 | Wholesale price / pricing | 客户 26 条 |
| 价格表 | Price list | 客户 18 条 |
| 产品目录 | Catalog | 客户 20 条 |
| 最小起订量 | Minimum order | 客户 19 条 |
| 生产周期 | Production time | 客户 6 条 |
| 交期 | Lead time | 客户 3 条 |
| 运费 | Shipping cost | 客户 7 条 |
| 定制订单 | Custom order | 客户 4 条 |
| 样品订单 | Sample order | 客户与客服都用 |
| 退换货政策 | Return policy | 客户 2 条 |
| 贴牌 | Private label | 客户 3 条 |
| OEM | OEM | 客户 3 条 |
| 定制包装 | Custom packaging | 客户 4 条 |
| 即戴 | Ready-to-wear | 客户写 ready-to-wear wigs |
| 磨损 | Wear and tear | 停用单字 wear 后保留义项 |
| 发质 | Hair quality | 客户规格表 13 条（Hair quality 一栏） |
| 意大利角蛋白 | Italian keratin | 客户询价 U-tip 3 条（Italian keratin bond） |
| 发帘 | Weft | 客户 8 条（Weft hair extensions / Genius Weft）；原来只有各种长词发帘 |

## 3. 别名（不新增概念，只认真实说法）

- `topper / toppers` → 头顶补发片（客户 9 条）
- `mono base / mono bases` → Mono网底（客户 3 条）
- `pre-plucked / pre-plucked hairlines` → 预拔发际线
- `injected skin` → 注胶仿皮肤
- `i-tip / i tip / i-tips` → I-tip接发（客服写 “I tip and tape”）
- `网底` → Base；`蕾丝` → Lace；`前头` → Front；`特稀 / 稀 / 中 / 密` 只作中文输入别名，不参与英文原文的子串匹配
- `light to medium density / light-to-medium density` → 稀中
- `real hair` → human hair（客户 3 条：“real hair not synthetic”）
- `colour chart` → color chart（客户 4 条，英式拼写）
- `hair extension` → hair extensions（客户 4 条，单数）
- `hair unit / hair units / hair-units` → hairpiece（客户 7 条；不改 `unit=顶` 的量词条目，靠长词优先锁定）
- `u-tip / u tip / u-tips` → U-tip接发（客户 5 条，原词库只有 U-Tip Extensions）
- `flat tip / flat tips` → 扁平接发（客户 2 条）
- `tape-in / tape ins` → 胶贴式接发（客户 2 条；长于已有的 tape in）
- `clip-in toppers` → 夹式头顶补发（客户 2 条，原词库只有单数 clip-in topper）

## 4. 待业务确认（本轮没硬改）

- 单独出现的 `closure`（客户 1 条）：是“蕾丝闭合 / 闭合片”还是具体 4×4、5×5，需按上下文定，暂不建通用条目。
- 单独出现的 `injected`（客户 6 条）：可能指 injected hair 或 injected skin base，已有长词条目覆盖，暂不建通用条目。
- `Burmese curls`（客户 2 条）：中文行业叫法“缅甸卷”待业务确认，暂不建条目。
- `closed lace`（客户 1 条）：出现频次太低，暂不建条目。
- `hair replacement` 现译“毛发替代”、`hair system` 现译“头发系统”：行业口语更常说“补发 / 男士假发”，但改主译法会影响已有评测快照（`ev-0106`、`ev-0144` 等），留待业务拍板后连同评测一起改。
- 新加的西班牙语 / 德语译法（批发账户、营业执照、退换货政策等）是按行业常规写的，建议同事过一眼。

## 5. 与同事修改版的合并状态

**还没拿到同事的修改。** 工作区里两份审阅 Excel（`术语库-12.14.xlsx`、`outputs/.../术语库_运营审阅版.xlsx`）的“业务意见”列都是 0 条，单元格批注也是 0 条。

合并规则已定：以“概念”列为键对齐；他填的“业务意见 / 建议译法”优先，本轮新增条目按同一概念去重；他要求删除的条目在 `glossary_overrides.json` 里停用（不物理删除，可回滚）。文件一到即可出一版合并稿。
