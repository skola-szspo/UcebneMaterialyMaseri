"""Render offline chapter pages and a shared search index from the book data."""
import hashlib
import json
import re
from collections import defaultdict
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from lesson_presentation import list_item_class, prepare_lessons, render_paragraph
from render_tables import render_table
from search_index import build_entries

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
DATA = ROOT / "data"
INTRO = "uvod"
KIND_LABELS = {
    "definition": "Definícia",
    "rule": "Pravidlo",
    "alert": "Klinické upozornenie",
    "role": "Kompetencie a úlohy",
}
CLINICAL_HEADING = re.compile(
    r"^(?:(?:všeobecné|absolútne|relatívne|miestne|lokálne|celkové)\s+)?"
    r"(?:indikácie a kontraindikácie|kontraindikácie)\b", re.I
)
RULE_HEADING = re.compile(r"^(?:základné princípy|zásady bezpečnosti|hygienické zásady)\b", re.I)


def read_data(filename):
    return json.loads((DATA / filename).read_text(encoding="utf-8"))


def lines(value):
    return escape(value).replace("\n", "<br>")


def safe_url(url):
    return urlsplit(url).scheme.lower() in {"http", "https"} or url.startswith("#")


def render_runs(runs):
    output = []
    for run in runs:
        text = lines(run["text"])
        for flag, tag in (("bold", "strong"), ("italic", "em")):
            if run.get(flag):
                text = f"<{tag}>{text}</{tag}>"
        script = {"superscript": "sup", "subscript": "sub", "sup": "sup", "sub": "sub"}.get(run.get("script"))
        if script:
            text = f"<{script}>{text}</{script}>"
        url = run.get("href", "")
        if url and safe_url(url):
            text = f'<a href="{escape(url)}">{text}</a>'
        output.append(text)
    return "".join(output)


def render_figure(figure, prefix):
    source = figure["src"].removeprefix("./")
    asset = (ROOT / source).resolve()
    if not asset.is_relative_to(ROOT / "assets") or not asset.is_file():
        raise ValueError(f"Chýbajúci alebo neplatný obrázok: {source}")
    src = escape(prefix + source)
    alt = escape(figure["alt"])
    caption = escape(figure.get("caption", ""))
    caption_id = figure.get("presentationId")
    described_by = figure.get("presentationCaptionId")
    caption_attrs = f' id="{escape(caption_id)}"' if caption_id else ""
    image_attrs = f' aria-describedby="{escape(described_by)}"' if described_by else ""
    dimensions = ""
    if "width" in figure and "height" in figure:
        dimensions = f' width="{int(figure["width"])}" height="{int(figure["height"])}"'
    credit_html = ""
    credit = figure.get("credit")
    if credit:
        label = escape(credit["label"])
        url = credit.get("url", "")
        if safe_url(url):
            label = f'<a href="{escape(url)}">{label}</a>'
        credit_html = f'<span class="figure-credit">Zdroj: {label}</span>'
    open_label = f': {caption or alt}' if caption or alt else ""
    return (
        f'<figure><img src="{src}" alt="{alt}"{dimensions}{image_attrs} loading="lazy" decoding="async">'
        f'<figcaption{caption_attrs}>{caption}{credit_html} '
        f'<a class="figure-open" href="{src}" target="_blank" rel="noopener" '
        f'aria-label="Otvoriť obrázok vo väčšej veľkosti{open_label}">Zväčšiť obrázok</a>'
        "</figcaption></figure>"
    )


def render_list(block):
    items = block.get("items", [])
    if not items:
        return ""
    tag = "ol" if block.get("ordered") else "ul"
    metadata = block.get("listMeta", [])
    rows = []
    explicit = any(item.get("label") for item in metadata)
    for index, item in enumerate(items):
        meta = metadata[index] if index < len(metadata) else {}
        level = min(5, max(0, int(meta.get("level", 0))))
        label = meta.get("label")
        classes = [f"list-level-{level}"] if level else []
        if note := list_item_class(item):
            classes.append(note)
        attrs = f' class="{" ".join(classes)}"' if classes else ""
        runs = block.get("itemRuns", [])
        body = render_runs(runs[index]) if index < len(runs) and runs[index] else lines(item)
        visible_label = f'<span class="list-label">{escape(label)}</span> ' if label and explicit else ""
        rows.append(f"<li{attrs}>{visible_label}{body}</li>")
    classes = ["word-list"] if explicit else []
    if note := block.get("presentationListKind"):
        classes.append(f"list-note-{note}")
    attrs = f' class="{" ".join(classes)}"' if classes else ""
    return f"<{tag}{attrs}>{''.join(rows)}</{tag}>"


