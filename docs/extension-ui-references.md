# WhatsApp 扩展紧凑界面参考（2026-12-16）

本轮只参考公开项目的交互方式和仓库许可状态，没有引入第三方依赖或复制源码；当前插件仍是仓库内自己的 `extension/content.js`。

| 参考项目 | 看到的做法 | 本轮采用 | 许可与边界 |
| --- | --- | --- | --- |
| [lophas/arc-sidebar-chrome](https://github.com/lophas/arc-sidebar-chrome) | 侧边触发器、点击外部收起、离开后自动隐藏 | 默认只露出右侧窄把手；点击展开，12 秒无操作自动收边，点击面板外立即收起 | GPL-3.0，只借鉴交互，不复制代码 |
| [tojicb-fushiguro/Chat-Outline](https://github.com/tojicb-fushiguro/Chat-Outline) | 可折叠侧栏与明确的收起按钮 | 面板右上角保留收起按钮，并增加图钉固定，查看长结果时不会被收起 | MIT |
| [bujue3709/GPT-Conversation-Toolkit](https://github.com/bujue3709/GPT-Conversation-Toolkit) | 窄工具条固定在页面侧边 | 使用约 36px 宽的垂直「译」把手，收起时不遮挡消息气泡 | MIT |
| [iamtushar28/Chatgpt-boost](https://github.com/iamtushar28/Chatgpt-boost) | 轻量侧栏与 Shadow DOM 隔离 | 继续用 Shadow DOM 隔离样式，避免 WhatsApp 页面 CSS 互相污染 | 仓库未声明许可证，只借鉴思路 |
| [NG-KWAN-LOK/sawa-video-tool](https://github.com/NG-KWAN-LOK/sawa-video-tool) | 小入口按需展开侧栏，而不是长期占据页面 | 展开后限制为 `min(306px, 100vw - 48px)` 与 `min(68vh, 560px)`；反馈和继续修改默认折叠 | 仓库未声明许可证，只借鉴思路 |

最终界面只保留两个主模式：蓝色「忠实翻译」和绿色「沟通翻译」。「问 AI」属于沟通翻译内部的子工具，与绿色「生成回复」并列，并用自己的紫色标识；切换聊天时清空沟通记录和结果。以上仅记录设计依据，未宣称完成法律审查。
