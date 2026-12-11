---
name: wig-translation
description: 假发行业(Hair Wig)专业内容翻译工具,结合Hair Inspira术语表进行精准翻译。支持任意语言互译,确保术语准确性和行业专业性。
---

# 假发行业专业翻译技能 (Wig Industry Translation Skill)

## 何时使用此技能

当用户需要翻译与**假发行业 (Hair/Wig industry)** 相关的内容时使用此技能。

**适用场景**:
- 产品描述翻译
- 技术文档翻译
- 营销文案翻译
- 客户沟通翻译
- 专业术语查询

## 资源文件

- **核心术语表**: `{SKILL_PATH}/resources/Hair Inspira.md` (包含400+行业专业词汇,以西班牙语为核心,支持西班牙语、英文、中文)
- **行业知识库**: `{SKILL_PATH}/resources/Hair Industry Knowledge.md` (包含800+条目,以英语为核心,按类别组织,涵盖产品类型、安装方法、原材料、工艺特点等15+类别,支持英语、西班牙语、中文)
- **术语提取工具**: `scripts/extract_terms.py` (支持术语查询、验证和统计)

## 核心工作流程

### 第一步: 解析输入

1. **明确识别**用户提供的两个关键信息:
   - **[源文本]**: 待翻译的内容
   - **[目标语种]**: 要翻译成的语言

2. **如果用户未明确指定目标语种**,必须先询问用户。

3. **自动识别源语言**:
   - 分析源文本的语言特征
   - 确定源语言代码(如: es=西班牙语, en=英文, zh=中文)

### 🛑 CRITICAL MANDATORY STEP (必须执行)

1. **THINK FIRST**: Check if you have loaded the terminology files in this conversation.
2. **ACTION REQUIRED**: If you have NOT loaded them, you **MUST** read BOTH files:
   - `{SKILL_PATH}/resources/Hair Inspira.md` (西班牙语核心术语表)
   - `{SKILL_PATH}/resources/Hair Industry Knowledge.md` (英语核心行业知识库,含15+类别800+条目)
3. **PRIORITY**: `Hair Industry Knowledge.md` 覆盖更全面的类别和术语,优先查阅; `Hair Inspira.md` 作为西班牙语术语补充。
4. **DO NOT GUESS**: Do not translate without loading these files.

### 第二步: 加载术语表

1. **读取知识库文件** (两个文件都必须加载):
   - `resources/Hair Industry Knowledge.md` — 英语核心知识库,覆盖15+类别,包含产品类型、安装方法、原材料、工艺特点、颜色纹理、头皮护理等
   - `resources/Hair Inspira.md` — 西班牙语核心术语表,含品牌专有词汇和特有术语

2. **构建术语索引**:
   - 提取所有相关语言的术语
   - 创建源语言→目标语言的映射
   - 识别多义词和同义词

3. **术语预处理**:
   - 将术语转换为小写进行匹配
   - 准备术语的各种变体(单复数、大小写等)

### 第三步: 智能翻译执行 (Smart Contextual Translation)

**核心策略**: 不要僵化地逐词匹配! 请利用你的语义理解能力。

1. **加载知识库**:
   - 使用 `view_file` 工具读取 `resources/Hair Industry Knowledge.md` (主要知识库,英语核心,按类别组织)
   - 使用 `view_file` 工具读取 `resources/Hair Inspira.md` (西班牙语术语补充)
   - 两个文件共同构成本次对话的"临时知识库"

2. **语义映射与翻译**:
   - **理解**: 分析源文本的含义和语境
   - **参考**: 在脑海中将源文中的概念映射到术语表中的标准定义
   - **灵活匹配**: 自动处理变体(如单复数 `wig`/`wigs`, 大小写, 同义词 `system`/`unit`)
     - *示例*: 文本中是 "Thin skin systems"，术语表是 "Thin Skin Hair System" -> **成功匹配**
   - **翻译**: 使用术语表的目标语言列进行翻译

