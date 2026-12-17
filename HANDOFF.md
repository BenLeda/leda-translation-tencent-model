# HANDOFF — 假发客服翻译（腾讯 Hy-MT3 单链路）

更新时间：2026-12-17（沟通翻译改为通用 5.6 自由对话 + 按需调用术语翻译，插件 1.3.5） · 维护人：Ben（GitHub `BenLeda`）

## 0. 三十秒看懂

- 这是一条**中文 → 英/西/德**的客服话术翻译链路：术语占位符硬锁 → 腾讯 Hy-MT3 一次出译文 → 出稿后处理 → 规则 review（不调模型）。
- 线上页面：<https://104.223.73.3.sslip.io/>，接口文档：<https://104.223.73.3.sslip.io/docs>，访问要口令（服务器 `.env` 的 `API_KEYS` / `API_KEY`，**仓库是公开的，口令不进库**）。
- 代码仓库：<https://github.com/BenLeda/leda-translation-tencent-model>，分支 `main`。
- **当前状态：忠实翻译与运营反馈链路正常；沟通翻译 1.3.5 已部署到线上。自动化 `275 passed`；沟通输入由模型结合当前单聊上下文和术语提示自由决定直接回答、追问、分析、给建议、写中文草稿或调用 Hy-MT 翻译，不按关键词分流，也不显示“客户语言”选择器。插件恢复用户灰色气泡和 AI 回复气泡，不再显示“额外提示”。TokenHub 已开按量后付费，`hy-mt3-pro` 已恢复；线上 `/health` 已确认 `communication_ready=true`。线上烟测：“你好啊”（带西语客户上下文）返回自然 `answer`、无译文；“你看历史记录，告诉我咋回”结合上下文给中文建议；“只说翻译”且目标语言不明时自然追问；“帮我回她，说黑色有现货。”由模型调用翻译工具，返回西语译文并命中 2 个术语。尚未配置 WAHA / Evolution 实例，还差 WhatsApp Web 重载 1.3.5 后的实机验收；其余待办见第 7 节。

## 1. 链路与模块

```
中文原文
  → text_protector：命中术语库的词换成占位符（只取主译法）
  → hunyuan_provider：腾讯 Hy-MT3 /v1/chat/completions，带语种规则 prompt
  → post_edit + term_forms：占位符还原、大小写、德语形容词词尾、西语语序、去重
  → review_agent：纯规则检查（术语缺失、实体丢失、否定丢失、加戏），不过则 needs_human
  → 返回译文 + 置信度 + 单条耗时/花费
```

沟通翻译是通用 AI 自由对话：`用户消息 + 当前单聊上下文 + 最近历史/上一版 → communication_agent`。模型自己判断直接回答、追问、分析、给建议、写中文草稿（`status=answer`，不调用 Hy-MT），还是主动调用翻译工具（`status=ready`：待译中文再走上面的 Hy 术语硬锁翻译链路）。不按“告诉我咋回/帮我回她”等关键词分流；`need_sales_input` 仅保留结构化追问兼容。`sales_input` 仅作旧请求字段兼容。原忠实翻译不经过 `communication_agent`。

