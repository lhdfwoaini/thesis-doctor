# Issue Code 词典

所有 issue code 都只表示格式体检或结构一致性提示，不是学术质量判断。本项目不代写、不降重、不润色正文、不伪原创、不伪造数据、不伪造参考文献，也不承诺通过查重、盲审或发表。

## 解析

| Code | 建议级别 | 含义 | 人工复核方式 | 可能误报 |
| --- | --- | --- | --- | --- |
| DOCX_PARSE_WARNING | info | 读取 docx 时出现非致命提示。 | 检查文档是否能被 Word/WPS 正常打开，报告统计是否明显异常。 | 特殊模板、兼容模式或非标准 XML 可能触发。 |

## 通用

| Code | 建议级别 | 含义 | 人工复核方式 | 可能误报 |
| --- | --- | --- | --- | --- |
| EMPTY_PARAGRAPH_TOO_MANY | warning | 空段落数量偏多。 | 检查是否用大量空行控制排版。 | 扉页、目录或模板占位可能需要空行。 |

## 字体字号与段落格式

| Code | 建议级别 | 含义 | 人工复核方式 | 可能误报 |
| --- | --- | --- | --- | --- |
| BODY_ALIGNMENT_MISMATCH_BY_REFERENCE | P2 | 正文段落疑似未按参考格式设置为两端对齐。 | 在 Word/WPS 中核对正文段落对齐方式，尤其是正文样式继承结果。 | 特殊段落、列表、公式说明或模板兼容模式可能导致 XML 与视觉显示不一致。 |
| BODY_FIRST_LINE_INDENT_MISMATCH_BY_REFERENCE | P2 | 正文段落首行缩进疑似不符合参考格式要求。 | 核对正文样式的首行缩进是否为 2 字符或学校要求值。 | Word 字符缩进、磅值缩进和 WPS 兼容显示可能存在差异。 |
| BODY_LEFT_RIGHT_INDENT_MISMATCH_BY_REFERENCE | P2 | 正文段落左右缩进疑似不符合参考格式要求。 | 核对正文段落左右缩进是否为 0，排除引用块、列表或特殊说明段。 | 特殊格式段落可能需要额外缩进。 |
| BODY_CN_FONT_MISMATCH_BY_REFERENCE | P2 | 正文中文字体疑似不符合参考格式要求。 | 核对正文中文字体 eastAsia 设置及 Word/WPS 实际显示。 | 主题字体、样式继承或 WPS 兼容可能导致 XML 字体与显示字体不同。 |
| BODY_LATIN_FONT_MISMATCH_BY_REFERENCE | P2 | 正文英文、数字或符号字体疑似不符合参考格式要求。 | 核对 ascii/hAnsi 字体是否为 Times New Roman 或学校要求字体。 | 混合 run、主题字体或局部公式符号可能需要人工判断。 |
| BODY_SIZE_MISMATCH_BY_REFERENCE | P1/P2 | 正文字号疑似不符合参考格式要求。 | 核对正文样式字号是否符合参考格式，例如小四为 12pt。 | 样式继承、局部强调或模板默认字号可能造成抽样提示。 |
| FIGURE_CAPTION_FONT_MISMATCH_BY_REFERENCE | P2 | 图题中文字体疑似不符合参考格式要求。 | 核对图题段落字体，重点看图号和图名。 | 图题含英文、编号或混合 run 时需要人工复核。 |
| FIGURE_CAPTION_SIZE_MISMATCH_BY_REFERENCE | P2 | 图题字号疑似不符合参考格式要求。 | 核对图题段落字号，例如五号为 10.5pt。 | 局部 run 或样式继承可能导致自动判断不稳定。 |
| TABLE_CAPTION_FONT_MISMATCH_BY_REFERENCE | P2 | 表题中文字体疑似不符合参考格式要求。 | 核对表题段落字体，重点看表序和表名。 | 表题含英文、编号或混合 run 时需要人工复核。 |
| TABLE_CAPTION_SIZE_MISMATCH_BY_REFERENCE | P2 | 表题字号疑似不符合参考格式要求。 | 核对表题段落字号，例如五号为 10.5pt。 | 局部 run 或样式继承可能导致自动判断不稳定。 |

