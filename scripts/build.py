"""Render offline chapter pages and a shared search index from the book data."""
import hashlib
import json
import re
from collections import defaultdict
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from chapter_sections import REVIEW, prepare_section_blocks, render_chapter_sections
from lesson_presentation import list_item_class, prepare_lessons, prepare_table_captions, render_paragraph
from library_pages import (
    APP_PAGES, app_links, breadcrumb, chapter_path, legacy_library_router, legacy_page, library_main, overview_header,
    plans_main, render_book_nav, root_prefix, subject_main, subject_path, subject_years, year_main, year_path,
)
from render_tables import render_table
from search_index import build_entries
from worksheets import worksheet_answer_data, worksheet_answers_path, worksheet_page

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
DATA = ROOT / "data"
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


def read_data(filename, directory=DATA):
    path = (directory / filename).resolve()
    if not path.is_relative_to(DATA):
        raise ValueError(f"Neplatná cesta k učivu: {filename}")
    return json.loads(path.read_text(encoding="utf-8"))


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
        label_id = f"{block_id}-title" if title else block.get("sectionHeadingId", f"{lesson_id}-heading")
        text.append(render_table(block["table"], label_id, table_id=block_id))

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
        f'<{heading} class="review-heading" id="{lesson_id}-review-heading" data-search-title tabindex="-1">Otázky na zopakovanie</{heading}>',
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


