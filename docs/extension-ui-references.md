# WhatsApp 扩展白灰抽屉参考（2026-12-16）

本轮只参考公开项目的侧栏交互并遵循 Ben 指定的 Codex 式方向，没有引入第三方依赖、复制源码或冒充使用 Codex 官方组件；插件仍是仓库内自己的 `extension/content.js`。

| 参考项目 | 看到的做法 | 最终采用 | 许可与边界 |
| --- | --- | --- | --- |
| [lophas/arc-sidebar-chrome](https://github.com/lophas/arc-sidebar-chrome) | 侧边触发器、点击外部收起、离开后自动隐藏 | 默认只露出右侧窄把手；点击展开，不自动收回，也不因点击外部而收起 | GPL-3.0，只借鉴侧边触发器，不复制代码 |
| [tojicb-fushiguro/Chat-Outline](https://github.com/tojicb-fushiguro/Chat-Outline) | 可折叠侧栏与明确的收起按钮 | 展开后面板左侧中间显示与打开把手同款的「收」把手；点击才收起 | MIT |
| [bujue3709/GPT-Conversation-Toolkit](https://github.com/bujue3709/GPT-Conversation-Toolkit) | 窄工具条固定在页面侧边 | 收起时只保留约 32px 宽的垂直「译」把手，不遮住消息气泡 | MIT |
| [iamtushar28/Chatgpt-boost](https://github.com/iamtushar28/Chatgpt-boost) | 轻量侧栏与 Shadow DOM 隔离 | 继续用 Shadow DOM 隔离样式，避免 WhatsApp 页面 CSS 互相污染 | 仓库未声明许可证，只借鉴思路 |
| [NG-KWAN-LOK/sawa-video-tool](https://github.com/NG-KWAN-LOK/sawa-video-tool) | 小入口按需展开侧栏，而不是长期占据页面 | 展开为白灰抽屉，宽度 `clamp(360px, 38vw, 520px)`、高度贴近视口；收起后不占屏 | 仓库未声明许可证，只借鉴思路 |

最终界面按 Ben 指定的 Codex 式信息结构落地：顶部只留「忠实翻译 / 沟通翻译」两个主模式；沟通翻译只有一个连续对话区，上方显示用户消息、AI 回答和可编辑的外语结果，下方固定输入框并常驻目标语言；不再拆分「生成回复 / 问 AI」子工具，不放说明条、空状态占位文案或固定审核标签。对话回答按自然段落显示，不强行套统一列表格式；普通聊天直接回答，只有确实缺信息时才追问。1.3.2 起，语气调整会先看上一轮是 AI 聊天回答还是客户话术草稿——前者改写回答，后者才重出中文定稿并翻译；出稿时可选在译文上方附一句简短说明，定稿或译文没有实际变化时明确解释或给出具体说法。收到后不自动收回，只能点击左侧中间「收」把手收起。配色限定白、灰、黑，错误仅用深灰文字和短暂 toast，不依赖大面积彩色。以上仅记录设计依据，未宣称完成法律审查。