## 标题

| Code | 建议级别 | 含义 | 人工复核方式 | 可能误报 |
| --- | --- | --- | --- | --- |
| HEADING_LEVEL_JUMP | warning | 标题编号疑似跳级。 | 对照目录和学校模板确认父级标题是否缺失。 | 摘要、附录或模板章节可能采用特殊编号。 |
| HEADING_NUMBER_DUPLICATE | warning | 标题编号疑似重复。 | 检查重复编号是否属于不同章节或误设标题样式。 | 图表目录、目录页可能重复显示标题。 |
| HEADING_NUMBER_ORDER_SUSPECT | info | 标题编号顺序疑似异常。 | 人工确认章节顺序是否符合模板。 | 附录、补充材料可能有独立编号规则。 |
| HEADING_TOO_LONG | info | 标题候选文本过长。 | 判断该段是否真的应该是标题。 | 长标题或摘要标题可能偏长。 |
| HEADING_MISSING | warning | 未检测到明确编号标题。 | 确认文档是否使用 Word 标题样式或常见编号。 | 无编号短报告可能正常。 |

## 摘要关键词

| Code | 建议级别 | 含义 | 人工复核方式 | 可能误报 |
| --- | --- | --- | --- | --- |
| ABSTRACT_MISSING | warning | 未检测到摘要或 Abstract。 | 检查模板是否要求摘要。 | 课程报告或短稿可能不要求摘要。 |
| KEYWORDS_MISSING | warning | 检测到摘要但未检测到关键词。 | 检查摘要后是否有关键词或 Keywords。 | 个别模板不要求关键词。 |
| KEYWORDS_BEFORE_ABSTRACT | info | 关键词疑似出现在摘要前。 | 检查摘要和关键词顺序。 | 英文摘要、双语摘要可能采用特殊结构。 |
| ABSTRACT_KEYWORDS_TOO_FAR | info | 摘要与关键词距离较远。 | 检查中间是否混入正文、空段或目录。 | 摘要较长时可能正常。 |

## 图题

| Code | 建议级别 | 含义 | 人工复核方式 | 可能误报 |
| --- | --- | --- | --- | --- |
| FIGURE_CAPTION_NOT_FOUND | info | 未检测到图题候选。 | 若文档含图片，检查图题格式是否类似“图1”或 “Figure 1”。 | 无图片文档可忽略。 |
| FIGURE_CAPTION_DUPLICATE | warning | 图题编号疑似重复。 | 检查重复编号是否需要调整。 | 分章节编号与全文编号混用可能误报。 |
| FIGURE_CAPTION_ORDER_SUSPECT | info | 图题编号疑似倒序。 | 检查图题出现顺序。 | 附录或跨章节编号可能正常。 |
| FIGURE_CAPTION_SEQUENCE_GAP | info | 图题编号疑似跳号。 | 检查是否缺图、删图后未更新编号。 | 学校允许非连续编号时可忽略。 |
| FIGURE_CAPTION_STYLE_SUSPECT | info | 图题长度或样式疑似异常。 | 检查是否只有编号或图题过长。 | 长图题、英文图题可能触发。 |

## 表题

| Code | 建议级别 | 含义 | 人工复核方式 | 可能误报 |
| --- | --- | --- | --- | --- |
| TABLE_CAPTION_NOT_FOUND | info | 未检测到表题候选。 | 若文档含表，检查表题格式是否类似“表1”或 “Table 1”。 | 无表格文档可忽略。 |
| TABLE_CAPTION_DUPLICATE | warning | 表题编号疑似重复。 | 检查重复编号是否需要调整。 | 分章节编号与全文编号混用可能误报。 |
| TABLE_CAPTION_ORDER_SUSPECT | info | 表题编号疑似倒序。 | 检查表题出现顺序。 | 附录或跨章节编号可能正常。 |
| TABLE_CAPTION_SEQUENCE_GAP | info | 表题编号疑似跳号。 | 检查是否缺表、删表后未更新编号。 | 学校允许非连续编号时可忽略。 |
| TABLE_WITHOUT_CAPTION | warning | 检测到表格但未检测到表题。 | 检查表格附近是否有表题。 | 表格用于封面、签名页、目录布局时可能误报。 |
| TABLE_CAPTION_STYLE_SUSPECT | info | 表题长度或样式疑似异常。 | 检查是否只有编号或表题过长。 | 长表题、英文表题可能触发。 |

