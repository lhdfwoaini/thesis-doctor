# Reference Format Manual Review Guide

This guide explains how to read `partial`, `manual`, and `unsupported` rules in reference-format compare reports.

The tool only performs local format, structure, style, numbering, and consistency checks. It does not write, rewrite, polish, reduce similarity, fabricate data, fabricate references, evade plagiarism checks, upload documents, or verify whether references are real.

## Checkability

- `auto`: the current version can check the rule with structured local data.
- `partial`: the current version can provide a heuristic warning, but a human should verify the rendered Word/WPS document.
- `manual`: the rule depends on human judgment, physical submission requirements, signatures, binding, cover pages, or external instructions.
- `unsupported`: the rule was recognized, but the current version does not yet support automatic validation.

## Typical Manual Review Items

- Cover page layout, inner cover, nomination page, originality statement, and authorization signature page.
- Header, footer, page number placement, and special confidentiality requirements.
- Whether figures are visually above captions and whether table captions are visually above tables.
- Table borders, binding method, spine, cover paper, and PDF archive consistency.
- Full GB/T 7714 bibliographic correctness and reference authenticity.
- Thesis title, chapter heading, and section heading rendered layout when the checker reports heading-style sample mismatches.
- Chapter page breaks, special cover-title layout, and school-specific visual exceptions.

## Heading Style Review

Heading style checks are sample-based. When the report includes Day 12 heading issue codes, open the thesis in Word/WPS and compare the sampled heading with the reference-format document. Pay attention to font family, Chinese font size, alignment, line spacing, paragraph before/after spacing, and numbering pattern.

Do not treat these issues as automatic rejection results. Some schools allow exceptions for appendices, unnumbered conclusions, cover pages, or special sections.

## Day 13 Layout Review

Header/footer, page-number, figure-caption position, table-caption position, and table-border checks are based on docx XML structure. They are useful for locating format risks, but they do not replace Word/WPS visual review.

- Header/footer: confirm section start, odd/even page behavior, header line, footer page number placement, and body/front-matter page-number formats in Word/WPS.
- Figure captions: the checker only sees drawing/pict blocks and nearby caption text in XML order. Confirm the real visual order and whether a caption belongs to the figure.
- Table captions: the checker flags table captions after tables when the reference expects captions above tables. Confirm complex layouts manually.
- Table borders: explicit left/right borders can be detected; inherited table styles and rendered borders require manual review.
- Continued tables: cross-page continuation depends on pagination and remains a manual review item.

## Privacy

`reference_profile_audit.md` stores only structured rule metadata and short `source_preview` snippets. It must not include the full thesis text or the full reference-format text. Delivery packages must not include original `.docx` files.
