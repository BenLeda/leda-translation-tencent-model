# WhatsApp 扩展白灰抽屉参考（2026-12-16）

本轮只参考公开项目的侧栏交互并遵循 Ben 指定的 Codex 式方向，没有引入第三方依赖、复制源码或冒充使用 Codex 官方组件；插件仍是仓库内自己的 `extension/content.js`。

| 参考项目 | 看到的做法 | 最终采用 | 许可与边界 |
| --- | --- | --- | --- |
| [lophas/arc-sidebar-chrome](https://github.com/lophas/arc-sidebar-chrome) | 侧边触发器、点击外部收起、离开后自动隐藏 | 默认只露出右侧窄把手；点击展开，不自动收回，也不因点击外部而收起 | GPL-3.0，只借鉴侧边触发器，不复制代码 |
| [tojicb-fushiguro/Chat-Outline](https://github.com/tojicb-fushiguro/Chat-Outline) | 可折叠侧栏与明确的收起按钮 | 展开后面板左侧中间显示与打开把手同款的「收」把手；点击才收起 | MIT |
| [bujue3709/GPT-Conversation-Toolkit](https://github.com/bujue3709/GPT-Conversation-Toolkit) | 窄工具条固定在页面侧边 | 收起时只保留约 32px 宽的垂直「译」把手，不遮住消息气泡 | MIT |
| [iamtushar28/Chatgpt-boost](https://github.com/iamtushar28/Chatgpt-boost) | 轻量侧栏与 Shadow DOM 隔离 | 继续用 Shadow DOM 隔离样式，避免 WhatsApp 页面 CSS 互相污染 | 仓库未声明许可证，只借鉴思路 |
| [NG-KWAN-LOK/sawa-video-tool](https://github.com/NG-KWAN-LOK/sawa-video-tool) | 小入口按需展开侧栏，而不是长期占据页面 | 展开为白灰抽屉，宽度 `clamp(360px, 38vw, 520px)`、高度贴近视口；收起后不占屏 | 仓库未声明许可证，只借鉴思路 |

最终界面按 Ben 指定的 Codex 式信息结构落地：顶部只留「忠实翻译 / 沟通翻译」两个主模式。1.3.4 起，沟通翻译改回豆包/Codex 式自然 AI 对话：下方是自由聊天输入框「和 AI 聊当前对话…」，上方显示用户灰色气泡与 AI 回复，普通问候、提问、看历史或要建议都只做自然回答，不会自动改成客户话术或翻译；只有用户明确要求生成/修改客户回复或出外语译文时，才出现可编辑的译文卡片。客户语言默认自动，目标语言不再默认英文；客户语言仍常驻输入框下方。保留发送图标、白灰配色、不自动收回、只由左侧中间「收」把手收起，也保留差评原因反馈与实际发送文本记录。以上仅记录设计依据，未宣称完成法律审查。

## 自然对话交互参考（2026-12-17）

为避免把所有输入都套进“生成客户回复”，本轮又核对了以下公开实现；只借鉴交互模式，不引入依赖、不复制源码：

| 参考项目 | 可借鉴点 | 本项目采用 |
| --- | --- | --- |
| [NextChat](https://github.com/ChatGPTNextWeb/NextChat/blob/main/app/components/chat.tsx) | 自由输入提交后先追加用户消息，再进入一次模型调用 | 沟通输入默认就是聊天，不隐含“客户回复生成”任务 |
| [LobeChat](https://github.com/lobehub/lobe-chat/blob/canary/src/features/Conversation/store/slices/message/action/sendMessage.ts) | 会话消息按角色完整保留，输入框可恢复历史消息 | 恢复用户灰色气泡 + AI 回复气泡，连续追问沿用同一线程 |
| [LibreChat](https://github.com/danny-avila/LibreChat/blob/main/client/src/components/Chat/Input/ChatForm.tsx) | 只有模型主动进入提问状态才展示结构化追问 | 纯聊天不机械追问；只有明确出稿缺关键事实才追问题 |
| [Cherry Studio](https://github.com/CherryHQ/cherry-studio/blob/main/src/renderer/pages/home/ChatComposerSlot.tsx) | 草稿、追问与队列按当前会话隔离 | 切换聊天清空当前结果；“温柔点/删第二句”只改本线程上一版草稿 |
| [WhatsApp Sales AI Copilot](https://github.com/Employee-Zero/whatsapp-sales-ai-copilot/blob/main/docs/ARCHITECTURE.md) | 明确触发才生成回复、草稿人工检查、发送前做聊天身份校验 | 明确说“帮我回她”才走 Hy-MT 出稿；发送仍由运营人工确认，且继续核验当前聊天身份 |
| [WhatsApp Web AI Assistant](https://github.com/silham/WhatsApp-Web-AI-Assistant/blob/main/content.js) | 生成回复是显式动作，不是普通问候的默认结果 | “你好啊”“历史对话是啥”“客户什么意思”只做自然回答；不同时出现翻译卡 |

不照搬这些项目中的单用途限制：本项目仍保留当前聊天上下文、术语概念提示和 Hy-MT 术语硬锁；自然聊天由 5.6 模型直接判断，只有明确出稿/翻译才进入确定性翻译链路。
