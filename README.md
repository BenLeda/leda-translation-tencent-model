# 假发客服翻译（腾讯 Hy-MT3）

翻译链路只有一条：腾讯混元 Hy-MT3 一次出译文。阿里云机翻留在对照页里当参照，用来回答「换引擎到底有没有变好」。

「沟通翻译」是能读取当前单聊上下文和术语库的自然 AI 助手：像 ChatGPT / 豆包一样自由对话、分析、给建议、写中文草稿。它自己判断什么时候需要把一条具体的客户回复交给下面同一条 Hy-MT3 术语硬锁链路，不靠关键词开关；原有「忠实翻译」不经过通用模型。

插件沟通模式像 ChatGPT / 豆包一样连续聊天：显示用户和 AI 气泡，默认用中文自然回答，不设“客户语言”选择器。模型可以自由决定直接回答、追问、分析上下文、给建议或写中文草稿；当它判断需要给出一条客户外语消息时，再调用现有 Hy-MT 术语翻译工具并显示可编辑译文卡片。只说“翻译”但目标语言判断不出时，AI 会自然追问，不默认英语，也不抛后台校验报错。后端把当前上下文里命中的术语按中/英/西/德概念行注入模型。旧请求字段 `sales_input` 与 `POST /v1/assistant` 仍兼容。

| | 阿里线（参照） | 腾讯线（生产） |
| --- | --- | --- |
| 步骤 | 机翻 → 占位符还原 → 评审 | 一次出译文 → 占位符还原 → 评审 |
| 术语怎么保证 | 占位符锁定 | 同样占位符锁定，并额外告诉模型占位符里是什么词 |
| 语气/润色 | 不判断（代码保留，默认关闭） | 同左 |
| 兜底 | 评审不过重译 / 退回机翻 | 同上 |

两条线共用 `app/translation_service.py`：术语锁定、占位符还原、review、重译、兜底都在这一处，换引擎只换 provider。

## 这句话怎么翻出来

1. 查词库，只取这句话真正命中的术语。
2. 命中的词在送进模型前换成 `[G0]` 这样的占位符，模型看不到原词，想翻错也没有机会。
3. 占位符里装的是什么词，一并告诉模型：`- [G2] => Encaje (noun)`。这一步是关键。不给对照，模型只能把占位符当哑变量塞进句子，出来就是「Encaje malla frontal densidad media-alta Línea de implantación」这种词全对、语法全烂的句子。
4. 出稿后占位符按词库译法原样还原。模型自己把术语写对（没用占位符）也算过，不重译。
5. review 查实体、术语、语种、长度、否定、承诺；能确定性修的直接修，修不掉的重译一次，再不行标人工。

## 术语分两类

| 类型 | 例子 | 规则 |
| --- | --- | --- |
| 固定 | `13x4`、`$189`、`100%`、`HD`、品牌名 | 一字不改，不加冠词、不变复数、不变格 |
| 可变 | 蕾丝、中密、发际线、真人发 | 词本身不动，冠词、介词、性数、格该加就加 |

判定在 `app/term_forms.py`：出现数字、货币符号、百分比、尺寸分隔符，或全大写缩写、驼峰连写，算固定；其余算可变。review 对可变术语按实词比对（去重音、容忍复数和词形变化），对固定术语仍要求整串出现。

变形交给模型，代码不维护变形表——一个词用哪种形态取决于它在句子里的角色，穷举不下。代码只负责划边界和事后校验。

接口不接收 `tone` / `scene`，prompt 里也不写语气段；润色代码保留但默认关闭（`POLISH_ENABLED=false`），不要在生产打开。

## 对照页（打开就能用）

服务起来后，浏览器直接开根路径，不用装任何东西：

```
http://127.0.0.1:8000/
```

同事直接用这个线上地址，不用装环境：

```
http://104.223.73.3:8080/
```

线上已有 HTTPS（2026-12-14 起，Caddy + Let's Encrypt，临时域名 `https://104.223.73.3.sslip.io/`），新接入的页面和浏览器扩展请用 HTTPS 地址。

第一次打开会让你输访问口令（服务端 `API_KEY`，向管理员要）。输一次就存在这台浏览器里，下次打开直接进，不用再输；换人用同一台电脑时点右上角「换口令」。口令错了会当场提示，不会让你输完一整段话才吃一个 401。

对照页和原来的接口服务跑在同一台云服务器上，各占一个端口：8000 是旧的 `/v1/translate`，8080 是这个对照页，互不影响。更新线上代码：

```bash
ssh -p 50999 ubuntu@104.223.73.3
cd ~/wig-compare/repo && git pull && bash scripts/restart-compare.sh
```

页面就一件事：选好源语言和目标语言，粘一句话，点翻译，出译文、耗时、花费（按 token 折算）和 review 结果。页面只跑腾讯一条链路，不陪着对照链路付钱和等待。横评接口 `/v1/compare` 还在，给内部比引擎用，页面不调它。页面下方一行累计：翻了几次、合计多少钱、平均多久。

接口不判断语气：请求体只有 `text` / `source_language` / `target_language`，服务端不按原文猜语气，prompt 里也没有 `Tone baseline`。返回里的 `tone` 恒为 `plain`，表示没做语气对齐。

支持语种跟着术语库走：中文（简体）、English、Español、Deutsch。不是模型只能翻四种——Hy-MT 本身支持三十多种——而是**词库里有哪几列就开哪几个语种**。没有词库兜着的语种，翻出来就是裸翻，术语、品牌名、规格全靠模型猜，拿出来给客户看没有意义。

