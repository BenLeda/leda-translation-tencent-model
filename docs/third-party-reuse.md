# 第三方项目落地记录（2026-12-16）

本轮只借鉴机制和公开契约，没有把第三方仓库或依赖整包复制进交付仓库。许可证和使用前提逐项记在这里，方便以后升级时复核。

| 仓库（本地审查提交） | 许可证 | 已落地内容 | 暂不采用或后续条件 |
| --- | --- | --- | --- |
| [WAHA](https://github.com/devlikeapro/waha) / `985aa2d` | 根目录 Apache-2.0，但 package 元数据为 UNLICENSED，存在不一致 | `app/whatsapp_context.py` 与 `extension/whatsapp_protocol.js` 按 `{fromMe}_{chatId}_{id}[_{participant}]` 语义重写消息 ID 解析；WAHA 的 caption/media 表示映射成 `media_type`；历史读取用 `GET /api/{session}/chats/{chatId}/messages` 和 `X-Api-Key` | 不复制源码，不嵌入 WAHA 会话引擎；当前产品由人工在已登录的 WhatsApp Web 发送消息，自动发送需单独确认合规和权限。 |
| [Evolution API](https://github.com/evolution-foundation/evolution-api) / `182c255` | Apache-2.0，附加商业使用通知条款 | `app/whatsapp_context.py` 支持 Evolution `key/message/messageTimestamp` 记录、媒体 caption、`POST /chat/findMessages/{instance}` 与 `apikey` 请求头；`POST /v1/whatsapp/webhook` 自动识别其 Webhook 信封 | 不复制源码，不加入 Prisma、队列和自动发送；若商业部署条款需要法务确认，可只使用已实现的通用 Webhook 入口并保持 Evolution 服务独立部署。 |
| [claude-translation-skill](https://github.com/senshinji/claude-translation-skill) / `42d6c8a` | MIT | 采用反编造“双向校验”：既有实体丢失检查，也新增译文新增数字/URL/SKU 的 `entity_added`；review 输出增加 `severity` 与 `evidence` | 不引入多 Agent、文档分块和整段多轮审校，这些不适合高频客服短消息。 |
| [Hy-MT3](https://github.com/Tencent-Hunyuan/Hy-MT3) / `b163a1f` | 代码与 TransRubric 指向 Apache-2.0 | 采用 TransRubric 的严重度思路（`critical / major`），保留具体问题类型和证据，同一根因只在对应规则报一次；线上仍是零成本确定性规则，不把裁判模型接入请求链 | 完整 TransRubric 离线打分待有业务参考译文后再做难例复盘；未在本轮下载权重或产生模型费用。 |
| [Supervertaler Workbench](https://github.com/Supervertaler/Supervertaler-Workbench) / `358ca982` | MIT | 采用“禁用译法挂在概念条目下”的机制：词条可选 `forbidden_translations`，按目标语言读取；review 命中后给确定性替换，`term_forbidden` 可自动修复 | 不复制桌面工作台 UI；运营维护仍走现有词库构建与覆盖脚本。 |
| [DeepTrans Studio](https://github.com/hint-lab/deeptrans-studio) / `b45e039` | MIT | 核对了“一个概念一行、语言/变体/来源挂在下面”的数据模型；本仓库 `glossary.json` 已有 `key + 四语 + variants + source`，因此不重复引入它的数据库 | 暂不接完整审校项目和队列；等术语维护量超过当前脚本容量再迁移管理后台。 |
| [Lara Translate MCP](https://github.com/translated/lara-mcp) / `f8c1dc9` | MIT | 评估了 glossary/TM 工具协议；当前术语查询和锁定已有服务层接口 | 暂不运行 MCP Server，当前调用方需要的是 REST 翻译接口，不是 MCP 工具。 |
| [COMET](https://github.com/Unbabel/COMET) / `499c9e1` | 代码 Apache-2.0；模型许可分别标注 | 评估了句级/系统级分数和 span 严重度口径 | 当前真实出站集没有人工 `reference`，有参考模型 `wmt22-comet-da` 不能直接跑；`wmt22-cometkiwi-da` 和 XCOMET 是非商用许可，未启用。等人工参考译文齐后再做独立离线入口。 |

## 对应验证

- WAHA / Evolution 消息格式、历史请求头、密钥不泄漏：`tests/test_whatsapp_context.py`。
- WhatsApp 消息 ID 三段/参与者/下划线：`tests/test_whatsapp_protocol.py` 和 `node --check`。
- 双向反编造、严重度、禁用译法：`tests/test_review_agent.py`、`tests/test_glossary_alternates.py`。
- 扩展回退与媒体验证：`node --check extension/content.js extension/background.js extension/whatsapp_protocol.js`；真实 WAHA / Evolution 实例仍需部署后再做联调。