def source_label(block):
    if block.get("title"):
        return block["title"]
    paragraphs = block.get("paragraphs", [])
    if not paragraphs:
        return ""
    line = paragraphs[0].split("\n")[0]
    return line if len(line) <= 80 and not line.endswith((".", "!", "?")) else ""


def block_kind(block, lesson_title, first_block):
    kind = block["kind"]
    if kind != "text":
        return kind
    title = source_label(block)
    if first_block and not title:
        title = lesson_title
    if CLINICAL_HEADING.match(title):
        return "alert"
    if RULE_HEADING.match(title):
        return "rule"
    first = next(iter(block.get("paragraphs", [])), "")
    if first_block and (lesson_title.startswith("Definícia ") or " je " in first[:55]
                        and lesson_title.startswith("Charakteristika ")):
        return "definition"
    return kind


def render_block(lesson_id, block, prefix, heading, lesson_title, first_block):
    block_id = f'{lesson_id}-{escape(block["id"])}'
    title = block.get("title")
    kind = block_kind(block, lesson_title, first_block)
    focus = '' if title else ' tabindex="-1"'
    text = [f'<div class="block block-{escape(kind)}" id="{block_id}"{focus}>']
    text.extend(f'<span class="anchor-alias" id="{escape(alias)}" tabindex="-1"></span>'
                for alias in block.get("presentationAliases", []))
    label = KIND_LABELS.get(kind)
    if label:
        text.append(f'<span class="kind-label">{label}</span>')
    if title:
        text.append(f'<{heading} id="{block_id}-title" data-search-title tabindex="-1">{escape(title)}</{heading}>')

    paragraph_runs = block.get("paragraphRuns", [])
    for index, para in enumerate(block.get("paragraphs", [])):
        content = render_runs(paragraph_runs[index]) if index < len(paragraph_runs) and paragraph_runs[index] else lines(para)
        text.append(render_paragraph(content, para, heading))

    text.append(render_list(block))

    if "table" in block:
        label_id = f"{block_id}-title" if title else f"{lesson_id}-heading"
        text.append(render_table(block["table"], label_id))

    if "timeline" in block:
        text.append('<ol class="timeline">')
        for index, event in enumerate(block["timeline"], start=1):
            event_id = f"{block_id}-udalost-{index}"
            text.append(f'<li id="{event_id}">')
            text.append(f'<h4 data-search-title tabindex="-1">{escape(event["title"])}</h4>')
            text.append(f'<p>{lines(event["text"])}</p></li>')
        text.append("</ol>")

    text.extend(render_paragraph(lines(p), p, heading) for p in block.get("trailingParagraphs", []))
    if "figure" in block:
        text.append(render_figure(block["figure"], prefix))
    text.append("</div>")
    return "\n".join(filter(None, text))


def lesson_number(meta, lesson):
    return f'{meta["number"]}.{lesson["number"]}' if meta.get("number") and lesson.get("number") else ""


def group_lessons(lessons):
    children = defaultdict(list)
    top = []
    for lesson in lessons:
        if lesson.get("parentId"):
            children[lesson["parentId"]].append(lesson)
        else:
            top.append(lesson)
    return top, children


def render_review(lesson, questions, heading):
    if not questions:
        return ""
    lesson_id = escape(lesson["id"])
    text = [
        f'<section class="review" id="{lesson_id}-review" aria-labelledby="{lesson_id}-review-heading">',
        f'<{heading} id="{lesson_id}-review-heading" data-search-title tabindex="-1">Otázky na zopakovanie</{heading}>',
        "<p>Najprv odpovedz vlastnými slovami. Potom otvor otázku a porovnaj si odpoveď.</p>",
    ]
    for question in questions:
        text.append(
            f'<details class="question" id="{lesson_id}-otazka-{escape(str(question["id"]))}">'
            f'<summary data-search-title>{escape(question["question"])}</summary>'
            f'<div class="answer"><p>{lines(question["answer"])}</p></div></details>'
        )
    text.append("</section>")
    return "\n".join(text)


def questions_for(lesson, reviews):
    return lesson.get("questions", reviews.get(lesson["id"], []))


def review_link(href, label, count=None):
    badge = f'<span class="review-count" aria-hidden="true">{count}</span>' if count else ""
    return f'<a class="review-jump" href="{href}">{label}{badge}</a>'