加语种只做一件事：在 `resources/cleaned/glossary.json` 里给每条加一列（如 `"fr": "perruque"`）。只要这一列每条都有值，页面下拉和 `/v1/compare/languages` 就会自动多出这个语种，代码不用改（逻辑在 `app/language_catalog.py`，显示名登记在 `LANGUAGE_NAMES`，没登记的用代码当名字）。列补不齐的语种不会出现。源语言选「自动识别」时，识别结果不在已开放语种里会直接拦下来，提示手动选。

德语列是拼出来的：983 条里 28 条来自业务给的《DE产品信息统一术语》，其余 955 条由模型按中英西推导。这 955 条逐条拿德语网页核过一遍（`scripts/web_verify_sonar.py`，用带联网检索的模型），928 条通过，27 条有问题：16 条按原文证据直接改掉，11 条拿不准留在 [docs/glossary-de-review.md](docs/glossary-de-review.md) 等业务确认。逐条来源见 [docs/glossary-de-sources.md](docs/glossary-de-sources.md) 和 `resources/cleaned/glossary_de_audit.csv`。业务给的译法永远优先，不会被脚本覆盖。

词库是脚本拼出来的，重建完跑 `scripts/clean_glossary.py` 洗一遍：去掉混进来的批注标记、串进译文的中文，顺带生成 [docs/glossary-review.md](docs/glossary-review.md)（西语漏翻、同一个中文多条待拍板）。一条中文写成「掉发 / 脱发」这种合并格子时，两个说法各自都能锁到；同一个中文有多条时，格子正好等于那个词的优先。体检用 `scripts/audit_glossary.py`，想看某句话锁了哪些词用 `scripts/check_locks.py`。

常用接口：

- `GET /v1/compare/languages`：页面下拉框的数据源
- `GET /v1/compare/auth`：只校验口令，不调模型，页面用它做输错提示
- `POST /v1/quick`：页面用，只跑生产链路，返回译文、耗时、花费、命中术语和 review
- `POST /v1/compare`：`{text, source_language, target_language}`，返回两条链路各自的译文、耗时、花费、review 结果、失败原因
- `POST /v1/communicate`：沟通翻译入口，默认返回自然中文对话；明确出稿/翻译时返回中文定稿 + 外语译文；详见下面「沟通翻译」一节
- `POST /v1/assistant`：兼容的独立问答接口，只讨论/回答/给建议，不自动改写成客户回复，不写翻译日志

除语种清单外都要带 `X-API-Key`，没配 `API_KEYS` / `API_KEY` 时服务端会放行（只适合本机调试）。页面试用接口 `/v1/quick` 另有限制：每 IP 每小时 60 次、单条 1,500 字；其他接口长度上限见请求模型（如 `/v1/communicate` 的 `message` 最多 4,000 字，兼容旧 `sales_input`；`/v1/assistant` 的问题最多 4,000 字）。线上入口请用前述 HTTPS 地址，HTTP 只留给旧链接。

## 运营翻译日志与反馈（2026-12-14）

运营用 Chrome / Edge 的 WhatsApp Web 扩展在聊天页面直接翻译、插入输入框，并把结果回传服务器。安装和使用见 [`extension/README.md`](extension/README.md)。

服务端把 `POST /v1/translate`、`POST /v1/agent/translate`、`POST /v1/quick` 的原文、译文、命中术语、review 结果、耗时、费用和调用人写入 SQLite（默认 `data/feedback.db`，可用 `FEEDBACK_DB_PATH` 指定）；`POST /v1/communicate` 只有 `status=ready` 出稿时写入，`answer` 与 `need_sales_input` 不写翻译日志。数据库不进仓库。

- `POST /v1/feedback`：写入 `request_id`、`good/bad`、原因标签、备注和改正文本。
- `POST /v1/sent`：写入扩展抓到的实际发送文本，与模型译文比对后标记是否改过。
- `GET /v1/feedback/stats?days=7`：汇总翻译量、发送量、改动率、反馈和原因分布。
- `GET /v1/feedback/items?limit=50&verdict=bad&only_edited=true`：查看最近明细，只有 `FEEDBACK_ADMIN_CALLERS` 里的调用人能访问，避免运营账号看到其他人的客户信息。

服务器启动脚本会把 `data/` 挂到容器的 `/data`，重建容器不会丢反馈。运营账号用 `API_KEYS=name:key,...` 按人签发；反馈查看权限用 `FEEDBACK_ADMIN_CALLERS=ben` 配置。

## 沟通翻译（2026-12-17）

面向 WhatsApp Web 的通用自然 AI 对话：自动带当前单聊上下文和术语提示，模型自己决定直接回答、追问、给建议、写中文草稿，还是调用翻译工具。需要客户外语消息时，才把要发的中文内容交给 `hy-mt3-pro` 的术语占位符硬锁、后处理和规则 review；不是按“告诉我咋回/帮我回她”这类关键词分流。

```bash
curl -X POST "https://104.223.73.3.sslip.io/v1/communicate" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: <你的 Key>" \
  -d '{"message":"帮我回她黑色有现货","target_language":"auto","conversation_context":[{"sender":"customer","text":"¿Tienen negro en stock?","sent_at":"10:01"}]}'
```

