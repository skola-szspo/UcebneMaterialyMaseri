"""Render book tables with a desktop grid and a stacked reading layout."""

import re
from html import escape


def row_cells(row, row_index, spans):
    column = 0
    cells = []
    for text in row:
        colspan = spans.get((row_index, column), 1)
        cells.append((column, colspan, text))
        column += colspan
    return cells


def cell_html(text):
    return escape(text).replace("\n", "<br>")


def field_labels(header_cells, column_count):
    # A merged heading for the whole table is a title, not a column label.
    labels = {}
    for column, colspan, text in header_cells:
        if colspan < column_count and text.strip():
            for index in range(column, column + colspan):
                labels[index] = " ".join(text.split())
    return labels


def render_row(cells, labels, *, is_header=False, is_total=False, source_row=None, source_heading_id=None):
    rendered = []
    for column, colspan, text in cells:
        attributes = []
        source_heading = source_row == 1 and column == 2
        if is_header or source_heading:
            scope = "colgroup" if colspan > 1 else "col"
            tag = "th"
            attributes.extend(('role="columnheader"', f'scope="{scope}"'))
        elif column == 0 and text.strip():
            tag = "th"
            attributes.extend(('role="rowheader"', 'scope="row"'))
        else:
            tag = "td"
            attributes.append('role="cell"')
        if colspan > 1:
            attributes.append(f'colspan="{colspan}"')
        blank = not text.strip()
        missing = blank and not is_header and not is_total and column in labels
        if blank and not missing:
            attributes.append('class="book-table-empty"')
        if source_heading:
            attributes.append(f'id="{source_heading_id}"')
            attributes.append('class="book-table-source-heading"')
        elif source_row == 2 and column == 1:
            attributes.append('class="book-table-source-main"')
        elif source_row == 2 and column == 2:
            attributes.append('class="book-table-source-other"')
            attributes.append(f'headers="{source_heading_id}"')

        content = cell_html(text)
        if source_row == 0 and column == 1:
            content = f'<strong>{content}</strong>'
        if missing:
            content += '<span class="book-table-missing">V zdroji nevyplnené</span>'
        if not is_header and (not blank or missing):
            covered = (labels.get(index) for index in range(column, column + colspan))
            names = list(dict.fromkeys(name for name in covered if name))
            if names:
                label = escape(" / ".join(names))
                content = f'<span class="book-table-label" aria-hidden="true">{label}</span>{content}'
        rendered.append(f'<{tag} {" ".join(attributes)}>{content}</{tag}>')
    return '<tr role="row">' + "".join(rendered) + "</tr>"


def row_keys(rows):
    return [cells[0][2].strip() if cells else "" for cells in rows]


def body_group(rows, group_class=""):
    attributes = f' class="{group_class}"' if group_class else ""
    return f'<tbody role="rowgroup"{attributes}>{"".join(rows)}</tbody>'


def render_body(body, labels, kind, table_id):
    source_heading_id = f"{escape(table_id)}-other-sources"
    rendered = [
        render_row(
            cells,
            labels,
            is_total=kind == "study-plan" and bool(cells) and cells[0][2].strip() == "Spolu",
            source_row=index if kind == "sources" else None,
            source_heading_id=source_heading_id,
        )
        for index, cells in enumerate(body)
    ]
    if kind == "program":
        groups = [body_group(rendered[:1])]
        groups.extend(
            body_group(rendered[index:index + 2], "book-table-program-pair")
            for index in range(1, len(rendered), 2)
        )
        return "".join(groups)
    if kind == "sources":
        return body_group(rendered[:1]) + body_group(rendered[1:], "book-table-bibliography")
    return body_group(rendered)


def render_table(table, label_id, *, table_id=None):
    headers = table.get("headers", [])
    spans = {(span["row"], span["col"]): span["colspan"] for span in table.get("spans", [])}
    header_cells = row_cells(headers, 0, spans)
    body = [row_cells(row, index, spans) for index, row in enumerate(table["rows"], start=bool(headers))]
    column_count = max((column + colspan for cells in [header_cells, *body] for column, colspan, _ in cells), default=0)
    labels = field_labels(header_cells, column_count)

    kind = "standard"
    keys = row_keys(body)
    if column_count == 4 and labels.get(1) == "Počet hodín":
        kind = "study-plan"
    elif column_count == 3 and keys and all(re.fullmatch(r"\d+\.", key) for key in keys):
        kind = "numbered"
    elif not header_cells and column_count == 2 and keys[:1] == ["Názov predmetu"] and len(keys) >= 3 and (
        keys[1:] == ["Ročník", "Časový rozsah výučby"] * ((len(keys) - 1) // 2)
    ):
        kind = "program"
    elif not header_cells and column_count == 3 and keys == ["Predmet", "", ""] and len(body[1]) == 3 and (
        body[1][2][2].strip() == "Iný zdroj"
    ):
        kind = "sources"

    group_title = len(header_cells) == 1 and header_cells[0][1] > 1
    head = ""
    if header_cells:
        head_class = ' class="book-table-group-title"' if group_title else ""
        head = f'<thead role="rowgroup"{head_class}>{render_row(header_cells, labels, is_header=True)}</thead>'
    columns = "<colgroup>" + "<col>" * column_count + "</colgroup>" if column_count else ""
    caption = table.get("caption", "")
    caption_html = f'<caption class="book-table-caption">{cell_html(caption)}</caption>' if caption else ""
    label_attr = "" if caption else f' aria-labelledby="{escape(label_id)}"'
    return (
        f'<div class="book-table-wrap"><table class="book-table book-table--{kind}" '
        f'role="table"{label_attr} data-columns="{column_count}">'
        f'{caption_html}{columns}{head}{render_body(body, labels, kind, table_id or label_id)}</table></div>'
    )