def render_lesson(meta, lesson, prefix, children, reviews, level=2, show_title=True, parent_review=""):
    lesson_id = escape(lesson["id"])
    title = escape(lesson["title"])
    number = lesson_number(meta, lesson) if level == 2 else ""
    label = f'<span class="lesson-index">{number}</span> ' if number else ""
    sub_class = " sublesson" if level > 2 else ""
    questions = questions_for(lesson, reviews)
    review = f"#{lesson_id}-review" if questions else parent_review
    title_markup = f'<h{level} id="{lesson_id}-heading" tabindex="-1">{label}{title}</h{level}>' if show_title else ""
    review_markup = ""
    if review:
        action = "Otázky na zopakovanie" if questions else "Otázky k celku"
        review_markup = review_link(review, action, len(questions))
    text = [
        f'<section class="lesson{sub_class}" id="{lesson_id}" aria-labelledby="{lesson_id}-heading"'
        f' data-review="{review}" tabindex="-1">',
        f'<header class="lesson-heading">{title_markup}{review_markup}</header>' if title_markup or review_markup else "",
        *(render_block(lesson_id, block, prefix, f"h{level + 1}", lesson["title"], index == 0)
          for index, block in enumerate(lesson["blocks"])),
        *(render_lesson(meta, child, prefix, children, reviews, level + 1, parent_review=review)
          for child in children[lesson["id"]]),
        render_review(lesson, questions, f"h{level + 1}"),
        "</section>",
    ]
    return "\n".join(text)


def render_nav(meta, lessons, prefix, catalogue, reviews, plan_table):
    is_home = meta["id"] == INTRO
    home = "" if is_home else f"{prefix}index.html"
    years = sorted({chapter["year"] for chapter in catalogue if chapter.get("year")})
    book = [
        '<div class="nav-book">',
        '<p class="nav-label">Celá učebnica</p>',
        '<div class="nav-book-links">',
        f'<a class="nav-home" href="{home}#kapitoly">Všetky kapitoly</a>',
        f'<a class="glossary-link" href="{home}#glossary">Slovník pojmov</a>',
        '</div>',
        '<ul class="nav-years">',
    ]
    for year in years:
        selected = ' aria-current="true"' if not is_home and year == meta.get("year") else ""
        book.append(f'<li><a href="{home}#rocnik-{year}"{selected}>{year}. ročník</a></li>')
    book.extend(["</ul>", "</div>"])

    top, children = group_lessons(lessons)
    first_review = next((lesson for lesson in top if questions_for(lesson, reviews)), None)
    intro = ' data-intro-nav' if is_home else ""
    contents_title = "Úvod do fyzikálnej terapie" if is_home else "V tejto kapitole"
    local = [f'<div class="nav-local"{intro}><p class="nav-label">{contents_title}</p>']
    if first_review:
        href = f'#{escape(first_review["id"])}-review'
        local.append(f'<a class="nav-review" href="{href}" data-current-review>Otázky v aktuálnom celku</a>')
    if plan_table:
        local.append(f'<a class="nav-review" href="#{plan_table}">Vzdelávacie štandardy</a>')
    local.append('<div class="nav-scroll"><ul>')
    for lesson in top:
        if plan_table and len(top) == 1 and not children[lesson["id"]]:
            continue
        lesson_id = escape(lesson["id"])
        title = escape(lesson.get("shortTitle") or lesson["title"])
        number = lesson_number(meta, lesson)
        label = f'<span class="nav-index">{number}</span>' if number else ""
        nested = "".join(
            f'<li><a href="#{escape(child["id"])}">{escape(child.get("shortTitle") or child["title"])}</a></li>'
            for child in children[lesson["id"]]
        )
        child_list = f'<ul class="nav-sub">{nested}</ul>' if nested else ""
        local.append(f'<li><a href="#{lesson_id}">{label}<span>{title}</span></a>{child_list}</li>')
    local.append("</ul></div></div>")
    return "\n".join(book + local)


def chapter_path(meta):
    return "index.html" if meta["id"] == INTRO else f'kapitoly/{meta["id"]}.html'


def render_glossary(glossary):
    terms = ["<dl>"]
    for entry in glossary:
        term = escape(entry["term"])
        item_id = f'pojem-{escape(entry["id"])}'
        target = f'{escape(entry["lessonId"])}-{escape(entry["blockId"])}'
        page = escape(entry.get("page", ""))
        terms.append(
            f'<div class="term" id="{item_id}">'
            f'<dt data-search-title tabindex="-1">{term}</dt><dd>{lines(entry["definition"])} '
            f'<a href="{page}#{target}">Prejsť na výklad</a></dd></div>'
        )
    terms.append("</dl>")
    return "\n".join(terms)