| 模块 | 作用 |
|---|---|
| `app/translation_service.py` | 主流程编排 |
| `app/glossary_service.py` | 术语概念查询：`find_concepts` 把输入命中的同概念中/英/西/德译法并成一行 |
| `app/communication_agent.py` | 通用对话模型：用户消息 + 上下文 + 术语提示 + 历史 → 自然回答或自行决定调用翻译工具；不按关键词限制行为，不自己翻外语 |
| `app/communication_service.py` | 自然沟通编排：`answer` 不调 Hy；模型调用翻译工具时解析目标语言（上下文/指令），`ready` 复用现有 Hy 术语翻译与 review 链路 |
| `app/assistant_agent.py` | 兼容旧版插件的独立问答接口 `/v1/assistant`；1.3.x 插件不再调用 |
| `app/assistant_service.py` | 兼容 `/v1/assistant` 的编排，保留反编造与讨论规则 |
| `app/text_protector.py` | 术语占位符锁定与还原 |
| `app/hunyuan_provider.py` | 腾讯接口 + 分语种 prompt |
| `app/term_forms.py` | 词性/可变形判断、词头匹配、德语词尾 |
| `app/post_edit.py` | 西语语序、德语复数、重复术语/单位清理 |
| `app/review_agent.py` | 规则 review（零额外成本） |
| `app/whatsapp_context.py` | WAHA / Evolution Webhook 归一化、只读历史拉取、最近单聊上下文 SQLite |
| `app/static/index.html` | C 端页面（口令一次存 localStorage，显示置信度/耗时/花费） |
| `resources/cleaned/glossary.json` + `glossary_overrides.json` | 术语库（982 条 + 1 条人工补充；8 条冲突短条在 overrides 里停用） |
| `app/eval_scoring.py` | 评测打分：区分严格命中、长术语覆盖、人工接受同义说法 |
| `app/feedback_store.py` | SQLite 翻译日志、实发文本、反馈与统计 |
| `extension/` | Chrome / Edge 的 WhatsApp Web 扩展 1.3.5；白灰抽屉，沟通翻译是带用户/助手气泡的通用 AI 对话，不显示客户语言选择器；模型按需调用翻译后显示译文卡；优先 `/v1/whatsapp/context`，失败回退 DOM（安装见 `extension/README.md`） |
| `eval/eval_zh_200.json` | 评测集 200 条（英 70 / 西 65 / 德 65） |
| `eval/eval_communication.json` | 沟通模式回归 20 条：自然问候、历史、口语建议、无目标语言追问、明确出稿/翻译、自动目标语言、改稿、术语、缺信息、投诉、提示注入 |

已废弃、不要再接：阿里云机翻 + gpt 润色那条对照链路（代码还在 `app/aliyun_mt.py`、`app/polish_agent.py`，默认关闭，页面不再并排展示）。
2026-12-15 定稿：**接口不判断语气**——`TranslateRequest` / `CompareRequest` 只收 `text` / `source_language` / `target_language`，`infer_tone` / `_resolve_tone` 不在链路里，prompt 没有 `Tone baseline`；**代码不删**——`polish_agent.py`、`_TONE_RULES`、`infer_tone`、`POLISH_*` 配置全部保留，默认关闭，需要时显式传 tone 即可接回。

## 2. 交付物清单

| 东西 | 位置 |
|---|---|
| 代码 / 部署脚本 / 测试 | 本仓库，`scripts/restart-compare.sh` |
| 术语库 | `resources/cleaned/glossary.json`（来源记录见 `docs/glossary-de-sources.md`、`docs/glossary-de-review.md`） |
| 评测集 | `eval/eval_zh_200.json`（回归）、`eval/eval_inbound_real.json`（256 条真实入站）、`eval/eval_outbound_acceptance.json`（真实出站，采集中） |
| 最新评测（pro） | `reports/eval_zh_20261214_1634.json` |
| 沟通模式回归（v1.3.5） | `eval/eval_communication.json` 已扩为 20 条；最近一次整包真实付费回归报告仍是 v1.3.3 的 `reports/eval_communication_20261217_0054.json`（12/12）；本轮只做自动化与上线烟测，不冒充满分回归 |
| 应急档评测（plus） | `reports/eval_zh_20261214_0107.json` |
| 逐条语法审计 | `reports/grammar_audit_20261213_2120.json` |
| b2bcs author 审计 | `reports/b2bcs_author_audit_20261214.md` / `.json` |
| 词库体检 | `reports/glossary_audit.md` |
| 运营插件 | `extension/`（打包分发时压缩整个文件夹） |
| 反馈数据库 | 服务器 `~/wig-compare/repo/data/feedback.db`（宿主机挂载到容器 `/data`，不入库） |
| PRD v3（飞书） | <https://xx9q58witvw.feishu.cn/wiki/JUMlwQLRgiKGwvks9RPcOFW0nfJ> |
| 术语库原稿（飞书） | <https://xx9q58witvw.feishu.cn/wiki/ICP5wztgYiCVyok7LdpcuLGynAf> |