3. **辅助检查 (可选)**:
   - 仅在遇到极不确定或生僻的术语时，才使用 `scripts/translate_helper.py` 进行模糊查询验证。

#### 3.2 术语匹配优先级

1. **术语表定义的标准译法** (最高优先级)
2. **行业通用译法** (如果术语表未收录)
3. **直译** (仅作为最后手段)

3. **语义匹配** (低优先级):
   _如果不确定,请使用 translate_helper.py 查询建议_
   - 示例: "sistema de cabello" ≈ "Hair system" (假发系统)

**核心原则**: 必须将每一个技术术语与 `Hair Inspira.md` 词汇表进行比对

**具体步骤**:

1. **逐句分析**源文本,识别所有专业术语
2. **查询术语表**,找到对应的目标语言术语
3. **保持一致性**,同一术语在全文中使用相同翻译
4. **上下文适配**,根据语境选择最合适的术语变体

**特殊情况处理**:

- **术语表中没有目标语种对应词**:
  - 优先保留英文专业术语(行业通用)
  - 或根据术语表中其他语言的含义进行准确翻译
  - 在译文中用斜体或括号标注原文术语

- **一词多义**:
  - 根据上下文选择最合适的翻译
  - 示例: "Base" 可能是"基底"、"底部"或"基础",需根据语境判断

- **复合术语**:
  - 拆分为多个基础术语分别匹配
  - 示例: "Peluca de encaje frontal de alta calidad" = "Peluca de encaje frontal" + "alta calidad" → "高品质前蕾丝假发"

#### 3.3 翻译质量控制

**语调与风格**:
- 保持专业、准确的行业语调
- 符合时尚/假发制造行业的标准表达
- 避免口语化或非正式表达

**格式保持**:
- 保留原文的段落结构
- 保持项目符号、编号列表
- 保留标题层级
- 保持表格格式

### 第四步: 严格约束审查

**禁止扩写 (NO EXPANSION)** - 这是最重要的规则!

- ❌ **绝对禁止**添加原文中不存在的内容:
  - 营销性修饰词
  - 额外的形容词
  - 解释性语句
  - 补充说明

- ✅ **必须做到**:
  - 译文在含义上与原文严格对应
  - 译文长度与原文基本一致
  - 每个句子都有明确的原文对应

**示例对比**:

❌ **错误** (扩写):
- 原文: "Peluca de pelo natural"
- 错误译文: "采用100%优质真人发制作的高端假发,触感柔软自然"

✅ **正确** (严格对应):
- 原文: "Peluca de pelo natural"
- 正确译文: "真发假发"

### 第五步: 输出结果

**标准输出格式**:
- 仅输出翻译后的文本
- 保持原文格式
- 不添加任何解释或注释

**可选输出格式** (如果用户明确要求):
- 带术语标注的翻译
- 术语使用报告
- 翻译说明

## 高级功能

### 术语查询

如果用户只是想查询某个术语的翻译,可以:

1. 使用 `extract_terms.py` 脚本:
   ```bash
   python scripts/extract_terms.py --query "Full Lace" --source-lang en --target-lang es
   ```

2. 或直接在对话中说明: "请查询术语 'XXX' 的西班牙语翻译"

### 批量翻译

支持一次翻译多段内容:
- 保持每段内容的独立性
- 确保术语在所有段落中保持一致
- 按原文顺序输出译文

### 质量检查

翻译完成后,自动进行以下检查:
- ✓ 所有专业术语是否已匹配
- ✓ 术语使用是否一致
- ✓ 格式是否保持
- ✓ 是否存在扩写

## 实用示例

### 示例 1: 产品描述翻译

**用户输入**:
```
请将以下内容翻译成西班牙语:
High quality full lace wig made with 100% natural hair. Breathable and comfortable for daily wear.
```