def write_if_changed(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text(encoding="utf-8") != content:
        path.write_text(content, encoding="utf-8")


def render_resource_lesson(lesson, prefix, children, level=2, show_title=True):
    lesson_id = escape(lesson["id"])
    title = escape(lesson["title"])
    heading = f'<h{level} id="{lesson_id}-heading" tabindex="-1">{title}</h{level}>' if show_title else ""
    section_class = "lesson sublesson" if level > 2 else "lesson"
    return "\n".join([
        f'<section class="{section_class}" id="{lesson_id}" aria-labelledby="{lesson_id}-heading" tabindex="-1">',
        f'<header class="lesson-heading">{heading}</header>' if heading else "",
        *(render_block(lesson_id, block, prefix, f"h{level + 1}", lesson["title"], index == 0)
          for index, block in enumerate(lesson["blocks"])),
        *(render_resource_lesson(child, prefix, children, level + 1) for child in children[lesson["id"]]),
        "</section>",
    ])


def render_glossary(book, prefix):
    terms = ["<dl>"]
    for entry in book["glossary"]:
        term = escape(entry["term"])
        item_id = f'pojem-{escape(entry["id"])}'
        target = f'{escape(entry["lessonId"])}-{escape(entry["blockId"])}'
        page = escape(entry["page"])
        terms.append(
            f'<div class="term" id="{item_id}">'
            f'<dt data-search-title tabindex="-1">{term}</dt><dd>{lines(entry["definition"])} '
            f'<a href="{prefix}{page}#{target}">Prejsť na súvisiace učivo</a></dd></div>'
        )
    terms.append("</dl>")
    return (
        overview_header(prefix, [(book["title"], subject_path(book["id"]))], "Slovník pojmov")
        + '<section id="glossary" class="glossary standalone-glossary" aria-labelledby="page-heading" tabindex="-1">'
        + '<span id="glossary-heading" class="anchor-alias" tabindex="-1"></span>'
        + "\n".join(terms) + "</section>"
    )


def render_chapter_outline(book, meta, sections, prefix):
    if not sections:
        return ""
    multiple_sections = len(sections) > 1
    switcher = ""
    if multiple_sections:
        shortcuts = [
            f'<li><a href="#{escape(section_id)}" data-section-link>{escape(label)}</a></li>'
            for section_id, label, _ in sections
        ]
        switcher = f'<ul class="nav-category-links">{"".join(shortcuts)}</ul>'
    review = ""
    if any(section_id == REVIEW for section_id, _, _ in sections):
        review = (
            '<a class="nav-review" href="#otazky" data-current-review>Otázky v kapitole</a>'
        )
    outlines = []
    for section_id, label, links in sections:
        section_label = f'<p class="nav-section-label">{escape(label)}</p>' if multiple_sections else ""
        outlines.append(f'<div data-topic-outline="{escape(section_id)}">{section_label}{links}</div>')
    year = meta.get("year")
    catalogue = year_path(book["id"], year) if year else subject_path(book["id"])
    back_label = "Kapitoly ročníka" if year else "Prehľad učebnice"
    return (
        '<div class="nav-local"><p class="nav-label">Témy kapitoly</p>'
        f'{switcher}{review}'
        f'<div class="nav-scroll">{"".join(outlines)}</div>'
        '<div class="nav-chapter-actions">'
        f'<a class="nav-chapters-back" href="{prefix}{catalogue}#kapitoly">{back_label}</a>'
        f'<a href="{prefix}index.html#subjects-heading">Všetky predmety</a></div></div>'
    )


def render_chapter_pager(meta, book, prefix):
    teaching = [chapter for chapter, _ in book["chapters"]
                if chapter["kind"] == "chapter" and chapter["year"] == meta["year"]]
    position = teaching.index(meta)

    def chapter_link(chapter, direction):
        return f'<a href="{prefix}{chapter["page"]}"><span>{direction}</span>{escape(chapter["title"])}</a>'

    before = chapter_link(teaching[position - 1], "Predchádzajúca kapitola") if position else ""
    after = chapter_link(teaching[position + 1], "Nasledujúca kapitola") if position + 1 < len(teaching) else ""
    if not before and not after:
        return ""
    return f'<nav class="chapter-pager" aria-label="Prechod medzi kapitolami">{before}{after}</nav>'


def chapter_parents(book, meta):
    parents = [(book["title"], subject_path(book["id"]))]
    if year := meta.get("year"):
        parents.append((f"{year}. ročník", year_path(book["id"], year)))
    return parents


def render_chapter(book, meta, data, prefix):
    worksheet = f'{prefix}{book["worksheet_page"]}?kapitola={meta["id"]}' if book["worksheet_page"] else ""
    content, sections = render_chapter_sections(
        meta, data["lessons"], book["reviews"], prefix, render_block, render_review, worksheet_href=worksheet
    )
    label = f'Kapitola {meta["number"]}' if meta.get("number") else ""
    header = overview_header(prefix, chapter_parents(book, meta), meta["title"], label)
    return (
        header + content + render_chapter_pager(meta, book, prefix),
        render_chapter_outline(book, meta, sections, prefix),
    )


def render_resource(book, meta, data, prefix):
    top, children = group_lessons(data["lessons"])
    synthetic = top[0]["id"] if len(top) == 1 and top[0]["title"] == meta["title"] else None
    cover_heading = f"{escape(synthetic)}-heading" if synthetic else "page-heading"
    plan_table = ""
    if meta["kind"] == "plan":
        plan_table = next((
            f'{escape(lesson["id"])}-{escape(block["id"])}'
            for lesson in data["lessons"] for block in lesson["blocks"] if "table" in block
        ), "")
    jump = review_link(f"#{plan_table}", "Vzdelávacie štandardy") if plan_table else ""
    body = [
        '<header class="chapter-intro">',
        breadcrumb(prefix, chapter_parents(book, meta)),
        f'<h1 id="{cover_heading}" tabindex="-1">{escape(meta["title"])}</h1>',
        jump,
        "</header>",
        *(render_resource_lesson(lesson, prefix, children, show_title=lesson["id"] != synthetic) for lesson in top),
    ]
    return "\n".join(body), jump


def source_footer(source):
    return (
        '<footer class="footer">'
        f'<p><strong>Zdroj učiva:</strong> {escape(source["file"])}.</p>'
        f'<p>{escape(source.get("note", ""))}</p>'
        '</footer>'
    )


def write_page(template, page, title, main, nav, view, book=None, early_script="", *, source=None):
    prefix = root_prefix(page)
    source = source or (book["source"] if book else None)
    worksheet = view == "worksheets"
    css = template["css"]
    if worksheet:
        css += "\n" + template["worksheets_css"]
    if view in {"library", "app-info"}:
        css += "\n" + template["app_info_css"]
    if view == "library":
        css += "\n" + template["library_shelf_css"]
    brand = book["code"] if book else "SZŠ"
    brand_text = "Učebnica" if book else "Učebnice"
    brand_home = subject_path(book["id"]) if book else "index.html"
    brand_label = f'{brand} {brand_text} – {book["title"]}' if book else f"{brand} {brand_text} – Knižnica"
    replacements = {
        "ROOT": prefix,
        "PAGE": escape(page),
        "VIEW": view,
        "SUBJECT": escape(book["id"]) if book else "",
        "SEARCH_SRC": prefix + template["search_src"],
        "EARLY_SCRIPT": early_script,
        "HOME": prefix + brand_home if page != brand_home else "#obsah",
        "BRAND": escape(brand),
        "BRAND_TEXT": brand_text,
        "BRAND_LABEL": escape(brand_label),
        "MENU_TEXT": "Obsah" if view == "chapter" else "Menu",
        "TITLE": escape(f'{title} | {book["code"]}' if book else title),
        "CSS": css,
        "SCRIPT": template["script"] + ("\n" + template["worksheets_script"] if worksheet else ""),
        "NAV": nav,
        "CONTENTS_HIDDEN": " hidden" if view == "app-info" else "",
        "MAIN": main,
        "FOOTER": source_footer(source) if source else "",
    }
    output = re.sub(r"@@([A-Z_]+)@@", lambda marker: replacements[marker[1]], template["html"])
    write_if_changed(ROOT / page, output)


def safe_slug(value):
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value):
        raise ValueError(f"Neplatný identifikátor: {value}")
    return value