## 3. 部署与运维

- 服务器：`ubuntu@104.223.73.3`，端口 `50999`（本机 ssh 别名 `wig-compare`）。
- 代码目录：`~/wig-compare/repo`；`.env` 在服务器上单独维护，**不进仓库**。
- 更新线上：

```bash
ssh wig-compare "cd ~/wig-compare/repo && git pull --ff-only && bash scripts/restart-compare.sh"
```

- 端口：`8080` 是本翻译页/接口；`8000` 是旧版 `/v1/translate` 接口服务，互不影响。
- HTTPS（2026-12-14 加）：Caddy 2.6.2 装在宿主机，`/etc/caddy/Caddyfile` 把 `https://104.223.73.3.sslip.io` 反代到 `127.0.0.1:8080`，自动向 Let's Encrypt 申请并续期证书；80/443 已对外。临时域名走 sslip.io，公司自有域名拿到后把 A 记录指到 104.223.73.3，改 Caddyfile 一行即可切换。HTTP 8080/8000 仍然开着，给旧链接用。
- 落库与反馈（2026-12-14 上线）：`/v1/translate`、`/v1/agent/translate`、`/v1/quick`、`/v1/communicate` 写入 SQLite；`POST /v1/sent` 记录扩展实际发出去的文本并标记是否改过；`POST /v1/feedback` 记录 👍/👎、原因和改法；`GET /v1/feedback/stats|items` 查看汇总和明细，只有 `FEEDBACK_ADMIN_CALLERS` 中的账号可读。沟通翻译只有差评时保存 `feedback_diagnostics`（当次要点、定稿、上一版和上下文，约保留 30 天）。
- 扩展（2026-12-17 版本 1.3.5）：`extension/` 是 Chrome/Edge Manifest V3 插件，只注入 `https://web.whatsapp.com/`；WhatsApp 电脑客户端不是浏览器页面，插件不能注入。扩展走 HTTPS 服务，API Key 存本机 `chrome.storage.local`。1.1.0 保留原忠实翻译，新增沟通翻译/继续修改/差评诊断；1.1.1 增加新版消息 DOM 兼容；1.1.2 优先从 `/v1/whatsapp/context` 读取 WAHA / Evolution 上下文；1.2.0–1.2.1 增加默认收边、自动收回、图钉固定，并在沟通内临时拆分「生成回复 / 问 AI」；1.3.0 改为白灰 Codex 式右侧抽屉；1.3.1 取消自动收回与点外部收起，只在面板左侧中间保留「收」把手；1.3.2 加强上一轮语气调整与未变化说明；1.3.3 曾收拢为单一「生成回复」；1.3.4 恢复豆包/Codex 式自然对话，显示用户与 AI 气泡；1.3.5 删除“客户语言”下拉框，改为通用 5.6 自由对话 + 模型自主决定是否调用 Hy-MT 翻译工具，不按关键词限制回复方式。
- `scripts/restart-compare.sh` 会把 `~/wig-compare/repo/data` 以 UID 10001 挂到容器 `/data`，并传 `FEEDBACK_DB_PATH=/data/feedback.db`，重建容器不丢反馈。
- 服务器只有 2 核 4 GiB，别在上面做本地推理。
- 密钥都在 `.env`：`TRANSLATION_API_KEY`（腾讯 TokenHub）、`API_KEY` / `API_KEYS`（页面与接口口令，已配 `ben`、`libra` 两把独立 Key；旧共享 Key 保留作 `default` 过渡）、`FEEDBACK_ADMIN_CALLERS=ben`、`POLISH_API_URL/KEY`（Requesty，润色关闭）、`COMMUNICATION_*`（留空回退 `POLISH_*`，整理模型默认 `azure/gpt-5.6-luna@eastus2`）、`ALIYUN_*`（已停用）。

