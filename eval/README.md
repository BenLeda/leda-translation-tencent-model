# 翻译评测集

评测集回答的是“这条链路能不能交给业务用”，不是“跑完看起来像不像对的”。不同方向和用途必须分开统计，不能把真实入站、合成出站回归和真实出站验收混成一个百分比。

## 当前官方评测集

| Suite ID | 文件 | 方向 | 用途 | 规模与状态 |
| --- | --- | --- | --- | --- |
| `inbound-real` | `eval_inbound_real.json` | en/es/de/fr → zh-CN | 客户原话能否被中文客服正确理解 | 256 条真实消息（en 199 / es 46 / de 4 / fr 7）；术语自动标注，待人工金标与验收标签 |
| `outbound-regression` | `eval_zh_200.json` | zh-CN → en/es/de | 改模型、词库、后处理后防止退化 | 200 条合成用例；只算回归 |
| `communication-regression` | `eval_communication.json` | 自然聊天 + zh-CN → auto/en/es/de | 沟通模式分流、出稿、改稿和术语回归 | 20 条合成场景：问候、历史查询、口语建议、无目标语言翻译追问、明确回复、明确翻译、目标语言自动推断、改稿、术语、缺信息、投诉、注入 |
| `outbound-acceptance` | `eval_outbound_acceptance.json` | zh-CN → en/es/de | 中文客服原稿翻完后能否直接发给客户 | 目标 30–50 条真实成对样本；采集中 |

清单在 `suites.json`。旧 `eval_set.json` 保留作历史归档：原文件共 114 条，其中真实 99 条、合成 15 条；它的真实部分已冻结成新的入站集，15 条合成用例不再混进“真实对话”统计。前 99 条（`ev-0001`–`ev-0099`）沿用原 ID；2026-12-14 用全量重拉的会话追加两批：`ev-0100`–`ev-0223` 共 124 条（313 会话快照），`ev-0224`–`ev-0256` 共 33 条（407 会话 / 2698 条消息全量回溯）。两批都由 `scripts/extend_inbound_real.py` 清洗、脱敏后生成，术语为词库自动标注。

## 运行

    python scripts/run_eval_zh.py --suite inbound-real
    python scripts/run_eval_zh.py --suite outbound-regression
    python scripts/run_eval_zh.py --suite outbound-acceptance
    python scripts/run_eval_communication.py --suite communication-regression

第三种在采样达到 30 条之前会直接拒绝运行，不会把空集显示成 100%。报告写入 `reports/`，并记录 suite、模型、方向、原始标签和每条明细。

`communication-regression` 单独调用沟通模型和既定翻译链路，按每条用例检查是否该聊天还是该出稿/翻译、中文定稿、外语句、目标语言、追问和是否真正改稿；报告同时给出 `status_pass_rate`、`content_pass_rate`、`overall_pass_rate`，不能让状态正确冒充内容通过。普通聊天用例必须没有中文定稿和外语句。

## 指标口径

每条结果分别记录以下内容，汇总时不得只挑一个好看的数：

| 指标 | 含义 |
| --- | --- |
| `term_strict_hit_rate` | 严格字符串命中率；只接受词库 `variants` 和人工确认的 `accepted_variants` |
| `term_hit_rate` | 严格命中加“较短术语被已命中的较长术语覆盖”；用于避免同一个概念重复扣分 |
| `terms_covered_by_longer` | 被较长术语覆盖的短术语数量，必须和目标术语总数一起看 |
| `entity_keep_rate` | 数字、SKU、链接、邮箱等实体保留率 |
| `runtime_review_pass_rate` | 线上规则 review 自身返回的通过率 |
| `review_pass_rate` | 评测审计通过率：规则 review 通过、预期术语无缺失、预期实体无缺失，三者同时满足 |
| `needs_human` | 流水线主动要求人工处理的数量，单独统计 |

`runtime_review_pass_rate` 不能替代 `review_pass_rate`。规则 review 只看流水线当前锁住的术语；评测里的 `expected_terms` 来自冻结词库和人工确认，两者不是同一份清单。

## 词库与术语标注

- `expected_terms[].variants` 是词库自带的标准说法。
- `expected_terms[].accepted_variants` 默认空，只允许负责术语的业务同学填写语义等价、可以用于本次验收的说法。
- 不允许为了把分数做高，拿模型实际输出反填 `accepted_variants`。新增说法必须先确认业务语义。
- 短术语出现在长术语里时，如果长术语的标准译法已命中，短术语记 `covered_by_longer`，不重复算严格命中，也不算缺失。

例如 `Lace` 与 `Lace Front` 同时被词库命中，译文使用“前额蕾丝”时，`Lace` 可以算被覆盖；译文只写“蕾丝工艺”、且没有命中 `Lace Front` 时，不能自动放过。

## 人工验收

入站标的每条 `human_review` 预留：

| 字段 | 含义 |
| --- | --- |
| `gold_translation` | 人工确认过的中文参考译文 |
| `verdict` | `send_ready` / `minor_edit` / `not_usable` |
| `reviewer` | 业务审阅人 |
| `reviewed_at` | 审阅日期 |
| `notes` | 错误类型与判定依据 |

真实出站验收集额外要求 `source_text` 与 `sent_text` 成对出现：前者是客服实际写的中文原稿，后者是最终发给客户的外语消息。不能把外语消息反向翻成中文再冒充原稿。

## 数据来源与隐私

- 入站真实消息来自 b2bcs 开放接口。旧导出包含真实客户消息与客服回复，但会话模式混合（`ai`、`human`、`pending_human`、`closed`），不能把所有回复都称为人工客服回复。
- 客户来信本身仍是真实业务语料；用于出站验收的回复必须另行确认由人工发出或经人工审批。
- 原始 `.local/messages.jsonl` 含客户联系方式，不入库。入库评测只保留脱敏后的正文和派生标签。
- `eval_inbound_real.json` 记录源用例哈希，修正人工标签时保留 `legacy_suite`，不要重编历史 ID。

## 已知缺口

- 入站 256 条里英语占 199 条，西语 46 条，法语 7 条，德语 4 条；全量 1356 条有正文的客户来信里检测为德语的有 25 条，清洗后只留下 4 条，德语入站覆盖仍很薄。
- 新增 157 条的 `expected_terms` 是词库自动标注（`notes` 写明“术语自动标注，待业务复核”），不是人工确认过的金标；`human_review` 全部留空。
- 真实出站集目前没有数据，因为 b2bcs 历史记录里没有客服当时的中文原稿；只能从下一批实际使用中采集。
- 词库本身可能有错译。`expected_terms` 依赖词库，所以必须结合人工金标和业务验收，不能把词库命中率当成语义正确率。
- 规则 review 是线上守门规则，不是评测金标；缺少预期术语时，以评测审计结果为准。
