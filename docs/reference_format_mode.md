# 参考格式对照审查模式

参考格式对照审查模式用于同时读取两份 `.docx`：

- 客户论文：需要被检查的论文或报告。
- 参考格式：学校、学院、老师或期刊给出的格式说明、模板或示例文档。

命令示例：

```powershell
$env:PYTHONPATH="src"
python -m thesis_doctor compare --thesis input.docx --reference-format reference.docx --out output/reference_report
```

本模式只做本地格式、结构、样式和编号对照审查，不代写、不降重、不润色正文、不自动改正文、不伪原创、不伪造数据、不伪造参考文献、不规避查重，也不承诺 100% 通过学校审查、盲审或发表。

## 适合的参考格式

更适合自动解析：

- 明确写有 A4、页边距、字体、字号、行距等要求的规范说明。
- 明确写有论文结构顺序的格式说明。
- 明确写有图题、表题、关键词、参考文献编号规则的说明。
- 带有 Word 样式、页面设置和示例段落的模板。

需要人工复核：

- 只有截图或扫描件的格式说明。
- 仅靠视觉排版表达要求、没有文字规则的模板。
- 多套规则混在一起且互相矛盾的文档。
- 学校或期刊有隐藏要求、系统校验要求或人工口头要求的情况。

## 输出文件

`compare` 成功后输出：

- `report.md`
- `report.html`
- `issues.xlsx`
- `summary.json`
- `reference_profile.json`

`reference_profile.json` 只保存从参考格式中提取的规则画像和短 source preview，不保存客户论文全文。`summary.json` 会标记：

- `reference_mode: true`
- `reference_source_file`
- `reference_source_type`
- `reference_rule_count`
- `template_issue_count`
- `unchecked_rule_count`
- `privacy_mode: preview_only`
- `content_saved: false`

## 当前可提取的规则

第一版优先提取和对照：

- A4 页面；
- 25mm 页边距；
- 正文宋体；
- 正文小四；
- 1.5 倍行距；
- 结构顺序；
- 关键词数量 3-5 个；
- 关键词分号分隔；
- 图题置于图下；
- 表题置于表上；
- 图表按章编号形式；
- GB/T 7714 参考文献格式；
- `[J]`、`[M]`、`[D]` 等文献类型标识。

这些规则均为启发式提取结果。报告中的 issue 应理解为“建议人工复核”，不是学校、导师或期刊的最终审查结论。

## 隐私边界

- 客户论文只在本地读取；
- 不上传客户文档；
- 不覆盖原始 `.docx`；
- 报告只保存短 preview、问题类型、位置、建议和统计；
- 不把客户论文全文写入 `report.md`、`report.html`、`issues.xlsx`、`summary.json` 或 `reference_profile.json`；
- 不把真实客户 docx 打包进交付 zip。
## v0.2 精准度增强

参考格式画像现在会额外输出 `reference_kind`、`reference_kind_confidence`、`reference_kind_reasons`，并为每条规则记录 `source_type`、`source_paragraph_index`、`confidence`、`checkability` 和 `limitations`。

`checkability` 分为 `auto`、`partial`、`manual`、`unsupported`。其中 `auto` 表示当前版本可直接用结构化规则检查，`partial` 表示可给出启发式风险提示但仍需人工复核，`manual` 表示只进入人工复核清单，`unsupported` 表示已识别但当前版本暂不支持自动判定。报告中的参考格式 issue 只表示“检测到疑似风险，需要人工复核”，不表示学校、学院、导师或期刊的最终审查结论。

本模式会解析 Word 基础样式继承和常见单位换算，包括 twips/mm、字号半磅/pt、中文字号到 pt 的映射。对于签名、装订、封面颜色、答辩委员会签名页等实体或人工确认事项，只进入人工复核清单，不做自动判定。

## Day 11 验收矩阵与人工复核

Day 11 增加虚构 reference compare case、段落级 effective style 抽样对照，以及 `reference_profile_audit.md`。Audit 文件只保存规则 code、checkability、confidence、limitations 和短 `source_preview`，不保存参考格式全文或论文全文。

`partial`、`manual`、`unsupported` 规则会进入人工复核解释层。复核说明见 `docs/reference_manual_review_guide.md`。

## Day 12 标题样式对照

Day 12 增强了参考格式模式中的标题分级 effective style 对照。工具会从参考格式中抽取论文题目、章标题、一级/二级/三级标题等规则，并对论文中的代表性标题样本做字体、字号、对齐、行距和段前段后风险提示。

当前支持的标题角色包括：

- `thesis_title`
- `chapter_heading`
- `section_heading_level_1`
- `section_heading_level_2`
- `section_heading_level_3`
- `clause_heading`

这些结果仍然是抽样式格式风险提示，不代表学校、学院或导师的最终审查结论。报告只保存短 preview、段落位置、issue code、规则来源短片段和统计信息，不保存论文全文或参考格式全文。
## Day 13 页眉页脚、图表位置与表格边框

Day 13 增加了本地 docx XML 层面的轻量布局检查：

- 读取 `word/settings.xml`、`word/_rels/document.xml.rels`、`word/header*.xml`、`word/footer*.xml`，统计 section、header/footer reference、`PAGE` 域、页码格式和短 preview。
- 读取 `word/document.xml` body 顶层 block 顺序，识别 paragraph/table、drawing/pict、图题候选和表题候选。
- 读取 `w:tblPr/w:tblBorders`，只对显式 left/right border 有线做风险提示；样式继承、真实分页和视觉位置仍进入人工复核。

新增检查仍然只做格式、结构、样式、编号和位置对照。页眉横线、奇偶页页眉内容、前置部分罗马页码、正文页码起始、跨页续表等规则不伪装成确定错误，只进入 manual/partial review。报告和 `reference_profile_audit.md` 只保留结构化 metadata 与短 preview，不保存客户论文全文或参考格式全文。