## 4. 引擎与账单

2026-12-14 状态：**TokenHub 已开按量后付费，`hy-mt3-pro` 已恢复，本地与服务器的 `.env` 都是 `TRANSLATION_MODEL=hy-mt3-pro`**。

| 模型 | 状态 |
|---|---|
| `hy-mt3-pro` | 可用，生产在用 |
| `hy-mt2-pro` | 可用 |
| `hy-mt3-plus` / `hy-mt3-lite` / `hy-mt2-plus` | 可用；pro 额度没开之前用 `hy-mt3-plus` 顶过一轮 |

- 之前报 `HTTP 402 / 401008` 的原因是免费体验额度耗尽（账号累计消耗 70.15K tokens）且未开按量后付费，不是欠费；开了后付费、没换 key、没改代码就通了。
- 价格（元 / 百万 tokens）：Hy-MT3-Pro 输入 0.5、输出 2。折算：70.15K ≈ 6 分钱；线上实测一条 ¥0.00035；1 万条 ≈ 4 元。**成本敏感点不在翻译，在语法审计那条 Requesty `gpt-5.6-luna`。**
- 控制台里 Hy-MT3-Pro 的示例代码把 model 写成 `hy-mt2-pro`，实际 `hy-mt3-pro` 也能直接调，别被示例误导。
- 如果以后页面又报 402：去 TokenHub → 在线推理 → 开启后付费；应急可把 `.env` 的 `TRANSLATION_MODEL` 改成 `hy-mt3-plus` 重启（质量掉一档，见第 5 节）。

## 5. 评测结果（200 条，中 → 英/西/德）

| 指标 | pro | plus（应急档） |
|---|---|---|
| 术语命中 | 100%（204 实例） | 98.5%（204 实例） |
| 实体保留 | 100%（152 实例） | 100%（152 实例） |
| review 通过 | 99.0% | 95.0% |
| 需人工 | 2 条 | 10 条 |
| p50 / p90 | 1354 / 1541 ms | 1296 / 2517 ms |

- 报告：`reports/eval_zh_20261214_1634.json`（pro，口径以此为准）、`reports/eval_zh_20261214_0107.json`（plus 应急档）。
- pro 剩 2 条需人工：`zh2-0173` 西语把“订单”（`Pedido`）翻丢；`zh2-0095` 德语一条术语缺失（“扁平接发掉发”那句）。
- plus 应急档那轮 10 条失败集中在三类：整词被模型吞掉（“真丝顶我们出口200个国家”翻成“Wir exportieren in 200 Länder”，真丝顶消失；`zh2-0127`/`zh2-0149`），术语被改成别的写法（`全蕾丝` → `Voll-Lace`，`zh2-0107`），否定丢失（`zh2-0197`，别拧干）。**这是坚持用 pro 的依据。**
- 语法审计 200 条里 73 条有反馈，其中一部分是需业务拍板的义项而非错误：白发算不算灰发、亚麻棕用不用 Aschbraun、顺发是不是 Remy、超薄发帘是不是 Genius、手绑发帘西语用 anudada。

### 5.1 真实入站集（256 条，en/es/de/fr → zh-CN）

2026-12-14 用旧输出离线重打分（跑批产物只留本地、不入交付库；模型没有重调）。