## 参考文献

| Code | 建议级别 | 含义 | 人工复核方式 | 可能误报 |
| --- | --- | --- | --- | --- |
| REFERENCE_SECTION_MISSING | warning | 未检测到参考文献区标题。 | 检查是否使用“参考文献”或 References 标题。 | 无参考文献要求的报告可忽略。 |
| REFERENCE_SECTION_ORDER_SUSPECT | info | 参考文献区位置疑似异常。 | 检查它是否出现在摘要、关键词或正文之前。 | 模板示例、目录页可能误报。 |
| REFERENCE_SECTION_TOO_EARLY | info | 参考文献区出现过早。 | 确认文档结构是否正常。 | 短报告、模板前置说明可能触发。 |
| REFERENCE_ITEM_NOT_FOUND | warning | 找到参考文献标题但未找到编号条目。 | 检查条目是否使用 [1]、1. 等编号形式。 | 作者年份制可能误报。 |
| REFERENCE_NUMBER_DUPLICATE | warning | 参考文献编号重复。 | 检查参考文献列表编号。 | 多列表或附录参考文献可能触发。 |
| REFERENCE_NUMBER_SEQUENCE_GAP | info | 参考文献编号疑似跳号。 | 检查是否删文献后未更新编号。 | 分组参考文献可能正常。 |
| REFERENCE_NUMBER_ORDER_SUSPECT | info | 参考文献编号疑似倒序。 | 检查参考文献列表排序。 | 非编号制或分组编号可能误报。 |
| REFERENCE_NUMBER_START_SUSPECT | info | 参考文献编号不是从 1 开始。 | 检查模板是否要求从 [1] 开始。 | 接续编号、章节编号可能正常。 |

## 正文引用

| Code | 建议级别 | 含义 | 人工复核方式 | 可能误报 |
| --- | --- | --- | --- | --- |
| CITATION_NOT_FOUND | warning | 有参考文献条目但未检测到正文编号引用。 | 检查正文是否使用 [1] 或 [1-3] 等形式。 | 作者年份制可能误报。 |
| CITATION_WITHOUT_REFERENCE_ITEM | warning | 正文引用编号找不到对应参考文献条目。 | 检查参考文献列表是否缺号。 | 公式编号、脚注编号可能被误识别。 |
| CITATION_NUMBER_OUT_OF_RANGE | warning | 正文引用编号超出参考文献编号范围。 | 检查引用编号和参考文献列表编号。 | 章节号或其他方括号编号可能误报。 |
| REFERENCE_ITEM_UNCITED | info | 参考文献条目未被正文编号引用检测到。 | 检查该文献是否确实未引用。 | 作者年份制或脚注制可能误报。 |

## 图表交叉引用

| Code | 建议级别 | 含义 | 人工复核方式 | 可能误报 |
| --- | --- | --- | --- | --- |
| FIGURE_REFERENCE_WITHOUT_CAPTION | warning | 正文提到某图号但未检测到对应图题。 | 检查该图题是否存在且编号一致。 | 普通文字里的“图1”可能被识别。 |
| FIGURE_CAPTION_UNREFERENCED | info | 检测到图题但未检测到正文引用。 | 检查图是否应在正文中引用。 | 图题在目录或附录中可能正常。 |
| TABLE_REFERENCE_WITHOUT_CAPTION | warning | 正文提到某表号但未检测到对应表题。 | 检查该表题是否存在且编号一致。 | 普通文字里的“表1”可能被识别。 |
| TABLE_CAPTION_UNREFERENCED | info | 检测到表题但未检测到正文引用。 | 检查表是否应在正文中引用。 | 表题在目录或附录中可能正常。 |
## 参考格式对照模式（v0.2）