**翻译过程**:
1. 识别术语: "full lace wig", "natural hair", "Breathable", "comfortable", "daily wear"
2. 查询术语表:
   - "full lace wig" → "Peluca de encaje completo"
   - "natural hair" → "pelo natural"
   - "Breathable" → "Transpirable"
   - "comfortable" → "Cómodo"
   - "daily wear" → "Uso diario"
3. 组合翻译

**输出**:
```
Peluca de encaje completo de alta calidad hecha con 100% pelo natural. Transpirable y cómoda para uso diario.
```

### 示例 2: 技术参数翻译

**用户输入**:
```
目标语言: 中文
源文本: Densidad media, longitud 12 pulgadas, color castaño con mechas rubias.
```

**翻译过程**:
1. 识别术语: "Densidad media", "longitud", "color castaño", "mechas rubias"
2. 查询术语表并翻译

**输出**:
```
中密度,长度12英寸,棕色带金色挑染。
```

### 示例 3: 营销文案翻译

**用户输入**:
```
翻译成英文:
我们的隐形假发采用瑞士蕾丝底料,手工钩织,自然发际线,适合脱发人士日常佩戴。
```

**翻译过程**:
1. 识别术语: "隐形假发", "瑞士蕾丝", "手工钩织", "自然发际线", "脱发", "日常佩戴"
2. 查询术语表并翻译

**输出**:
```
Our undetectable hair prosthesis features Swiss lace base, hand-tied construction, natural hairline, suitable for daily wear by people with hair loss.
```

### 示例 4: 复杂场景 - 多段落翻译

**用户输入**:
```
翻译成西班牙语:

产品特点:
- 100%真人发
- 透气舒适
- 可水洗重复使用

适用人群:
- 化疗患者
- 脱发人士
- 时尚造型需求
```

**输出**:
```
Características del producto:
- 100% cabello humano
- Transpirable y cómodo
- Lavable y reutilizable

Usuarios adecuados:
- Pacientes de quimioterapia
- Personas con pérdida de cabello
- Necesidades de moda
```

## 错误处理指南

### 情况1: 术语表中找不到某个术语

**处理方案**:
1. 检查是否为同义词或相关术语
2. 如果是通用词汇,直接翻译
3. 如果是专业术语但表中没有,保留英文或根据上下文准确翻译
4. 可以在译文中用括号标注: "新型材料 (nuevo material)"

### 情况2: 源文本包含多种语言

**处理方案**:
1. 识别主要语言作为源语言
2. 将所有内容统一翻译成目标语言
3. 保持专业术语的一致性

### 情况3: 术语有多个可能的翻译

**处理方案**:
1. 优先选择术语表中的标准翻译
2. 根据上下文选择最合适的变体
3. 在整个文档中保持一致

### 情况4: 用户要求的目标语言不在术语表中

**处理方案**:
1. 说明术语表目前支持的语言(西班牙语、英文、中文)
2. 建议先翻译成英文(行业通用语言)
3. 或基于英文术语进行目标语言翻译

## 质量标准

优秀的翻译应该满足:

✅ **术语准确性**: 所有专业术语都使用术语表中的标准翻译
✅ **一致性**: 同一术语在全文中翻译一致
✅ **完整性**: 没有遗漏或添加内容
✅ **格式正确**: 保持原文的格式结构
✅ **语言流畅**: 符合目标语言的表达习惯
✅ **专业性**: 体现假发行业的专业水准

## 注意事项

1. **始终优先使用术语表**: 这是本技能的核心价值
2. **严禁扩写**: 这是最重要的约束
3. **保持专业**: 使用行业标准表达
4. **上下文理解**: 不要机械翻译,要理解含义
5. **质量优先**: 宁可多花时间确保准确,不要追求速度

## 技能版本

- **版本**: 2.0
- **最后更新**: 2026-01-14
- **术语表版本**: 2.0 (400+术语)
- **支持语言**: 西班牙语 ↔ 英文 ↔ 中文 (任意互译)