- 术语严格命中 96.7%，含长术语覆盖 97.7%；实体保留 100%；评测审计通过 90.9%；线上规则 review 放行 94.9%。
- 审计未过 9 条：5 条预期术语（ev-0005/0012 密度、ev-0015 预拔发际线、ev-0018 前额蕾丝、ev-0039 prótesis capilar），4 条规则问题（ev-0019 否定、ev-0023 加承诺、ev-0056 术语、ev-0065 纯链接）。
- 2026-12-16 修正英文否定误报：识别任意 `n't` / `n’t` 缩写（`haven't`、`hasn't`、`didn't`、`wasn't`、`weren't`、`wouldn't`、`couldn't`、`shouldn't` 等），并补齐 `neither / nobody / nowhere / hardly / seldom / barely`；`We haven’t received your payment yet` 不再误报 `negation_lost`。
- **根因补充**：旧口径 83.2% 里很大一部分不是模型错，而是词库被飞书/德语短条目覆盖（`medium density→中`、`front→前头`、`lace→蕾丝`），以及规格串 `Light/Medium to Medium density (110%)` 被斜杠拆出 `Light` 单独当术语。已在 `glossary_overrides.json` 停用冲突短条、中文简称改 `aliases`、规格串加 `atomic`，并补 `PU base → PU底 / PU基底`；`中密` 等易撞词不再参与子串匹配。
- ev-0087 原文是法语，旧导出误标为 `es`，已改为 `fr`；词库没有 fr 列，保留作真实样本。
- 37 行人工工作单保存在本地 `reports/inbound_term_review_20261214.csv`（未入库）：27 条接受同义说法、3 条删错误预期、7 条保留观察（其中 5 条为真实问题）。
- 2026-12-14 用重拉的全量会话把入站集从 99 条扩到 223 条（`ev-0100`–`ev-0223`）：新增 en 95 / es 20 / de 4 / fr 5，62 条带预期术语（125 个实例、70 个不同术语）。脚本 `scripts/extend_inbound_real.py`：同会话 30 分钟内同语言消息合成一轮、`message_id` 对齐去重、邮箱/链接/社媒/电话/订单号/街道地址脱敏，命中姓名/品牌自述的消息直接丢弃（人工抽检另剔除 3 条语音乱码/小镇地址，清单在 `.local/extend_inbound_denylist.txt`）。
- 同日再用 `/earlier` 分页把 313 会话快照补到 407 会话 / 2698 条消息，入站集从 223 条扩到 256 条（`ev-0224`–`ev-0256`）：1356 条有正文的客户来信 → 797 个 turn → 41 个候选 → 入选 33 条（en 26 / es 6 / fr 1；sales 19 / other 14），19 条带预期术语（56 个实例、44 个不同术语）。过滤新增供应商推销、无关健康/家庭闲聊、纯寒暄三类，人工另剔 24 条（denylist 同上）。
- 新增 157 条的 `expected_terms` 是词库自动标注（`notes` 带“术语自动标注，待业务复核”），`human_review` 留空，不能当人工金标；法语词库没有 fr 列，`expected_terms` 为空。
- 德语真实入站很少：全量重拉里检测为 de 的只有 25 条消息，清洗后剩 4 条；要测德语“看得懂”需另造合成 de→zh 样本，或等灰度上线后的真实德语来信。

### 5.2 真实对话驱动的术语库更新（2026-12-14）

- 词库 1007 条：可用 998、停用 9、人工新增 25。明细见 `reports/glossary_changes_20261214.md`。
- 修正：Lace 主译法改“蕾丝 / 蕾丝网底”，Front 改“前额 / 前部”，停用会把 wear 一律锁成“磨损”的条目、改为 Ready-to-wear=即戴 / Wear and tear=磨损；停用 8 条飞书单字/短词覆盖项；`Silk/Mono Top + Realistic Scalp` 改整串匹配。
- 新增 25 条来自真实对话：PU base、base size、cap size、hand-tied、glueless、wholesale account、business license、wholesale price、price list、catalog、minimum order、production time、lead time、shipping cost、custom order、sample order、return policy、private label、OEM、custom packaging、ready to wear、wear and tear、hair quality（发质）、italian keratin（意大利角蛋白）、weft（发帘）。
- 别名：topper(s)、mono base(s)、pre-plucked、injected skin、i-tip、real hair→human hair、colour chart→color chart、hair extension→hair extensions、hair unit(s)/hair-units→hairpiece、u-tip/flat tip/tape-in→对应 extensions 长条目、clip-in toppers→clip-in topper 等；`closure`、单独 `injected`、`Burmese curls`、`closed lace` 留待业务确认。
- 同事修改版尚未回收：两份审阅 Excel 的“业务意见”列均为 0 条；合并规则已定（按“概念”对齐，他的意见优先，删除项写 overrides 停用）。