def render_catalog(chapters):
    years = defaultdict(list)
    supplements = []
    for meta in chapters:
        year = meta.get("year", 0)
        if year:
            years[year].append(meta)
        else:
            supplements.append(meta)
    entries = [
        '<section class="catalog" id="kapitoly" aria-labelledby="catalog-heading">',
        '<h2 id="catalog-heading" tabindex="-1">Kapitoly podľa ročníkov</h2>',
        '<nav aria-label="Výber ročníka" class="year-nav"><ul>',
        '<li><a href="#kapitoly" aria-current="true">Všetky ročníky</a></li>',
    ]
    entries.extend(f'<li><a href="#rocnik-{year}">{year}. ročník</a></li>' for year in sorted(years))
    entries.extend(["</ul></nav>", '<div class="year-grid">'])
    for year, group in sorted(years.items()):
        entries.extend([
            f'<section id="rocnik-{year}" class="year-section" aria-labelledby="rocnik-{year}-title">',
            f'<h3 id="rocnik-{year}-title" data-search-title tabindex="-1">{year}. ročník</h3>',
            '<ul class="catalog-links">',
        ])
        for meta in group:
            link = "#kapitola-1" if meta["id"] == INTRO else chapter_path(meta)
            label = f'<span class="catalog-number">{meta["number"]}</span>' if meta.get("number") else ""
            entries.append(f'<li><a href="{escape(link)}">{label}{escape(meta["title"])}</a></li>')
        entries.extend(["</ul></section>"])
    entries.append("</div>")
    if supplements:
        entries.append('<h3>Podklady a literatúra</h3><ul class="catalog-links supplements">')
        entries.extend(f'<li><a href="{chapter_path(meta)}">{escape(meta["title"])}</a></li>' for meta in supplements)
        entries.append("</ul>")
    entries.append("</section>")
    return "\n".join(entries)


def render_cover(kicker, title, action, meta=None):
    info = f'<p class="cover-meta">{escape(meta)}</p>' if meta else ""
    return (
        f'<header class="cover"><p class="cover-kicker">{escape(kicker)}</p>'
        f'<h1>{escape(title)}</h1>{info}{action}</header>'
    )


def render_chapter_pager(meta, chapters, prefix, compact=False):
    teaching = [chapter for chapter in chapters if chapter["kind"] == "chapter"]
    if meta not in teaching:
        return ""
    index = teaching.index(meta)

    def chapter_link(chapter, direction):
        href = f"{prefix}{chapter_path(chapter)}"
        if chapter["id"] == INTRO:
            href += "#kapitola-1"
        title = escape(chapter["title"])
        if compact:
            short = "Predchádzajúca" if direction.startswith("Predchádzajúca") else "Nasledujúca"
            return f'<a href="{href}" aria-label="{direction}: {title}">{short}</a>'
        return f'<a href="{href}"><span>{direction}</span>{title}</a>'

    before = chapter_link(teaching[index - 1], "Predchádzajúca kapitola") if index else ""
    after = chapter_link(teaching[index + 1], "Nasledujúca kapitola") if index + 1 < len(teaching) else ""
    variant = " chapter-pager--compact" if compact else ""
    name = "Rýchly prechod medzi kapitolami" if compact else "Prechod medzi kapitolami"
    return f'<nav class="chapter-pager{variant}" aria-label="{name}">{before}{after}</nav>'


