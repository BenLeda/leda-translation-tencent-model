# Wig Translation Skill

假发行业专业翻译技能 - 基于 Hair Inspira 术语表的精准翻译工具

## 📋 简介

`wig-translation` 是一个专门为假发行业设计的专业翻译技能,结合 Hair Inspira 官方术语表,提供准确、专业的多语言翻译服务。

### 核心特性

- ✅ **专业术语库**: 包含 322+ 假发行业专业术语
- ✅ **多语言支持**: 西班牙语 ↔ 英文 ↔ 中文 (任意互译)
- ✅ **智能匹配**: 自动识别和匹配专业术语
- ✅ **严格约束**: 禁止扩写,确保翻译准确对应
- ✅ **辅助工具**: 提供术语查询、验证和翻译辅助工具

## 🚀 快速开始

### 基本使用

在对话中提及此技能即可使用:

```
@wig-translation 请将以下内容翻译成西班牙语:
High quality full lace wig made with natural hair.
```

### 术语查询

查询单个术语的翻译:

```bash
python scripts/extract_terms.py --query "Full Lace" --source-lang en --target-lang es
```

### 文本分析

分析文本中包含的专业术语:

```bash
python scripts/translate_helper.py --text "Peluca de encaje completo" --source-lang es --target-lang zh
```

### 术语表验证

验证术语表的完整性:

```bash
python scripts/validate_terms.py
```

## 📁 文件结构

```
wig-translation/
├── SKILL.md                              # 技能核心指令文档
├── README.md                             # 本文件
├── resources/
│   ├── Hair Inspira.md                   # 西班牙语核心术语表 (400+ 术语,西班牙语/英文/中文)
│   └── Hair Industry Knowledge.md        # 行业知识库 (800+ 条目,英语核心,15+类别)
└── scripts/
    ├── extract_terms.py        # 术语提取工具
    ├── validate_terms.py       # 术语验证工具
    └── translate_helper.py     # 翻译辅助工具
```

## 🛠️ 工具说明

### 1. extract_terms.py - 术语提取工具

**功能**:
- 从 Markdown 表格中提取多语言术语
- 创建术语索引和反向查询
- 提供统计信息
- 验证术语表

**使用方法**:

```bash
# 基本提取
python scripts/extract_terms.py

# 启用调试模式
python scripts/extract_terms.py --debug

# 查询术语
python scripts/extract_terms.py --query "Peluca" --source-lang es --target-lang en

# 显示统计信息
python scripts/extract_terms.py --stats

# 验证术语表
python scripts/extract_terms.py --validate
```

### 2. validate_terms.py - 术语验证工具

**功能**:
- 验证术语表完整性
- 检查缺失的翻译
- 识别重复术语
- 生成验证报告

**使用方法**:

```bash
# 生成验证报告
python scripts/validate_terms.py

# JSON 格式输出
python scripts/validate_terms.py --json

# 启用调试模式
python scripts/validate_terms.py --debug
```

### 3. translate_helper.py - 翻译辅助工具

**功能**:
- 单个术语查询
- 批量术语查询
- 文本中术语识别
- 生成翻译建议

**使用方法**:

```bash
# 查询单个术语
python scripts/translate_helper.py --query "Wig" --source-lang en --target-lang zh

# 分析文本中的术语
python scripts/translate_helper.py --text "Peluca de pelo natural transpirable" --source-lang es --target-lang en

# 批量查询
python scripts/translate_helper.py --batch "Wig,Hairpiece,Toupee" --source-lang en --target-lang es

# JSON 格式输出
python scripts/translate_helper.py --query "Peluca" --source-lang es --json
```

## 📖 术语表说明

### Hair Inspira.md (西班牙语核心术语表)

以西班牙语为核心,包含假发行业品牌专有术语和常用词汇,适合西班牙语场景翻译。

### Hair Industry Knowledge.md (行业知识库)

以英语为核心,按类别组织,涵盖:

1. **产品类型** (30+ 术语): Clip-in、Tape-in、Weft、假发等
2. **安装方法** (25+ 术语): 缝制、粘合、珠链等安装工艺
3. **原材料** (30+ 术语): 处女发、瑞米发、合成纤维等
4. **工艺特点** (20+ 术语): 手工钩织、机织、注射等工艺
5. **头发密度/曲度/颜色** (40+ 术语): 密度等级、卷曲类型、色号等
6. **基底类型及构造** (30+ 术语): 蕾丝、皮肤底、单丝等
7. **发片尺寸与规格** (20+ 术语): 尺寸、重量、厚度等
8. **头皮护理** (15+ 术语): 护理产品和操作
9. **脱发类型** (15+ 术语): 各类脱发病症
10. **护理与维护** (30+ 术语): 洗护、造型、存放
11. **专业服务与人员** (25+ 术语): 服务类型和专业人员
12. **客户与销售** (20+ 术语): 客户类型、销售渠道
13. **工具与设备** (20+ 术语): 行业工具和设备
14. **教育培训** (15+ 术语): 课程、认证等
15. **其他** (80+ 术语): 活动场景、特殊术语等

## 💡 使用示例

### 示例 1: 产品描述翻译

**输入**:
```
翻译成西班牙语:
High quality full lace wig made with 100% natural hair. 
Breathable and comfortable for daily wear.
```

**输出**:
```
Peluca de encaje completo de alta calidad hecha con 100% pelo natural. 
Transpirable y cómoda para uso diario.
```

### 示例 2: 技术参数翻译

**输入**:
```
目标语言: 中文
源文本: Densidad media, longitud 12 pulgadas, color castaño con mechas rubias.
```

**输出**:
```
中密度,长度12英寸,棕色带金色挑染。
```

### 示例 3: 营销文案翻译

**输入**:
```
翻译成英文:
我们的隐形假发采用瑞士蕾丝底料,手工钩织,自然发际线,适合脱发人士日常佩戴。
```

**输出**:
```
Our undetectable hair prosthesis features Swiss lace base, hand-tied construction, 
natural hairline, suitable for daily wear by people with hair loss.
```

## 🎯 翻译原则

### 核心约束

1. **禁止扩写**: 严禁添加原文中不存在的内容
2. **术语一致性**: 必须严格遵守术语表中的定义
3. **格式保持**: 保持原文的格式结构
4. **专业性**: 使用行业标准表达

### 质量标准

优秀的翻译应该满足:

- ✅ **术语准确性**: 所有专业术语都使用术语表中的标准翻译
- ✅ **一致性**: 同一术语在全文中翻译一致
- ✅ **完整性**: 没有遗漏或添加内容
- ✅ **格式正确**: 保持原文的格式结构
- ✅ **语言流畅**: 符合目标语言的表达习惯
- ✅ **专业性**: 体现假发行业的专业水准

## 🔧 术语表维护

### 添加新术语

1. 编辑 `resources/Hair Inspira.md`
2. 在相应类别的表格中添加新行
3. 确保包含所有支持语言的翻译
4. 运行验证工具检查:
   ```bash
   python scripts/validate_terms.py
   ```

### 术语表格式

```markdown
| 西班牙语 | 英文 | 中文 |
| -------- | ---- | ---- |
| Término  | Term | 术语 |
```

## 📊 统计信息

- **总术语数**: 1200+（两个知识库合计）
- **支持语言**: 3 (英语、西班牙语、中文)
- **覆盖类别**: 15+ 个主要类别
- **知识库**: Hair Inspira.md (西班牙语核心,400+) + Hair Industry Knowledge.md (英语核心,800+)

## 🤝 贡献指南

欢迎贡献新的术语或改进现有翻译:

1. 确保术语来源可靠(优先使用行业标准或官方资料)
2. 提供所有支持语言的翻译
3. 在相应类别中添加术语
4. 运行验证工具确保格式正确

## 📝 版本信息

- **Skill 版本**: 2.1
- **术语表版本**: 2.1
- **最后更新**: 2026-03-13
- **维护者**: Antigravity AI

## 📄 许可说明

本技能中的术语来源于 Hair Inspira 公开网站内容,仅供学习和专业参考使用。

---

**需要帮助?** 查看 `SKILL.md` 获取详细的使用指导和更多示例。