def load_book(spec):
    subject_id = safe_slug(spec["id"])
    cover = spec.get("cover", "")
    if cover:
        asset = (ROOT / cover).resolve()
        if not asset.is_relative_to(ROOT / "assets") or not asset.is_file():
            raise ValueError(f"Chýbajúca alebo neplatná obálka učebnice: {cover}")
        cover = asset.relative_to(ROOT).as_posix()
    catalog = read_data(spec["catalog"])
    directory = (DATA / spec["catalog"]).resolve().parent
    captions = read_data(spec["figurePresentation"], directory) if spec.get("figurePresentation") else None
    table_captions = read_data(spec["tablePresentation"], directory) if spec.get("tablePresentation") else {}
    reviews = {}
    for review_file in spec.get("reviews", []):
        reviews.update(read_data(review_file, directory))
    chapters = []
    glossary = []
    for original in catalog["chapters"]:
        safe_slug(original["id"])
        meta = {**original, "page": chapter_path(subject_id, original)}
        data = read_data(meta["file"], directory)
        top, _ = group_lessons(data["lessons"])
        for number, lesson in enumerate(top, 1):
            lesson["number"] = number
        prepare_lessons(data["lessons"], captions)
        prepare_table_captions(data["lessons"], table_captions.get(meta["id"], {}))
        if meta["kind"] == "chapter":
            prepare_section_blocks(data["lessons"])
        chapters.append((meta, data))
        glossary.extend({**entry, "chapter_id": meta["id"], "page": meta["page"]}
                        for entry in data.get("glossary", []))
    by_id = {meta["id"]: meta for meta, _ in chapters}
    if len(by_id) != len(chapters):
        raise ValueError(f"Opakované identifikátory kapitol pre predmet {subject_id}")
    pages = [meta["page"] for meta, _ in chapters]
    if len(set(pages)) != len(pages):
        raise ValueError(f"Opakované adresy kapitol pre predmet {subject_id}")
    if sidecar := spec.get("glossary"):
        for entry in read_data(sidecar, directory):
            origin = entry.get("chapter_id") or Path(entry.get("page", "")).stem
            if origin not in by_id:
                raise ValueError(f"Chýbajúca kapitola pre heslo {entry['id']}: {origin}")
            glossary.append({**entry, "chapter_id": origin, "page": by_id[origin]["page"]})
    glossary.sort(key=lambda entry: (entry["term"].casefold(), entry["id"]))
    has_worksheets = any(
        questions_for(lesson, reviews)
        for meta, data in chapters if meta["kind"] == "chapter"
        for lesson in data["lessons"]
    )
    return {
        "id": subject_id,
        "code": spec["code"],
        "cover": cover,
        "title": catalog["title"],
        "source": catalog["source"],
        "catalogue": [meta for meta, _ in chapters],
        "chapters": chapters,
        "reviews": reviews,
        "glossary": glossary,
        "glossary_page": f"predmety/{subject_id}/slovnik.html",
        "worksheet_page": f"predmety/{subject_id}/pracovne-listy.html" if has_worksheets else "",
        "legacy": spec.get("legacy", False),
    }