- `status=answer` 是普通对话，返回自然 `answer`，不调用 Hy 翻译，也不写翻译日志；`answer` 中可以自由包含分析、建议或中文草稿。`status=ready` 是沟通模型主动调用翻译工具的结果，返回 `canonical_zh`（待译中文消息）、`translation`（外语结果）和术语/review 信息；`status=need_sales_input` 保留为旧结构化追问兼容，普通追问直接放在 `answer` 即可。
- `target_language` 支持 `auto`（默认）、`en`、`es`、`de`，仅作为内部/接口字段；插件页面不展示语言选择器。模型使用 `auto` 时可从当前对话或客户上下文判断；如果决定调用翻译工具但目标语言仍不明确，会自然追问，不擅自默认英语。
- 后端会从 `message`、最近的当前单聊上下文、历史和上一版中提取最多 24 条相关术语，按 `{zh-CN,en,es,de}` 概念行作为 `glossary_hints` 交给沟通模型，让它选对概念；最终术语仍由 Hy-MT 占位符硬锁执行。
- 连续对话可带 `history`（最多 8 条、共 12,000 字、单条 2,000 字）和 `context_note`（上下文为空或不可用时最多 300 字的说明）；当前 `message` 优先于更早要求。
- 继续修改时带 `previous_canonical_zh` / `previous_translation`，后端返回新的完整中文定稿和重新锁术语后的译文。
- 上下文最多 200 条、总 30,000 字、单条 10,000 字。默认整理模型 `azure/gpt-5.6-luna@eastus2`，`COMMUNICATION_*` 凭据留空时回退现有 `POLISH_API_URL/KEY`；不启用润色/语气判断。
- 普通成功请求不保存完整聊天上下文；只有运营在沟通翻译结果上提交差评时，诊断数据（要点、定稿、上一版和当次上下文）才写入 `feedback_diagnostics`，约保留 30 天。
- WhatsApp Web 扩展 `1.3.5` 使用白灰配色的右侧抽屉：沟通翻译是自然 AI 对话，上方保留用户灰色气泡和 AI 回复，下方只有输入框「和 AI 聊当前对话…」，不显示“客户语言”或任何语言选择器。5.6 自行判断怎么回答；当它决定给出一条客户外语消息时，才调用术语翻译并显示可编辑译文卡片。只保留「忠实翻译 / 沟通翻译」两个主模式；面板默认收在右侧，点击才展开，不会自动收回，只能点左侧中间的「收」把手收起。上下文优先从后端 WhatsApp API 读取，未配置或不可用时才回退到消息 DOM。安装和使用见 [`extension/README.md`](extension/README.md)。

### 兼容接口：独立问 AI（`POST /v1/assistant`）

`/v1/assistant` 是 1.2.x 插件曾使用的独立问答接口，1.3.0 起界面已统一走 `/v1/communicate`，这里仅保留调用兼容。它只回答业务问题或提供建议，返回结构只有 `reply`；可接收当前单聊上下文和最多 8 条历史消息，不调用 Hy-MT，也不写入翻译日志或反馈库。

```bash
curl -X POST "https://104.223.73.3.sslip.io/v1/assistant" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: <你的 Key>" \
  -d '{"message":"结合聊天记录，下一步怎么回复？","conversation_context":[{"sender":"customer","text":"Do you have black?"}]}'
```

单条问题最多 4,000 字，历史最多 8 条、共 12,000 字；当前上下文沿用 200 条、30,000 字限制。`ASSISTANT_*` 未单独配置时回退 `COMMUNICATION_*`，再回退 `POLISH_*`。

### WhatsApp API 上下文（2026-12-16）

插件仍由客服检查并手动发送，不替客户发消息。后端新增只读适配层，借用 WAHA / Evolution API 的消息格式与历史接口，专门解决 WhatsApp Web DOM 改版后读不到上下文的问题：

| 接口 | 鉴权 | 用途 |
| --- | --- | --- |
| `POST /v1/whatsapp/webhook` | `X-Webhook-Token` | 接收 WAHA `message / message.any` 或 Evolution `messages.upsert`，按消息 ID 去重后保留最近单聊消息；不自动发消息 |
| `GET /v1/whatsapp/context?chat_id=...&limit=100` | `X-API-Key` | 优先调用所配置的 WAHA / Evolution 历史接口，再返回按时间升序的会话上下文 |

- `WHATSAPP_PROVIDER=waha` 时读取 `GET {WHATSAPP_API_URL}/api/{WHATSAPP_INSTANCE}/chats/{chat_id}/messages`；`evolution` 时调用 `POST /chat/findMessages/{WHATSAPP_INSTANCE}`。历史请求超时 8 秒，失败时回退到已收到的 Webhook 消息，不阻塞插件随后走 DOM 兜底。
- Webhook 只落库发送方、正文、时间、媒体类型和来源，便于按 `WHATSAPP_CONTEXT_RETENTION_DAYS`（默认 30 天）清理；不保存原始回调包、下载媒体或群聊消息。
- 媒体说明作为 `media_type` 传给沟通整理模型（`image / video / audio / document`）；模型只能引用 caption，不能臆测图片或文件内容。
- 这里的 `WHATSAPP_API_KEY`、`WHATSAPP_WEBHOOK_TOKEN` 和 `WHATSAPP_API_URL` 都是服务器 `.env` 项，不进入仓库。Webhook 单独用共享 Token 鉴权，不复用客服的 `X-API-Key`。

## 语气不判断，润色代码保留

业务确认润色没用：30 条话术里润色改了 24 条，8 条凭空加话，还多 1.2 秒和一份钱。处理方式是「停用而不是删除」：