| Code | 建议级别 | 含义 | 人工复核方式 | 可能误报 |
| --- | --- | --- | --- | --- |
| REFERENCE_KIND_DETECTED | info | 已识别参考格式文档类型，如规范说明型、样例模板型或混合型。| 查看 `reference_profile.json` 的 reference_kind、confidence 和 reasons。| 启发式分类，混合模板可能需要人工确认。|
| REFERENCE_RULE_LOW_CONFIDENCE | info | 某条参考格式规则证据不足或置信度较低。| 回到 reference profile 的 source_preview 对照原参考格式。| 扫描版、格式混杂或表述模糊会降低置信度。|
| REFERENCE_RULE_MANUAL_ONLY | info | 识别到只能人工核对的参考格式要求。| 人工检查签名、装订、封面、特殊页面等要求。| 自动工具无法判断实体交付或隐藏版式要求。|
| PAGE_SIZE_MISMATCH_BY_REFERENCE | warning | 论文页面尺寸疑似不符合参考格式要求。| 在 Word 页面设置中核对纸张大小。| 特殊提交版本可能不要求完整 A4 设置。|
| PAGE_MARGIN_MISMATCH_BY_REFERENCE | warning | 论文页边距疑似不符合参考格式要求。| 在 Word 页面设置中核对上下左右边距。| 多节文档、封面或附录可能使用不同边距。|
| BODY_FONT_MISMATCH_BY_REFERENCE | info | 正文字体疑似不符合参考格式。| 抽查正文段落有效样式和直接格式。| Word 样式继承或局部直接格式可能导致误报。|
| BODY_SIZE_MISMATCH_BY_REFERENCE | info | 正文字号疑似不符合参考格式。| 抽查正文段落字号是否接近要求。| 不同模板可能对中英文、公式、表格文字另有规定。|
| BODY_LINE_SPACING_MISMATCH_BY_REFERENCE | info | 正文行距疑似不符合参考格式。| 抽查正文段落行距和段落样式。| 部分段落或列表可能允许特殊行距。|
| BODY_PARAGRAPH_SPACING_MISMATCH_BY_REFERENCE | info | 正文段前段后间距疑似不符合参考格式。| 检查正文段落样式的段前段后设置。| 标题、图表、公式附近可能有例外。|
| HEADING_STYLE_MISMATCH_BY_REFERENCE | info | 标题样式疑似不符合参考格式。| 对照章、节、小节标题的字体字号和对齐方式。| 标题层级识别依赖启发式判断。|
| REQUIRED_SECTION_MISSING_BY_REFERENCE | warning | 参考格式要求的结构章节未在论文预览中检测到。| 根据客户提交范围确认该章节是否必须存在。| 客户可能只提交正文稿，不包含封面或声明页。|
| CONDITIONAL_SECTION_NEEDS_MANUAL_REVIEW | info | 参考格式包含条件性章节，需要人工确认是否适用。| 对照学校要求、论文类型和客户提交范围。| 条件性页面不应直接当作缺失错误。|
| KEYWORDS_COUNT_MISMATCH_BY_REFERENCE | info | 关键词数量疑似不符合参考格式。| 核对中英文摘要下关键词数量。| 英文关键词、专业名词组合可能影响分割。|
| KEYWORDS_SEPARATOR_MISMATCH_BY_REFERENCE | info | 关键词分隔符疑似不符合参考格式。| 检查是否使用分号等指定分隔符。| 标点全角半角混用可能误报。|
| KEYWORDS_END_PUNCTUATION_BY_REFERENCE | info | 关键词末尾标点疑似不符合参考格式。| 检查最后一个关键词后是否有句号或分号。| 模板可能允许中英文不同标点。|
| FIGURE_CAPTION_SPACE_MISMATCH_BY_REFERENCE | info | 图号和图名之间空格疑似不符合参考格式。| 抽查图题编号后是否空一格。| OCR 或特殊空格可能无法准确识别。|
| FIGURE_CAPTION_END_PUNCTUATION_BY_REFERENCE | info | 图题末尾标点疑似不符合参考格式。| 抽查图题末尾是否多出标点。| 英文图题可能另有规范。|
| TABLE_CAPTION_SPACE_MISMATCH_BY_REFERENCE | info | 表序和表名之间空格疑似不符合参考格式。| 抽查表题编号后是否空一格。| 表格标题换行可能影响识别。|
| TABLE_CAPTION_END_PUNCTUATION_BY_REFERENCE | info | 表题末尾标点疑似不符合参考格式。| 抽查表题末尾是否多出标点。| 表题含注释时可能需要人工判断。|
| FORMULA_NUMBER_PATTERN_BY_REFERENCE | info | 公式编号形式疑似不符合参考格式。| 人工核对公式编号是否按章编号。| 当前版本公式对象解析有限。|
| REFERENCE_MARK_PATTERN_BY_REFERENCE | info | 正文引用标注形式疑似不符合参考格式。| 核对正文引用是否使用指定编号形式。| 公式编号、脚注编号可能被误识别。|
| REFERENCE_TYPE_MARK_MISSING_BY_REFERENCE | info | 参考文献条目缺少 [J]/[M]/[D] 等类型标识。| 抽查参考文献列表条目。| 作者年制或特殊标准可能不要求类型标识。|
| REFERENCE_PUNCTUATION_STYLE_SUSPECT_BY_REFERENCE | info | 参考文献标点风格疑似不统一。| 按学校或期刊参考文献规范人工复核。| 当前版本不联网核验文献真实性或完整性。|

