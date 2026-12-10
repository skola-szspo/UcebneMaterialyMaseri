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


def render_row(cells, labels, kind, is_header=False):
    rendered = []
    for column, colspan, text in cells:
        attributes = []
        if is_header:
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
        if not text.strip():
            attributes.append('class="book-table-empty"')

        label = ""
        if not is_header and text.strip():
            covered = (labels.get(index) for index in range(column, column + colspan))
            names = list(dict.fromkeys(name for name in covered if name))
            if names:
                label = " / ".join(names)
            elif kind == "sources":
                label = f"Stĺpec {column + 1}"
        label_html = (
            f'<span class="book-table-label" aria-hidden="true">{escape(label)}</span>' if label else ""
        )
        rendered.append(f'<{tag} {" ".join(attributes)}>{label_html}{cell_html(text)}</{tag}>')
    return '<tr role="row">' + "".join(rendered) + "</tr>"


def render_table(table, label_id):
    headers = table.get("headers", [])
    spans = {(span["row"], span["col"]): span["colspan"] for span in table.get("spans", [])}
    header_cells = row_cells(headers, 0, spans)
    body = [row_cells(row, index, spans) for index, row in enumerate(table["rows"], start=bool(headers))]
    column_count = max((column + colspan for cells in [header_cells, *body] for column, colspan, _ in cells), default=0)
    labels = field_labels(header_cells, column_count)

    kind = "standard"
    if column_count == 4 and labels.get(1) == "Počet hodín":
        kind = "study-plan"
    elif column_count == 3 and body and all(cells and re.fullmatch(r"\d+\.", cells[0][2].strip()) for cells in body):
        kind = "numbered"
    elif not header_cells and column_count > 2:
        kind = "sources"

    group_title = len(header_cells) == 1 and header_cells[0][1] > 1
    head = ""
    if header_cells:
        head_class = ' class="book-table-group-title"' if group_title else ""
        head = f'<thead role="rowgroup"{head_class}>{render_row(header_cells, labels, kind, True)}</thead>'
    columns = "<colgroup>" + "<col>" * column_count + "</colgroup>" if column_count else ""
    content = "".join(render_row(cells, labels, kind) for cells in body)
    return (
        f'<div class="book-table-wrap"><table class="book-table book-table--{kind}" '
        f'role="table" aria-labelledby="{escape(label_id)}" data-columns="{column_count}">'
        f'{columns}{head}<tbody role="rowgroup">{content}</tbody></table></div>'
    )