def write_book(template, book):
    page = subject_path(book["id"])
    write_page(template, page, book["title"], subject_main(book),
               render_book_nav(book, root_prefix(page)), "subject", book)
    for year in subject_years(book):
        page = year_path(book["id"], year)
        write_page(template, page, f"{year}. ročník", year_main(book, year),
                   render_book_nav(book, root_prefix(page), year), "year", book)
    if book["glossary"]:
        page = book["glossary_page"]
        prefix = root_prefix(page)
        write_page(template, page, "Slovník pojmov", render_glossary(book, prefix),
                   render_book_nav(book, prefix, active_page=page), "glossary", book)
    if any(meta["kind"] == "plan" for meta, _ in book["chapters"]):
        page = f'predmety/{book["id"]}/ucebne-plany.html'
        write_page(template, page, "Učebné plány", plans_main(book, page),
                   render_book_nav(book, root_prefix(page)), "resource", book)
    if page := book["worksheet_page"]:
        prefix = root_prefix(page)
        write_page(template, page, "Pracovné listy", worksheet_page(book, prefix),
                   render_book_nav(book, prefix, active_page=page), "worksheets", book)
        write_if_changed(ROOT / worksheet_answers_path(book["id"]), worksheet_answer_data(book))

    for meta, data in book["chapters"]:
        page = meta["page"]
        prefix = root_prefix(page)
        is_chapter = meta["kind"] == "chapter"
        render = render_chapter if is_chapter else render_resource
        main, local_nav = render(book, meta, data, prefix)
        nav = local_nav if is_chapter else render_book_nav(book, prefix, active_year=meta.get("year")) + local_nav
        write_page(template, page, meta["title"], main, nav, "chapter" if is_chapter else "resource", book,
                   source=data.get("source") if not is_chapter else None)
        if book["legacy"] and meta["id"] != "uvod":
            write_if_changed(ROOT / "kapitoly" / f'{meta["id"]}.html',
                             legacy_page(f"../{page}", meta["title"]))


def write_app_pages(template):
    for page, (title, _) in APP_PAGES.items():
        prefix = root_prefix(page)
        content = (WEB / "aplikacia" / Path(page).name).read_text(encoding="utf-8").rstrip()
        main = (
            overview_header(prefix, [], title)
            + app_links(prefix, page)
            + f'<div class="app-info-content">{content}</div>'
        )
        write_page(template, page, title, main, "", "app-info")


def build():
    library = read_data("subjects.json")
    books = [load_book(spec) for spec in library["subjects"]]
    if len({book["id"] for book in books}) != len(books):
        raise ValueError("Identifikátory predmetov sa nesmú opakovať")
    legacy = [book for book in books if book["legacy"]]
    if len(legacy) > 1:
        raise ValueError("Staré adresy môže používať iba jeden predmet")

    payload = json.dumps(build_entries(books), ensure_ascii=False, separators=(",", ":"))
    version = hashlib.sha256(payload.encode()).hexdigest()[:10]
    write_if_changed(ROOT / "vyhladavanie.js", f"window.fytSearchIndex = {payload};\n")

    template = (WEB / "index.template.html").read_text(encoding="utf-8")
    search_dialog = (WEB / "search.template.html").read_text(encoding="utf-8").rstrip()
    template = {
        "html": template.replace("@@SEARCH_DIALOG@@", search_dialog),
        "search_src": f"vyhladavanie.js?v={version}",
        "css": "\n".join((WEB / file).read_text(encoding="utf-8").rstrip() for file in (
            "styles.css", "library.css", "tables.css", "lesson-presentation.css", "chapter-sections.css", "search.css",
            "reading-progress.css",
        )),
        "script": "\n".join((WEB / file).read_text(encoding="utf-8").rstrip()
                             for file in ("reading-progress.js", "app.js", "search.js")),
        "worksheets_css": (WEB / "worksheets.css").read_text(encoding="utf-8").rstrip(),
        "worksheets_script": (WEB / "worksheets.js").read_text(encoding="utf-8").rstrip(),
        "app_info_css": (WEB / "app-info.css").read_text(encoding="utf-8").rstrip(),
        "library_shelf_css": (WEB / "library-shelf.css").read_text(encoding="utf-8").rstrip(),
    }
    write_page(template, "index.html", library["title"], library_main(library["title"], books),
               "", "library", early_script=legacy_library_router(legacy[0]) if legacy else "")
    write_app_pages(template)
    for book in books:
        write_book(template, book)


if __name__ == "__main__":
    build()
