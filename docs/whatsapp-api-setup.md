# WhatsApp API 上下文接入步骤

目标：让插件从后端读取最近单聊消息，而不是继续依赖 WhatsApp Web 的页面结构。插件仍把译文插入输入框，由客服确认后手动发送。

## 选择一条路径

- **WAHA**：支持通过 REST 查询聊天消息，也可以把 `message.any` 事件推到本服务。示例使用 `X-Api-Key` 调用 WAHA，使用 `X-Webhook-Token` 接收回调。
- **Evolution API**：通过 `POST /chat/findMessages/{instance}` 查询记录，使用 `apikey` 请求头；Webhook 选择 `messages.upsert`。

两者都只需配置一套。不要把另一个服务的实现拷贝进来。

## 1. 在翻译服务 `.env` 配置

```dotenv
WHATSAPP_PROVIDER=waha
WHATSAPP_API_URL=http://waha:3000
WHATSAPP_API_KEY=<WAHA 或 Evolution 的 API Key>
WHATSAPP_INSTANCE=default
WHATSAPP_WEBHOOK_TOKEN=<单独生成的长随机串>
WHATSAPP_CONTEXT_DB_PATH=data/whatsapp_context.db
WHATSAPP_CONTEXT_RETENTION_DAYS=30
WHATSAPP_CONTEXT_MAX_MESSAGES=500
```

重启翻译服务。`GET /health` 的 `whatsapp_history_provider` 应显示 `waha` 或 `evolution`，`whatsapp_context_ready` 为 `true`。如果只打算接 Webhook、不拉取历史，可以不填 `WHATSAPP_PROVIDER`，但必须填 `WHATSAPP_WEBHOOK_TOKEN` 并在服务端保留上下文数据库。

`data/` 必须像反馈库一样放持久卷，否则重建容器会丢失上下文。上下文默认保留 30 天，每个单聊默认保留最新 500 条，不下载媒体。

## 2. 配 Webhook

回调地址：

```text
https://<翻译服务域名>/v1/whatsapp/webhook
```

WAHA 在会话 Webhook 的 `events` 选 `message.any`（只选 `message` 会遗漏客服自己发出的消息），在 `customHeaders` 加：

```json
{"name":"X-Webhook-Token","value":"<WHATSAPP_WEBHOOK_TOKEN>"}
```

Evolution 将 `messages.upsert` 配到同一地址，并在请求头中放同一个 `X-Webhook-Token`。Webhook 口令不要复用客服 `API_KEYS`，也不要写进脚本或日志。

验收：

1. 在客户端给一个单聊客户发一条文字和一张带 caption 的图片。
2. `POST /v1/whatsapp/webhook` 返回 `{"ok":true,"accepted":...}`；重复投递不增加重复列。
3. 用运营 Key 调：

```text
GET /v1/whatsapp/context?chat_id=15550001@c.us&limit=20
X-API-Key: <运营 Key>
```

返回 `messages` 按时间升序，图片项有 `media_type: "image"`，正文保留 caption。群聊、广播和频道消息不写入。

## 3. 插件切换

插件 1.1.2 会先从当前聊天消息节点解析 `chat_id`（兼容 WAHA 的 `{fromMe}_{chatId}_{id}[_{participant}]` 格式），再调 `/v1/whatsapp/context`。成功就使用后端上下文；未配置、404、超时或返回空时才回退旧的 DOM 抓取。

上线时先重载扩展并刷新 WhatsApp Web，然后按以下顺序验收：

1. 打开一个一对一会话，生成一次沟通翻译，确认后端访问日志里有 `GET /v1/whatsapp/context`。
2. 暂停 WAHA/Evolution 或在测试机清空上下文，确认插件能回退 DOM 并正常生成。
3. 给带 caption 的图片消息生成一次，确认翻译结果不臆测图片里没写出的内容。
4. 切换聊天后再生成，确认结果只使用当前客户上下文。

## 不回传什么

- 翻译服务不调用发送消息接口。
- 不保存原始 Webhook JSON、头像、联系方式列表或媒体二进制。
- `WHATSAPP_API_KEY`、`WHATSAPP_WEBHOOK_TOKEN` 只存在服务器 `.env`，不出现在 Git、报告、浏览器扩展或请求日志里。