def render_page(template, meta, data, book, glossary, reviews, search_src, stylesheet, script):
    is_home = meta["id"] == INTRO
    prefix = "./" if is_home else "../"
    top, children = group_lessons(data["lessons"])
    cover_heading = "page-heading"
    synthetic_lesson = None
    plan_table = ""
    if meta["kind"] != "chapter" and len(top) == 1 and top[0]["title"] == meta["title"]:
        synthetic_lesson = top[0]["id"]
        cover_heading = f"{escape(synthetic_lesson)}-heading"
    if meta["kind"] == "plan":
        plan_table = next((
            f'{escape(lesson["id"])}-{escape(block["id"])}'
            for lesson in data["lessons"] for block in lesson["blocks"] if "table" in block
        ), "")
    body = []
    if is_home:
        action = '<a class="cover-link" href="#kapitoly">Prejsť na kapitoly <span aria-hidden="true">↓</span></a>'
        body.append(render_cover(
            "Digitálna učebnica", book["title"], action, "Stredná zdravotnícka škola · odbor masér/masérka"
        ))
        body.append(render_catalog(book["chapters"]))
        body.append(
            '<header class="intro-chapter" id="kapitola-1">'
            '<p class="chapter-kicker">1. ročník / Kapitola 1</p>'
            f'<h2 data-search-title tabindex="-1">{escape(meta["title"])}</h2></header>'
        )
    else:
        year = meta.get("year")
        parent = (
            f'<a href="../index.html#rocnik-{year}">{year}. ročník</a>'
            if year and meta["kind"] != "plan" else '<a href="../index.html#kapitoly">Kapitoly</a>'
        )
        number = f' <span aria-hidden="true">/</span> Kapitola {meta["number"]}' if meta.get("number") else ""
        action = review_link(f"#{plan_table}", "Vzdelávacie štandardy") if plan_table else ""
        body.append(
            '<header class="chapter-intro">'
            f'<p class="chapter-kicker">{parent}{number}</p>'
            f'<h1 id="{cover_heading}">{escape(meta["title"])}</h1>'
            f'{action}{render_chapter_pager(meta, book["chapters"], prefix, compact=True)}'
            '</header>'
        )
    body.extend(
        render_lesson(meta, lesson, prefix, children, reviews, show_title=lesson["id"] != synthetic_lesson)
        for lesson in top
    )
    body.append(render_chapter_pager(meta, book["chapters"], prefix))
    if is_home:
        body.append(
            '<section id="glossary" class="glossary" aria-labelledby="glossary-heading">'
            '<h2 id="glossary-heading" tabindex="-1">Slovník pojmov</h2>'
            + render_glossary(glossary) + "</section>"
        )

    source = book["source"]
    replacements = {
        "ROOT": prefix,
        "PAGE": escape(chapter_path(meta)),
        "SEARCH_SRC": prefix + search_src,
        "HOME": "#obsah" if is_home else "../index.html",
        "TITLE": escape(book["title"] if is_home else meta["title"]),
        "CSS": stylesheet,
        "SCRIPT": script,
        "NAV": render_nav(meta, data["lessons"], prefix, book["chapters"], reviews, plan_table),
        "MAIN": "\n".join(body),
        "SOURCE": escape(source["file"]) + ".",
        "SOURCE_NOTE": escape(source.get("note", "")),
    }
    return re.sub(r"@@([A-Z_]+)@@", lambda marker: replacements[marker[1]], template)


def write_if_changed(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text(encoding="utf-8") != content:
        path.write_text(content, encoding="utf-8")


def build():
    book = read_data("catalog.json")
    reviews = {}
    for review_file in sorted(DATA.glob("review-years-*.json")):
        reviews.update(read_data(review_file.name))
    chapters = [(meta, read_data(meta["file"])) for meta in book["chapters"]]
    for _, data in chapters:
        top, _ = group_lessons(data["lessons"])
        for number, lesson in enumerate(top, 1):
            lesson["number"] = number
        prepare_lessons(data["lessons"])
    intro = next(data for meta, data in chapters if meta["id"] == INTRO)
    glossary = list(intro.get("glossary", []))
    for file in sorted(DATA.glob("glossary-book.json")):
        glossary.extend(read_data(file.name))
    glossary.sort(key=lambda entry: (entry["term"].casefold(), entry["id"]))
    payload = json.dumps(build_entries(chapters, glossary, reviews), ensure_ascii=False, separators=(",", ":"))
    version = hashlib.sha256(payload.encode()).hexdigest()[:10]
    search_src = f"vyhladavanie.js?v={version}"
    write_if_changed(ROOT / "vyhladavanie.js", f"window.fytSearchIndex = {payload};\n")

    template = (WEB / "index.template.html").read_text(encoding="utf-8")
    stylesheet = "\n".join((WEB / file).read_text(encoding="utf-8").rstrip()
                           for file in ("styles.css", "tables.css", "lesson-presentation.css", "search.css"))
    script = "\n".join((WEB / file).read_text(encoding="utf-8").rstrip()
                       for file in ("app.js", "search.js"))
    search_dialog = (WEB / "search.template.html").read_text(encoding="utf-8").rstrip()
    template = template.replace("@@SEARCH_DIALOG@@", search_dialog)
    for meta, data in chapters:
        page = render_page(template, meta, data, book, glossary, reviews, search_src, stylesheet, script)
        write_if_changed(ROOT / chapter_path(meta), page)


if __name__ == "__main__":
    build()