## 6. 常用命令（Windows PowerShell）

```powershell
$env:PYTHONUTF8=1
$env:NO_PROXY='127.0.0.1,localhost'   # 不加这条 test_llm_client 会被本机代理搞挂

# 测试
..\wig-translation-api\.venv\Scripts\python.exe -m pytest -q        # 275 passed

# 查看线上反馈汇总（用 ben 的独立 Key）
curl -H "X-API-Key: <ben-key>" "https://104.223.73.3.sslip.io/v1/feedback/stats?days=7"

# 官方评测集分开跑（真实入站会调用付费模型）
..\wig-translation-api\.venv\Scripts\python.exe scripts\run_eval_zh.py --suite inbound-real
..\wig-translation-api\.venv\Scripts\python.exe scripts\run_eval_zh.py --suite outbound-regression
..\wig-translation-api\.venv\Scripts\python.exe scripts\run_eval_zh.py --suite outbound-acceptance

# 改词库后只重打分，不重跑模型
..\wig-translation-api\.venv\Scripts\python.exe scripts\rescore_eval.py

# 逐条语法审计（走 Requesty gpt-5.6-luna，真的花钱，省着用）
..\wig-translation-api\.venv\Scripts\python.exe scripts\grammar_audit.py
```

加词：直接改 `resources/cleaned/glossary.json`，一条一个概念，字段 `key / status / zh-CN / en / es / de / variants`；`variants[].source` 记来源，别删。改完跑一次 `scripts/rescore_eval.py` 看有没有打坏。新增语种要先补术语列，再在页面语言下拉里放开——没术语库兜着的语种不开。

## 7. 还没做 / 接手第一件事