## Reference Format Cases And Style (Day 11)

| Code | Level | Meaning | Manual review method | Possible false positive |
| --- | --- | --- | --- | --- |
| BODY_EFFECTIVE_FONT_MISMATCH_BY_REFERENCE_SAMPLE | info | Sampled body paragraphs may use a font different from the reference profile. | Check body paragraph effective styles in Word/WPS. | Local direct formatting or mixed Chinese/English fonts may require human judgment. |
| BODY_EFFECTIVE_SIZE_MISMATCH_BY_REFERENCE_SAMPLE | info | Sampled body paragraphs may use a size different from the reference profile. | Check representative body paragraphs and exceptions such as tables or captions. | Special paragraphs may intentionally use smaller text. |
| BODY_EFFECTIVE_LINE_SPACING_MISMATCH_BY_REFERENCE_SAMPLE | info | Sampled body paragraphs may use line spacing different from the reference profile. | Check paragraph style and direct paragraph formatting. | Lists, captions, and formulas may have allowed exceptions. |
| BODY_PARAGRAPH_SPACING_MISMATCH_BY_REFERENCE_SAMPLE | info | Sampled body paragraphs may have unexpected before/after spacing. | Check body style spacing and local overrides. | Headings and blocks around figures/tables may differ intentionally. |
| CHAPTER_HEADING_STYLE_MISMATCH_BY_REFERENCE | info | Chapter heading style may differ from the reference profile. | Check font, size, bold, and alignment for chapter headings. | Heading role detection is heuristic. |
| SECTION_HEADING_STYLE_MISMATCH_BY_REFERENCE | info | Section heading style may differ from the reference profile. | Check first, second, and third-level headings manually. | Unnumbered headings or appendices may use different rules. |
| HEADING_ALIGNMENT_MISMATCH_BY_REFERENCE | info | Heading alignment may differ from the reference profile. | Check rendered heading alignment in Word/WPS. | Template-specific exceptions may be allowed. |
| REFERENCE_STYLE_RULE_PARTIAL_CHECK | info | A reference-format rule is only partially machine-checkable. | Review the source preview and rendered document manually. | Heuristic extraction may be incomplete. |
| REFERENCE_STYLE_RULE_MANUAL_REVIEW | info | A reference-format rule requires human review. | Check signatures, cover pages, binding, confidentiality, or policy requirements manually. | Not an error; it is a review reminder. |
| REFERENCE_STYLE_RULE_UNSUPPORTED | info | A recognized reference-format rule is not supported by the current checker. | Confirm the item manually and decide whether future automation is needed. | The rule may not apply to the submitted thesis type. |
| REFERENCE_PROFILE_EXTRACTION_LOW_CONFIDENCE | info | A profile rule has low extraction confidence. | Compare the short source preview with the original reference-format document. | Scanned, complex, or ambiguous rules may reduce confidence. |
| REFERENCE_COMPARE_CASE_EXPECTATION_MISMATCH | info | A generated fictional validation case did not trigger the expected issue pattern. | Inspect the generated case, reference profile, and comparator rule. | Validation cases are synthetic and may need adjustment. |