- 接口层：`TranslateRequest` / `CompareRequest` 不再接收 `scene` / `tone`，`main.py` 不往下传
- 行为层：`compare_service` 不再调用 `infer_tone`，`translation_service` 不再调用 `_resolve_tone`，`hunyuan_provider` 只有显式传 tone 时才注入 `Tone baseline`
- 代码保留：`app/polish_agent.py`、`infer_tone`、`_TONE_RULES`、`POLISH_*` 配置全部留在仓库里，默认关闭；以后要恢复，把 tone 接回请求即可

## 怎么配置

`.env` 三行：

```
TRANSLATION_PROVIDER=hunyuan
TRANSLATION_API_KEY=<腾讯云 API Key>
TRANSLATION_MODEL=hy-mt3-pro
```

对照页还要一行口令，缺了这行接口就是裸奔（本机调试会自动放行，线上别这么干）：

```
API_KEY=<给同事的访问口令>
```

要按人签发、单独吊销，用 `API_KEYS=ben:xxx,libra:yyy` 这种写法，`API_KEY` 等价于一个叫 `default` 的调用方。改完 `.env` 要重启容器才生效。

基础地址默认 `https://tokenhub.tencentmaas.com/v1`（TokenHub 官方文档 product/1823/132252），一般不用改。

模型档位：`hy-mt3-pro` 旗舰、`hy-mt3-plus` 轻量、`hy-mt3-lite` 最便宜；上一代是 `hy-mt2-*`。老的 `hunyuan-translation` / `hunyuan-translation-lite` 接口 **2026-12-21 下线**，不要用。

某一档的免费体验额度用完后会报 `402 / 401008`（服务未开按量后付费）。这时把 `TRANSLATION_MODEL` 换成 `hy-mt3-plus` 就能继续跑，代码不用改；要回到旗舰档，去 TokenHub 控制台给该服务开按量后付费。

腾讯还有一条专用翻译接口 `/v1/api/translations`，和通用 `chat/completions` 的区别是：

- 支持 `glossary_ids` 引用**持久化术语库**（通过「术语库管理」接口创建，最多 10 个库），术语不用再塞 prompt
- 支持 `references` 传最多 10 条术语/句对做即时参考
- 支持 `context` 传上下文，长对话连贯性更好

当前 provider 走的是 `chat/completions` + prompt 内嵌术语；等横评确认模型可用后，再决定要不要切到 `translations` 端点和术语库，那样术语命中会更稳。

## 怎么和阿里线横评

两边必须跑同一批题、同一个温度、同样的输入：

- `eval/eval_inbound_real.json`：256 条真实客户来信（英 199 / 西 46 / 德 4 / 法 7）→ 中文，测「看得懂」；新增样本的术语为自动标注，人工金标与验收标签待补
- `eval/eval_set.json`：旧 114 条归档（真实 99 + 合成 15），保留供追溯，不再把 114 条都称为真实对话
- `eval/eval_zh.json`：30 条中文客服话术 → 英/西，测「发得对」，这条才是腾讯线的主战场
- `eval/eval_zh_200.json`：200 条中文客服话术 → 英（70）/ 西（65）/ 德（65），场景 sales 70 / maintenance 55 / expansion 45 / other 30，术语取自词库真值。真实中文原文还没有（现在各语种销售各写各的语言），这批是模板生成的，用来当回归尺子；拿到真实中文对话后按同样字段补进来即可。重跑 `python scripts/build_eval_zh_200.py`，同词库同种子结果一致。
- `eval/eval_outbound_acceptance.json`：真实出站验收模板，目标 30–50 条「中文原稿 + 实际发送外语回复」；目前状态是采集中，不拿译文反推原稿凑数

命令：

```bash
./.venv/Scripts/python.exe scripts/cross_eval.py --arms aliyun_locked,aliyun_polish --cases eval/eval_zh.json
TENCENT_API_KEY=... TENCENT_MODEL=... TENCENT_BASE_URL=... ./.venv/Scripts/python.exe scripts/cross_eval.py --arms tencent_single --cases eval/eval_zh.json
```

## 横评看八个维度

| 维度 | 怎么判 | 谁判 |
| --- | --- | --- |
| 术语准确率 | 词库命中的术语，译文里是否出现指定译法 | 自动 |
| 实体保真 | 数字、尺寸、SKU、链接、邮箱是否逐字保留 | 自动 |
| 语言正确 | 目标语言是否混入中文或第三种语言 | 自动 |
| 幻觉/增译 | 是否出现原文没有的承诺、折扣、交期 | 规则 + 人工复核 |
| 语气达标 | 报价是否干脆、道歉是否先致歉后给方案 | 人工，30 条盲评 |
| 延迟 | 端到端 p50 / p95，含重试 | 自动 |
| 成本 | 每千条多少钱（按输入输出 token 计） | 自动 |
| 稳定性 | 同一句跑 3 次，译文差异多大、失败率多少 | 自动 |

判定口径：自动项用同一套脚本算，人工项抽 30 条、两个人盲评，不一致的由你定。每家跑 3 次取中位数，避免单次抖动。

## 现在的状态

- 腾讯线就是生产链路，`hy-mt3-pro` 一次出译文，已部署到 8080
- 语种中 / 英 / 西 / 德四种，跟着术语库走；德语是模型补的，等抽检
- 不含润色，只做翻译 + 术语锁定 + review
- 兜底：术语错先确定性替换，其余问题带反馈重译一次，仍不过就退回首版并标 `needs_human`
- 已知风险：混元对超长文本可能截断；一句话命中术语超过 40 条会被截断，实际很少超过 5 条
- 词库缺口：前网、蕾丝前网、递针、缸号、头围等还没有条目。库里只有「蕾丝」时，中文「蕾丝前网」会锁成 lace front lace 这种半截译文，补词是唯一解法