1. **修 pro 剩下 2 条**：`zh2-0173`（西语丢“订单”/`Pedido`）、`zh2-0095`（德语术语缺失）。同一个思路能一起解决：review 判定术语缺失后，出稿阶段用词库把缺的术语回填或触发一次重译，而不是直接丢给人工。
2. **术语库业务签字 + 合并同事修改版**：德语原有 37 条、其余是补的（查证记录在 `docs/`）；加上第 5 节那批待拍板义项。本轮新增 25 条（详见 `reports/glossary_changes_20261214.md`）的西/德译法建议业务过目。同事返回的审阅 Excel 尚未到工作区（当前两份“业务意见”列都是空的）；文件一到按“概念”列合并，他的意见优先，要删的写 overrides 停用，出一版合并稿。没人署名确认，这库只能算“我方单方口径”。
3. **真实对话验收**：入站集已用全量重拉扩到 256 条（99 旧 + 124 第一批 + 33 第二批，见 5.1），新样本的术语是自动标注，仍需人工过一遍；德语真实入站只有 4 条，德语“看得懂”要另造合成样本。200 条合成中文出站只做回归，不能当交付验收。2026-12-14 最终重拉 407 个会话 / 2698 条消息（含 `/earlier` 回溯）后确认：旧“266 条出站”实际是 265 条人工 agent + 1 条方向写反的德语客户信，全部能在新数据里对上，**AI 0 条是旧脚本过滤造成的**；新全量出站 1138 条 = 人工 436 / AI 496 / system 206。结论：人工回复只能当术语与语气参考，接口没有中文原稿，**真实出站验收走灰度采集**（记录中文原稿 + 实发外语 + 审核人），另采 30–50 对；详见 `reports/b2bcs_author_audit_20261214.md`。
4. **口令按人签发 + 额度告警**：按人 Key 已上线（`ben`、`libra`，Key 在服务器 `.env` 和本机忽略目录 `.local/`，不入库）；旧共享 `API_KEY` 仍作 `default`，全量迁移后可删掉。TokenHub 的消费告警/预算仍需去控制台设置。
5. 润色 agent：不启用、不删除。接口层已摘掉 `tone` / `scene`，prompt 不写语气段；代码与配置留在仓库里，默认关闭。
6. **部署 WhatsApp API 上下文并做真实单聊验收**：线上 `.env` 配 `WHATSAPP_PROVIDER`、`WHATSAPP_API_URL / KEY / INSTANCE` 和独立的 `WHATSAPP_WEBHOOK_TOKEN`；在 WAHA 配 `message.any` 或 Evolution 配 `messages.upsert` Webhook 指向 `/v1/whatsapp/webhook`。先验证回调只收单聊、重复事件按消息 ID 去重、上下文 30 天后清理，再用真实客户会话验证插件优先走 `/v1/whatsapp/context`、断网时回退 DOM。未配 API 时插件仍按 1.1.1 的 DOM 路径工作。
7. **沟通翻译 v1.3.5 上线后验收**：本地自动化 `275 passed`；`communication-regression` 已扩到 20 条（自然问候、历史查询、口语建议、无目标语言追问、明确出稿、明确翻译、自动目标语言、改稿、术语、缺信息、投诉、提示注入），本轮不把旧 12 条真实付费报告冒充新版本评测。线上已完成四条烟测：“你好啊”（带西语客户上下文）返回自然 `answer`、无译文；“你看历史记录，告诉我咋回”结合上下文给中文建议；“只说翻译”且无目标语言时自然追问；“帮我回她，说黑色有现货。”返回 `ready`、西语译文并命中术语。剩余验收是在真实 WhatsApp Web 重载插件 1.3.5 后复测：无“客户语言”选择器、用户/AI 气泡、自由对话、按需翻译卡、真实单聊上下文、切换聊天清空、不自动收回且只由左侧「收」把手收起、差评诊断、忠实翻译和实发文本抓取不回归。`COMMUNICATION_*` 留空会回退服务器已有 `POLISH_API_URL/KEY`。

## 8. 交接注意

- 只 `git add` 明确文件，别 `git add -A`（曾把无关报告推上公司仓库）。
- 仓库是公开的：任何 key、PAT、口令、服务器密码都不能进库，`.env` 在 `.gitignore` 里。
- 术语值里的“库存 / 现货”这类备选写法只取主译法上 prompt，否则模型会把整串抄进译文。
- 一个概念只建一行。中文简称放进 `aliases`，不要另建同英文键的条目（后加载会覆盖主条目，2026-12-14 已踩坑，测试 `test_repo_glossary_has_no_duplicate_ready_english_keys` 会拦截）。
- 沟通翻译是通用 AI 对话，不要用“告诉我咋回/帮我回她”等关键词硬编码行为；翻译工具只在模型决定需要客户外语消息时调用，普通回答不调 Hy-MT。
- 服务器 git pull 的是 `main`，本地没 push 的改动线上拿不到；反之线上 `.env` 不会被 git 覆盖。
- 沟通翻译只把上下文发给后端用于当次自然对话或按需出稿；普通成功不把完整上下文写库，只有差评 `verdict=bad` 保存诊断，约 30 天后在后续诊断写入时清理。
- WhatsApp API 上下文是独立的只读库：只保存单聊发送方、正文、时间、媒体类型，不保存原始回调包、不下载媒体、不自动发送；`WHATSAPP_WEBHOOK_TOKEN` 与客服 `X-API-Key` 分开。