## Heading Style By Reference (Day 12)

| Code | Level | Meaning | Manual review method | Privacy note |
| --- | --- | --- | --- | --- |
| THESIS_TITLE_STYLE_MISMATCH_BY_REFERENCE_SAMPLE | info | Sampled thesis title font or size may differ from the reference format. | Open the thesis in Word/WPS and compare the title font and size against the school reference format. | Only a short title preview and style summary are stored. |
| THESIS_TITLE_ALIGNMENT_MISMATCH_BY_REFERENCE_SAMPLE | info | Sampled thesis title alignment may differ from the reference format. | Confirm whether the title is centered as required by the reference format. | The original thesis docx is not copied into reports or delivery packages. |
| CHAPTER_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE | info | Sampled chapter heading font or size may differ from the reference format. | Review chapter headings, especially font family and Chinese size. | Evidence uses short preview only. |
| CHAPTER_HEADING_ALIGNMENT_MISMATCH_BY_REFERENCE_SAMPLE | info | Sampled chapter heading alignment may differ from the reference format. | Check rendered chapter heading alignment in Word/WPS. | No full paragraph text is saved. |
| CHAPTER_HEADING_LINE_SPACING_MISMATCH_BY_REFERENCE_SAMPLE | info | Sampled chapter heading line spacing may differ from the reference format. | Check line spacing in paragraph settings. | Only style values and short previews are stored. |
| CHAPTER_HEADING_PARAGRAPH_SPACING_MISMATCH_BY_REFERENCE_SAMPLE | info | Sampled chapter heading before/after spacing may differ from the reference format. | Check paragraph before/after spacing in Word/WPS. | No original docx is packaged. |
| CHAPTER_HEADING_TOO_LONG_BY_REFERENCE | info | Chapter heading text may exceed the reference-format length guidance. | Confirm whether the heading should be shortened or whether the rule does not apply. | The checker stores only a truncated preview. |
| CHAPTER_HEADING_PUNCTUATION_SUSPECT_BY_REFERENCE | info | Chapter heading may contain punctuation where the reference format discourages it. | Confirm punctuation rules against the school guide. | No full thesis text is saved. |
| SECTION1_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE | info | Sampled first-level section heading font or size may differ from the reference format. | Review first-level section headings such as `1.1 ...`. | Evidence is preview-only. |
| SECTION1_HEADING_ALIGNMENT_MISMATCH_BY_REFERENCE_SAMPLE | info | Sampled first-level section heading alignment may differ from the reference format. | Confirm whether first-level section headings should be left-aligned. | No full paragraph text is saved. |
| SECTION1_HEADING_NUMBER_PATTERN_MISMATCH_BY_REFERENCE | info | First-level section heading numbering may not match the expected pattern. | Check whether headings use the required `1.1` style numbering. | Only short previews are stored. |
| SECTION2_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE | info | Sampled second-level section heading font or size may differ from the reference format. | Review second-level section headings such as `1.1.1 ...`. | Evidence is preview-only. |
| SECTION2_HEADING_ALIGNMENT_MISMATCH_BY_REFERENCE_SAMPLE | info | Sampled second-level section heading alignment may differ from the reference format. | Confirm rendered alignment in Word/WPS. | No original docx is included in delivery packages. |
| SECTION2_HEADING_NUMBER_PATTERN_MISMATCH_BY_REFERENCE | info | Second-level section heading numbering may not match the expected pattern. | Check whether headings use the required `1.1.1` style numbering. | Only short previews are stored. |
| SECTION3_HEADING_STYLE_MISMATCH_BY_REFERENCE_SAMPLE | info | Sampled third-level or clause heading font or size may differ from the reference format. | Review third-level headings and clause headings manually. | Evidence is preview-only. |
| SECTION3_HEADING_ALIGNMENT_MISMATCH_BY_REFERENCE_SAMPLE | info | Sampled third-level or clause heading alignment may differ from the reference format. | Confirm rendered alignment in Word/WPS. | No full paragraph text is saved. |