---

# 假发行业多语种翻译 API

面向 WhatsApp、邮箱、Facebook、Instagram 等客户消息 Agent 的无状态翻译服务，首期支持简体中文、英文和西班牙文。

## 同事怎么用（3 步，不用装环境）

> 只是想自己试翻译效果，直接开根路径的对照页（见上面「对照页」一节），19 种语言任意互译，不用拿 Key。
> 下面这段是给程序对接的 `/v1/translate`：它只接受中、英、西三种语言，方向由 source_language 和 target_language 决定——客户来信可以翻成中文，中文回复也可以翻成外语，同一套接口来回用，不是单向的。

1. 向管理员拿 **`X-API-Key`**。Key 不在仓库里，单独发送。
2. 直接发请求。不需要 clone 代码，也不需要本地装 Python：

```bash
curl -X POST "http://104.223.73.3:8000/v1/translate" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: 你的内部Key" \
  -d '{"text":"Does this wig have HD lace?","source_language":"auto","target_language":"zh-CN"}'
```

3. 从返回里取 `translation` 作为中文结果；`detected_language` 用于记住客户语种；`glossary_terms` 列出命中的行业术语，可用来核对译法。

服务已经在团队服务器上常驻：`http://104.223.73.3:8000`，容器重启策略为 `unless-stopped`，不依赖任何人的电脑开机。仓库里的代码用于备份、本地调试和自建实例；只想调用的话，看这一节就够了。


## 能力与边界

- 客户消息自动识别语种后翻译成简体中文。
- 中文回复翻译成调用方指定的客户语言。
- 支持 `zh-CN`、`en`、`es` 和纯文本。
- 保护链接、邮箱、数字、价格、尺寸和 SKU，避免模型改写关键信息。
- 内置假发行业术语约束，优先使用词库中的标准译法。
- 不连接聊天渠道、不生成销售回复、不发送消息、不保存客户会话。
- 客户首次可靠语种由调用方保存；服务只返回 `detected_language` 和 `language_confidence`。

## 最快启动

仓库中已包含构建好的 `resources/cleaned/glossary.json`，克隆后不需要先构建词库。

### 方式一：Docker Compose

```powershell
git clone https://github.com/leda-company-ai-branch/ai-auto-translate.git
cd ai-auto-translate\wig-translation-api
Copy-Item .env.example .env
```

编辑 `.env`，至少确认以下配置：

```dotenv
APP_ENV=development
API_KEY=replace-with-internal-api-key
TRANSLATION_PROVIDER=glossary_only
```

需要通用句子翻译时，从下面三种方式中选一种填写（详见「选择模型服务」）：

```dotenv
# A. OpenAI 官方
TRANSLATION_PROVIDER=openai
TRANSLATION_API_KEY=sk-your-openai-key
TRANSLATION_MODEL=gpt-4.1-mini
```

```dotenv
# B. OpenRouter
TRANSLATION_PROVIDER=openrouter
TRANSLATION_API_KEY=sk-or-v1-your-openrouter-key
TRANSLATION_MODEL=openai/gpt-4.1-mini
```

```dotenv
# C. 公司现有网关或其他 OpenAI-compatible 地址
TRANSLATION_PROVIDER=openai_compatible
TRANSLATION_API_URL=https://approved-provider.example/v1
TRANSLATION_API_KEY=replace-with-provider-key
TRANSLATION_MODEL=approved-model-name
```

然后启动：

```powershell
docker compose up --build
```

### 方式二：本地 Python

```powershell
git clone https://github.com/leda-company-ai-branch/ai-auto-translate.git
cd ai-auto-translate\wig-translation-api
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

启动后可访问：

- 健康检查：`GET http://127.0.0.1:8000/health`
- Swagger 文档：`GET http://127.0.0.1:8000/docs`
- OpenAPI 文件：`GET http://127.0.0.1:8000/openapi.json`

`/health` 会分别返回 `glossary_ready`、`general_translation_ready` 和总体的 `translation_ready`。默认 `glossary_only` 模式下词库可查询，`translation_ready` 为 `true`；只有配置模型后 `general_translation_ready` 才会变为 `true`。

## 选择模型服务：OpenAI 或 OpenRouter

服务内置两家托管服务的地址预设，只需要改 `TRANSLATION_PROVIDER`、Key 和模型名，不必再填 `TRANSLATION_API_URL`。

| 提供器 | 默认地址 | Key 格式 | 模型名示例 |
| --- | --- | --- | --- |
| `openai` | `https://api.openai.com/v1` | `sk-...` | `gpt-4.1-mini` |
| `openrouter` | `https://openrouter.ai/api/v1` | `sk-or-v1-...` | `openai/gpt-4.1-mini` |
| `openai_compatible` | 由 `TRANSLATION_API_URL` 指定 | 取决于网关，可为空 | 取决于网关 |

### 方式 A：OpenAI 官方 API

