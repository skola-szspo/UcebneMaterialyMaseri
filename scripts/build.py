"""Render readable, offline HTML from the shared chapter data."""
import json
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
KIND_LABELS = {
    "definition": "Definícia",
    "rule": "Pravidlo",
    "alert": "Klinické upozornenie",
    "role": "Kompetencie a úlohy",
}


def lines(value):
    return escape(value).replace("\n", "<br>")


def render_table(table, label_id):
    headers = "".join(f'<th scope="col">{escape(header)}</th>' for header in table["headers"])
    rows = []
    for first, *rest in table["rows"]:
        cells = "".join(f"<td>{lines(cell)}</td>" for cell in rest)
        rows.append(f'<tr><th scope="row">{lines(first)}</th>{cells}</tr>')
    return (
        f'<div class="table-wrap"><table aria-labelledby="{label_id}">'
        f'<thead><tr>{headers}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
    )


def render_figure(figure):
    asset = figure["src"]
    if not asset.startswith("./assets/") or not (ROOT / asset).is_file():
        raise ValueError(f"Chýbajúci alebo neplatný obrázok: {asset}")
    src = escape(asset)
    alt = escape(figure["alt"])
    caption = escape(figure["caption"])
    dimensions = ""
    if "width" in figure and "height" in figure:
        dimensions = f' width="{int(figure["width"])}" height="{int(figure["height"])}"'
    credit = figure.get("credit")
    credit_html = ""
    if credit:
        label = escape(credit["label"])
        url = credit.get("url", "")
        if urlsplit(url).scheme in {"http", "https"}:
            label = f'<a href="{escape(url)}">{label}</a>'
        credit_html = f'<span class="figure-credit">Zdroj: {label}</span>'
    return (
        f'<figure><img src="{src}" alt="{alt}"{dimensions} loading="lazy" decoding="async">'
        f'<figcaption>{caption}{credit_html} '
        f'<a class="figure-open" href="{src}" target="_blank" rel="noopener" '
        f'aria-label="Otvoriť obrázok vo väčšej veľkosti: {caption}">Zväčšiť obrázok</a>'
        "</figcaption></figure>"
    )


def render_block(lesson_id, block):
    block_id = f'{lesson_id}-{escape(block["id"])}'
    kind = block["kind"]
    text = [f'<div class="block block-{escape(kind)}" id="{block_id}" data-search-item>']
    label = KIND_LABELS.get(kind)
    if label:
        text.append(f'<span class="kind-label" data-search-ignore>{label}</span>')
    text.append(f'<h3 id="{block_id}-title" data-search-title tabindex="-1">{escape(block["title"])}</h3>')
    text.extend(f"<p>{lines(p)}</p>" for p in block.get("paragraphs", []))

    if "items" in block:
        tag = "ol" if block.get("ordered") else "ul"
        text.append(f"<{tag}>")
        text.extend(f"<li>{lines(item)}</li>" for item in block["items"])
        text.append(f"</{tag}>")

    if "table" in block:
        text.append(render_table(block["table"], f"{block_id}-title"))

    if "timeline" in block:
        text.append('<ol class="timeline">')
        for index, event in enumerate(block["timeline"], start=1):
            event_id = f"{block_id}-udalost-{index}"
            text.append(f'<li id="{event_id}" data-search-item>')
            text.append(f'<h4 data-search-title tabindex="-1">{escape(event["title"])}</h4>')
            text.append(f'<p>{lines(event["text"])}</p></li>')
        text.append("</ol>")

    text.extend(f"<p>{lines(p)}</p>" for p in block.get("trailingParagraphs", []))

    if "figure" in block:
        text.append(render_figure(block["figure"]))
    text.append("</div>")
    return "\n".join(text)


def render_lesson(lesson):
    lesson_id = escape(lesson["id"])
    title = escape(lesson["title"])
    nav_title = f'1.{lesson["number"]} {escape(lesson["shortTitle"])}'
    text = [
        f'<section class="lesson" id="{lesson_id}" aria-labelledby="{lesson_id}-heading"'
        f' data-nav-title="{nav_title}">',
        f'<h2 id="{lesson_id}-heading" tabindex="-1">'
        f'<span class="lesson-index">1.{lesson["number"]}</span> {title}</h2>',
        *(render_block(lesson_id, block) for block in lesson["blocks"]),
        f'<section class="review" aria-labelledby="{lesson_id}-review">',
        f'<h3 id="{lesson_id}-review">Otázky na zopakovanie</h3>',
        "<p>Najprv odpovedz vlastnými slovami. Potom otvor otázku a porovnaj si odpoveď.</p>",
    ]
    for question in lesson["questions"]:
        text.append(
            f'<details class="question" id="{lesson_id}-otazka-{escape(question["id"])}" data-search-item>'
            f'<summary data-search-title>{escape(question["question"])}</summary>'
            f'<div class="answer"><p>{lines(question["answer"])}</p></div></details>'
        )
    text.extend(["</section>", "</section>"])
    return "\n".join(text)


def render_nav(lessons):
    links = [
        f'<li><a href="#{escape(lesson["id"])}">'
        f'<span class="nav-index">1.{lesson["number"]}</span>'
        f'<span>{escape(lesson["shortTitle"])}</span></a></li>'
        for lesson in lessons
    ]
    links.append('<li><a class="glossary-link" href="#glossary">Slovník pojmov</a></li>')
    return f'<ul>{"".join(links)}</ul>'


def render_glossary(glossary):
    terms = ["<dl>"]
    for entry in glossary:
        term = escape(entry["term"])
        item_id = f'pojem-{escape(entry["id"])}'
        target = f'{escape(entry["lessonId"])}-{escape(entry["blockId"])}'
        aliases = escape(" ".join(entry.get("aliases", [])))
        terms.append(
            f'<div class="term" id="{item_id}" data-search-item data-search-aliases="{aliases}">'
            f'<dt data-search-title tabindex="-1">{term}</dt><dd>{lines(entry["definition"])} '
            f'<a href="#{target}" data-search-ignore>Prejsť na výklad</a></dd></div>'
        )
    terms.append("</dl>")
    return "\n".join(terms)


def build():
    chapter = json.loads((ROOT / "data/chapter-1.json").read_text(encoding="utf-8"))
    lessons = chapter["lessons"]
    source = chapter["source"]
    replacements = {
        "TITLE": escape(chapter["title"]),
        "CSS": (WEB / "styles.css").read_text(encoding="utf-8").rstrip(),
        "SCRIPT": (WEB / "app.js").read_text(encoding="utf-8").rstrip(),
        "NAV": render_nav(lessons),
        "LESSONS": "\n".join(render_lesson(lesson) for lesson in lessons),
        "GLOSSARY": render_glossary(chapter["glossary"]),
        "SOURCE": f'{escape(source["file"])}, kapitola „{escape(source["chapter"])}“.',
        "SOURCE_NOTE": escape(source.get("note", "")),
    }
    output = (WEB / "index.template.html").read_text(encoding="utf-8")
    for marker, markup in replacements.items():
        output = output.replace(f"@@{marker}@@", markup)
    (ROOT / "index.html").write_text(output, encoding="utf-8")


if __name__ == "__main__":
    build()