## Layout, Table, Header/Footer By Reference (Day 13)

| Code | Level | Meaning | Manual review method | Privacy note |
| --- | --- | --- | --- | --- |
| HEADER_FOOTER_RULE_MANUAL_REVIEW_BY_REFERENCE | info | The reference format contains header/footer requirements that cannot be fully judged by lightweight XML parsing. | Open the thesis in Word/WPS and confirm section start, header/footer text, and visual layout. | Only structure counts and short previews are stored. |
| ODD_EVEN_HEADER_RULE_MANUAL_REVIEW_BY_REFERENCE | info | The reference format mentions odd/even header behavior. | Confirm `evenAndOddHeaders` and real odd/even page text in Word/WPS. | Header text is truncated to short preview. |
| HEADER_LINE_RULE_MANUAL_REVIEW_BY_REFERENCE | info | The reference format mentions a header line rule. | Check line thickness and placement in the rendered document. | No rendered page image or full document text is stored. |
| HEADER_FOOTER_MISSING_BY_REFERENCE | warning | The thesis has no header/footer references while the reference format mentions header/footer rules. | Confirm whether this thesis type should include headers/footers. | Only XML relationship counts are stored. |
| PAGE_NUMBER_FIELD_MISSING_BY_REFERENCE | warning | The reference format mentions page numbering but no `PAGE` field was found in header/footer XML. | Confirm page numbers in Word/WPS footer settings. | Footer content is truncated to preview only. |
| PAGE_NUMBER_POSITION_MANUAL_REVIEW_BY_REFERENCE | info | Page number position must be reviewed visually. | Confirm whether page numbers are centered in the footer. | The checker stores only PAGE-field metadata. |
| FRONT_MATTER_ROMAN_PAGE_NUMBER_MANUAL_REVIEW_BY_REFERENCE | info | Front-matter Roman page-number rules require manual review. | Check section breaks and page-number format for abstract/catalog pages. | No full document content is saved. |
| BODY_PAGE_NUMBER_START_MANUAL_REVIEW_BY_REFERENCE | info | Body page-number start rules require manual review. | Check whether body pages start and continue as required. | Only section metadata is stored. |
| FIGURE_OBJECT_WITHOUT_CAPTION_BY_REFERENCE | warning | A drawing/picture block has no nearby figure-caption candidate. | Check whether the figure has a caption and whether the caption is near the figure. | Evidence uses block index and short preview only. |
| FIGURE_CAPTION_POSITION_MISMATCH_BY_REFERENCE_SAMPLE | info | A nearby figure caption appears before a drawing/picture when the reference expects captions below figures. | Confirm the real visual order in Word/WPS. | The checker uses docx XML block order only. |
| FIGURE_CAPTION_ADJACENCY_MANUAL_REVIEW_BY_REFERENCE | info | A figure caption candidate exists but is not adjacent to the figure object. | Check whether the caption belongs to that figure. | Only short caption preview is stored. |
| TABLE_CAPTION_POSITION_MISMATCH_BY_REFERENCE_SAMPLE | info | A table caption appears after the table when the reference expects captions above tables. | Confirm the real visual order in Word/WPS. | The checker uses docx XML block order only. |
| TABLE_CAPTION_ADJACENCY_MANUAL_REVIEW_BY_REFERENCE | info | A table caption candidate is missing or not adjacent to the table. | Check whether the table caption exists and belongs to the table. | Only block index and short preview are stored. |
| TABLE_LEFT_RIGHT_BORDER_MISMATCH_BY_REFERENCE_SAMPLE | info | A table explicitly declares left or right borders while the reference says tables should not use them. | Check table borders and table style inheritance in Word/WPS. | Only border values such as `single`/`none` are stored. |
| TABLE_BORDER_INHERITANCE_MANUAL_REVIEW_BY_REFERENCE | info | Table left/right border status cannot be determined from direct table XML. | Confirm whether inherited table styles add side borders. | No table cell full text is stored. |
| TABLE_CONTINUATION_MANUAL_REVIEW_BY_REFERENCE | info | Continued-table handling depends on rendered pagination. | Check continued tables across page breaks manually. | No rendered page or original docx is packaged. |