在 [OpenAI Platform](https://platform.openai.com/api-keys) 创建 Key，然后写入 `.env`：

```dotenv
TRANSLATION_PROVIDER=openai
TRANSLATION_API_KEY=sk-your-openai-key
TRANSLATION_MODEL=gpt-4.1-mini
```

### 方式 B：OpenRouter

在 [OpenRouter Keys](https://openrouter.ai/keys) 创建 Key，然后写入 `.env`：

```dotenv
TRANSLATION_PROVIDER=openrouter
TRANSLATION_API_KEY=sk-or-v1-your-openrouter-key
TRANSLATION_MODEL=openai/gpt-4.1-mini
OPENROUTER_SITE_URL=https://your-company.example
OPENROUTER_APP_NAME=Wig Translation API
```

OpenRouter 的模型名必须带厂商前缀，且要在自己账号的模型列表中可用；可在 [模型列表](https://openrouter.ai/models) 查询。`OPENROUTER_SITE_URL` 和 `OPENROUTER_APP_NAME` 是可选的应用标识头，便于在 OpenRouter 后台区分调用来源。

### 方式 C：公司网关或自建兼容接口

如果公司已有统一网关（任何 OpenAI 形状的 `POST /chat/completions` 服务），用 `openai_compatible` 并显式填写 `TRANSLATION_API_URL`，例如 `https://your-gateway.example/v1`。该模式不强制要求 Key，适合内网无鉴权的兼容服务。

补充说明：

- 三种方式都是 OpenAI 形状的 `POST /chat/completions` 调用，切换只需改 `.env` 并重启服务。
- `openai` 和 `openrouter` 缺少 Key 时服务仍能启动，但 `/health` 的 `general_translation_ready` 为 `false`，通用句子翻译返回 `503 translation_provider_not_configured`。
- 默认不发送 `temperature`，以兼容不接受该参数的新模型；确需固定输出时设置 `TRANSLATION_TEMPERATURE=0`。
- 真实 Key 只放在 `.env` 或部署平台的 Secret 中，不要提交到仓库。
- 若返回 `502 translation_provider_http_error` 且消息为 HTTP 401，通常是 Key 失效、复制不完整，或 Key 与地址不匹配（OpenAI Key 不能用于 OpenRouter，反之亦然）。

## 调用 API

所有 `POST /v1/translate` 和 `POST /v1/agent/translate` 请求都要带 Key，两种写法都认：

```text
X-API-Key: wgt_live_xxx
Authorization: Bearer wgt_live_xxx
```

不带 Key 返回 401 `missing_api_key`，带错返回 401 `invalid_api_key`。`/health` 和 `/docs` 不需要 Key。

### 签发和管理 Key

一个调用方一条 Key，写在 `.env` 的 `API_KEYS` 里，格式 `name:key`，逗号分隔：

```text
API_KEYS=libra:wgt_live_7f3c...,ben:wgt_live_b91d...
```

- 加一个调用方：追加一条，重启服务，不影响其他人。
- 停掉某个调用方：删掉他那条，重启，其余 Key 仍然有效。
- `API_KEYS` 为空 = 完全不校验。只在本机开发时这么用，对外地址必须填。
- 旧的单个 `API_KEY` 仍然生效，等价于 `API_KEYS=default:<值>`，便于老部署平滑过渡。
- 生成一条新 Key：`python -c "import secrets;print('wgt_live_'+secrets.token_urlsafe(24))"`

### 客户消息翻译成中文

```bash
curl -X POST "http://127.0.0.1:8000/v1/translate" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: 你的内部Key" \
  -d '{
    "text": "¿Esta peluca tiene encaje HD?",
    "source_language": "auto",
    "target_language": "zh-CN"
  }'
```

### 中文回复翻译回客户语言

```bash
curl -X POST "http://127.0.0.1:8000/v1/translate" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: 你的内部Key" \
  -d '{
    "text": "这款假发使用高清蕾丝。",
    "source_language": "zh-CN",
    "target_language": "es"
  }'
```

### PowerShell 调用

```powershell
$headers = @{
    "X-API-Key" = "你的内部Key"
}
$body = @{
    text = "¿Esta peluca tiene encaje HD?"
    source_language = "auto"
    target_language = "zh-CN"
} | ConvertTo-Json

Invoke-RestMethod `
    -Method Post `
    -Uri "http://127.0.0.1:8000/v1/translate" `
    -Headers $headers `
    -ContentType "application/json" `
    -Body $body
```

### 响应结构

```json
{
  "translation": "这款假发有高清蕾丝吗？",
  "detected_language": "es",
  "language_confidence": 0.94,
  "target_language": "zh-CN",
  "glossary_terms": [
    {
      "source": "HD lace",
      "translation": "高清蕾丝"
    }
  ],
  "warnings": [],
  "tone": "plain",
  "polish_applied": false,
  "needs_human": false,
  "review": {
    "passed": true,
    "needs_human": false,
    "issues": []
  }
}
```

`language_confidence` 低于 `LANGUAGE_CONFIDENCE_THRESHOLD` 时会返回警告。调用方只应保存达到阈值、且属于支持语种的首次检测结果。

`tone` 为 `plain` 表示这次没有做语气对齐（润色关闭、方向不支持或被守卫拦下），返回的就是机翻原文。`needs_human=true` 表示评审没通过，建议人工看一眼再发。

## Agent 对接流程

```text
客户外语消息
  -> POST /v1/translate，target_language=zh-CN
  -> 销售 Agent 生成中文回复
  -> POST /v1/translate，target_language=已保存的客户语言
  -> 返回客户语言回复并交给渠道 Agent 发送
```

## 翻译质量流水线（润色 + 评审）

机翻之后还有两步，都可以单独关掉：

```text
术语匹配 -> 占位符锁定 -> 机翻 -> 回填 -> [润色] -> 在线规则评审 -> 返回
                                                   |
                                      术语类：确定性替换后复检
                                      语义/语种/长度：带问题重译一次
                                      仍不通过：回退机翻原文 + needs_human
```

- **润色**（`app/polish_agent.py`）：只处理中文→英/西，只改语气不改事实。三档 tone：`direct`（报价、规格、库存、交期）、`neutral-business`（默认）、`apologetic`（投诉、延误、错发）。800ms 超时、原文超 200 字、长度增幅超 30%、丢了数字或 SKU、换了术语、多出承诺——任何一条命中就直接退回机翻并标 `tone=plain`。默认关闭（`POLISH_ENABLED=false`）。
- **评审**（`app/review_agent.py`）：纯规则、不调模型、单条低于 10ms。查实体、术语、语种、长度比、否定、承诺、同语回显，结果放在 `review.issues`。术语漏译且源词还留在译文里时给确定性替换，其余交给重译一次或兜底。

两步都不阻塞返回：润色失败退机翻，评审失败标记人工，不返回半修好的结果。

## 配置项

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `APP_ENV` | `development` | 运行环境标识 |
| `API_KEY` | 空 | 内部调用 Key；部署到共享环境时必须设置 |
| `API_KEYS` | 空 | 按调用人配置 Key，格式 `name:key,...`；与 `API_KEY` 可并存 |
| `FEEDBACK_DB_PATH` | `data/feedback.db` | SQLite 反馈库路径；容器内由启动脚本挂到 `/data` |
| `FEEDBACK_ADMIN_CALLERS` | `ben,admin` | 允许读取反馈统计和明细的调用人名，逗号分隔 |
| `LANGUAGE_CONFIDENCE_THRESHOLD` | `0.80` | 是否可靠保存客户语种的阈值 |
| `MAX_TEXT_LENGTH` | `10000` | 单次请求最大字符数 |
| `TRANSLATION_PROVIDER` | `glossary_only` | `glossary_only`、`openai`、`openrouter` 或 `openai_compatible` |
| `TRANSLATION_API_URL` | 空 | 模型基础地址或完整 chat-completions 地址；`openai`/`openrouter` 可留空使用内置地址 |
| `TRANSLATION_API_KEY` | 空 | 模型服务 Key |
| `TRANSLATION_MODEL` | 空 | 模型名称；OpenRouter 需带厂商前缀 |
| `TRANSLATION_TIMEOUT_SECONDS` | `30` | 模型请求超时秒数 |
| `TRANSLATION_TEMPERATURE` | 空 | 可选采样温度；留空则不发送该参数 |
| `OPENROUTER_SITE_URL` | 空 | 可选，OpenRouter 应用来源标识 |
| `OPENROUTER_APP_NAME` | `Wig Translation API` | 可选，OpenRouter 应用名称标识 |
| `GLOSSARY_PATH` | `resources/cleaned/glossary.json` | 词库路径 |
| `REVIEW_ENABLED` | `true` | 是否开启译后规则评审 |
| `REVIEW_LENGTH_MIN` | `0.4` | 译文/原文长度比下限 |
| `REVIEW_LENGTH_MAX` | `2.5` | 译文/原文长度比上限 |
| `POLISH_ENABLED` | `false` | 是否开启译后语气润色（仅中文→英/西） |
| `POLISH_MODEL` | 空 | 润色用的模型；留空则复用 `TRANSLATION_MODEL` |
| `POLISH_TIMEOUT_SECONDS` | `0.8` | 润色超时，超时直接用机翻结果 |
| `POLISH_MAX_CHARS` | `200` | 原文超过该长度跳过润色 |
| `POLISH_MAX_GROWTH` | `1.30` | 润色后长度增幅上限，超过判为编造 |
| `COMMUNICATION_API_URL` | 回退 `POLISH_API_URL` | 沟通翻译整理模型的 OpenAI-compatible 地址 |
| `COMMUNICATION_API_KEY` | 回退 `POLISH_API_KEY` | 沟通翻译整理模型 Key |
| `COMMUNICATION_MODEL` | `azure/gpt-5.6-luna@eastus2` | 统一沟通对话模型；回答或整理中文定稿，最终翻译仍用 `TRANSLATION_MODEL` |
| `COMMUNICATION_TIMEOUT_SECONDS` | `12` | 沟通整理调用超时秒数 |
| `COMMUNICATION_TEMPERATURE` | `0.2` | 沟通整理采样温度 |
| `COMMUNICATION_REASONING_EFFORT` | `none` | 沟通整理推理档位 |
| `ASSISTANT_API_URL` | 回退 `COMMUNICATION_API_URL` | 兼容 `/v1/assistant` 的通用模型地址 |
| `ASSISTANT_API_KEY` | 回退 `COMMUNICATION_API_KEY` | 兼容 `/v1/assistant` 模型 Key |
| `ASSISTANT_MODEL` | 回退 `COMMUNICATION_MODEL` | 兼容 `/v1/assistant` 模型；不负责最终翻译 |
| `ASSISTANT_TIMEOUT_SECONDS` | 回退 `COMMUNICATION_TIMEOUT_SECONDS` | 兼容 `/v1/assistant` 超时秒数 |
| `ASSISTANT_TEMPERATURE` | 回退 `COMMUNICATION_TEMPERATURE` | 兼容 `/v1/assistant` 采样温度 |
| `ASSISTANT_REASONING_EFFORT` | 回退 `COMMUNICATION_REASONING_EFFORT` | 兼容 `/v1/assistant` 推理档位 |
| `WHATSAPP_PROVIDER` | 空 | 可选 `waha` / `evolution`，仅控制历史消息读取入口 |
| `WHATSAPP_API_URL` | 空 | WAHA 或 Evolution API 基础地址 |
| `WHATSAPP_API_KEY` | 空 | WhatsApp API 服务端 Key，只读历史，不写仓库 |
| `WHATSAPP_INSTANCE` | `default` | WAHA session 或 Evolution instance |
| `WHATSAPP_WEBHOOK_TOKEN` | 空 | WAHA / Evolution 回调使用的独立共享 Token；留空时 Webhook 返回 503 |
| `WHATSAPP_CONTEXT_DB_PATH` | `data/whatsapp_context.db` | 最近单聊上下文 SQLite；应和反馈库一样挂持久卷 |
| `WHATSAPP_CONTEXT_RETENTION_DAYS` | `30` | 上下文保留天数 |
| `WHATSAPP_CONTEXT_MAX_MESSAGES` | `500` | 每个单聊最多保留条数 |

应用启动时会自动读取项目根目录的 `.env`，但真实进程环境变量优先。`.env` 已被 Git 忽略，不会上传；请只提交 `.env.example`。

## 错误结构

错误统一返回：

```json
{
  "error": {
    "code": "language_not_confident",
    "message": "无法可靠识别文本语言，请传入明确的 source_language 或提供更完整文本。",
    "request_id": "request-id"
  }
}
```

常见状态码：

- `401`：`X-API-Key` 缺失或无效。
- `413`：文本超过长度限制。
- `422`：请求参数或语种不可靠。
- `502`：模型返回无效结果，或未保留关键占位符。
- `503`：未配置通用翻译模型，或模型暂不可用。
- `504`：模型请求超时。

## 部署给团队使用

### 当前线上实例

| 项目 | 值 |
| --- | --- |
| 服务地址 | `http://104.223.73.3:8000` |
| 健康检查 | `GET http://104.223.73.3:8000/health` |
| 翻译接口 | `POST http://104.223.73.3:8000/v1/translate` |
| 鉴权 | 需要 `X-API-Key`，向管理员获取，不写入仓库 |
| 运行方式 | Ubuntu 26.04、2 核 4 GiB、Docker Compose 常驻，容器重启策略为 `unless-stopped` |

该实例目前只开 HTTP，Key 会明文经过网络，仅适合内部或受信任环境。需要长期对外共享时，应在容器前加 Caddy/Nginx 反向代理并启用 HTTPS。

### 更新线上代码

```bash
ssh ubuntu@104.223.73.3 -p 50999
cd ~/apps/wig-translation-api-repo
git pull --ff-only
cd wig-translation-api
sudo docker compose up -d --build
curl -s http://127.0.0.1:8000/health
```

服务器的 `.env` 单独维护并设为 `chmod 600`，`git pull` 不会覆盖它。

### 上线检查清单

1. `GET /health` 返回 `status: ok`、`glossary_ready: true`、`translation_ready: true`。
2. 用真实模型各跑一条英文→中文、中文→英文，确认 `translation` 非空且 `glossary_terms` 命中术语。
3. 确认不带 Key、或 Key 错误时返回 401。
4. 确认重启策略：`sudo docker inspect -f '{{.HostConfig.RestartPolicy.Name}}' wig-translation-api-api-1`。
5. 同事的仓库访问权限在 GitHub 仓库 `Settings > Collaborators` 中邀请其 GitHub 账号。

### 通用要求

- 真实 Key 只放在 `.env` 或部署平台 Secret 中，不要提交到仓库。
- 当前线上实例已开启鉴权，Key 只发给需要调用的人，不写进仓库和群公告。
- 需要 HTTPS 时，在容器前加反向代理，代理到 `127.0.0.1:8000`。

## 项目结构

```text
app/                      FastAPI、语种检测、术语、文本保护、模型适配
examples/call_api.py      Python 调用示例
resources/raw_skill/      原始行业资料与前辈 Skill
resources/cleaned/        已构建词库（已纳入仓库）
reports/                  词库审计结果
scripts/build_glossary.py 从 Markdown 重建词库
tests/                    自动化测试
Dockerfile                容器镜像
compose.yaml              本地/服务器容器启动配置
```

## 开发与测试

```powershell
.\\.venv\\Scripts\\python.exe scripts\\build_glossary.py
.\\.venv\\Scripts\\python.exe -m pytest -q
```

当前测试覆盖 API 错误结构、语种检测、术语约束、文本保护、Provider 地址处理和完整翻译服务流程。

## 词库说明

当前 983 条主术语，中/英/西/德四列齐全：

- 中英西来自 `resources/raw_skill/resources/*.md` 两份行业文档；
- 德语里 28 条来自业务给的《DE产品信息统一术语》，其余由模型按中英西推导，再用两家模型交叉审校、在线词典核对，改了 29 条（见 `scripts/apply_de_fixes.py`）；
- 另有 72 条来自飞书术语表（`resources/feishu/*.xlsx`，业务维护的西/英/中三列，德语由模型补），合并脚本 `scripts/merge_feishu_glossary.py`，冲突明细在 `resources/cleaned/glossary_feishu_changes.csv`。

重建顺序（顺序不能反，每一步都会重写 glossary.json）：

```bash
python scripts/build_glossary.py                       # 中英西
python scripts/merge_de_glossary.py <德语术语文件>      # 业务德语
python scripts/merge_feishu_glossary.py --apply         # 飞书三列表
python scripts/fill_missing_languages.py               # 补齐缺的语种
```

「50顶」这类量词在 `app/unit_normalizer.py` 里统一换成「50件」再锁定成 `50 pieces / 50 piezas / 50 Stück`，避免引擎译成 50 tops。
