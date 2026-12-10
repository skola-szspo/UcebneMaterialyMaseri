"""Shared paths and navigation for the library and each subject."""
import json
from html import escape
from pathlib import Path


def root_prefix(page):
    return "../" * page.count("/") or "./"


def subject_path(subject_id):
    return f"predmety/{subject_id}/index.html"


def year_path(subject_id, year):
    return f"predmety/{subject_id}/rocnik-{year}.html"


def chapter_path(subject_id, meta):
    if meta["kind"] == "plan":
        return f'predmety/{subject_id}/plany/rocnik-{meta["year"]}.html'
    folder = "kapitoly" if meta["kind"] == "chapter" else "podklady"
    return f'predmety/{subject_id}/{folder}/{meta["id"]}.html'


def subject_years(book):
    return sorted({meta["year"] for meta, _ in book["chapters"] if meta.get("year")})


def breadcrumb(prefix, parents):
    links = [("Učebnice", "index.html"), *parents]
    trail = "".join(f'<li><a href="{prefix}{escape(path)}">{escape(label)}</a></li>' for label, path in links)
    return f'<nav class="crumbs" aria-label="Cesta v učebnici"><ol>{trail}</ol></nav>'


def overview_header(prefix, parents, title, kicker=""):
    trail = breadcrumb(prefix, parents) if parents is not None else ""
    eyebrow = f'<p class="library-kicker">{escape(kicker)}</p>' if kicker else ""
    return (
        f'<header class="library-heading">{trail}{eyebrow}'
        f'<h1 id="page-heading" tabindex="-1">{escape(title)}</h1></header>'
    )


def card_link(prefix, href, title, code="", detail=""):
    code_html = f'<span class="library-code">{escape(code)}</span>' if code else ""
    detail_html = f'<span class="library-card-detail">{escape(detail)}</span>' if detail else ""
    return (
        f'<li><a class="library-card" href="{prefix}{escape(href)}">'
        f'{code_html}<span class="library-card-title">{escape(title)}</span>{detail_html}</a></li>'
    )


def library_main(title, books):
    entries = []
    for book in books:
        chapter_count = sum(meta["kind"] == "chapter" for meta, _ in book["chapters"])
        year_count = len(subject_years(book))
        year_label = "ročník" if year_count == 1 else "ročníky" if 2 <= year_count <= 4 else "ročníkov"
        chapter_label = "kapitola" if chapter_count == 1 else "kapitoly" if 2 <= chapter_count <= 4 else "kapitol"
        detail = f"{chapter_count} {chapter_label}"
        if year_count:
            detail = f"{year_count} {year_label} · {detail}"
        entries.append(card_link("./", subject_path(book["id"]), book["title"], book["code"], detail))
    return (
        overview_header("./", None, title, "Digitálna knižnica")
        + '<section class="continue-reading" data-reading-resume="" hidden></section>'
        + '<section class="library-section" aria-labelledby="subjects-heading">'
        + '<h2 id="subjects-heading" tabindex="-1">Predmety</h2>'
        + '<ul class="library-grid">' + "".join(entries) + "</ul></section>"
    )


def subject_main(book):
    prefix = root_prefix(subject_path(book["id"]))
    years = "".join(
        card_link(prefix, year_path(book["id"], year), f"{year}. ročník")
        for year in subject_years(book)
    )
    supplements = [card_link(prefix, book["glossary_page"], "Slovník pojmov")] if book["glossary"] else []
    supplements.extend(
        card_link(prefix, meta["page"], meta["title"])
        for meta, _ in book["chapters"] if meta["kind"] not in {"chapter", "plan"}
    )
    if any(meta["kind"] == "plan" for meta, _ in book["chapters"]):
        supplements.append(card_link(prefix, f'predmety/{book["id"]}/ucebne-plany.html', "Učebné plány"))
    references = (
        '<section class="library-section" aria-labelledby="references-heading">'
        '<h2 id="references-heading">Podklady</h2>'
        '<ul class="library-grid">' + "".join(supplements) + "</ul></section>"
    ) if supplements else ""
    worksheets = (
        '<section class="library-section" aria-labelledby="study-tools-heading">'
        '<h2 id="study-tools-heading">Nástroje na učenie</h2>'
        '<ul class="library-grid">'
        + card_link(prefix, book["worksheet_page"], "Pracovné listy", detail="Otázky z vybraných tém a samostatný hárok odpovedí")
        + '</ul></section>'
    ) if book["worksheet_page"] else ""
    return (
        overview_header(prefix, [], book["title"], book["code"])
        + f'<section class="continue-reading" data-reading-resume="{escape(book["id"])}" hidden></section>'
        + '<section class="library-section" id="kapitoly" aria-labelledby="years-heading">'
        + '<h2 id="years-heading" tabindex="-1">Ročníky</h2>'
        + '<ul class="library-grid library-grid--years">' + years + "</ul></section>"
        + worksheets + references
    )


def plan_links(book, prefix, year=None):
    return "".join(
        f'<li><a href="{prefix}{escape(meta["page"])}">{escape(meta["title"])}</a></li>'
        for meta, _ in book["chapters"]
        if meta["kind"] == "plan" and (year is None or year == meta["year"])
    )


def year_main(book, year):
    prefix = root_prefix(year_path(book["id"], year))
    parents = [(book["title"], subject_path(book["id"]))]
    chapters = []
    for meta, _ in book["chapters"]:
        if meta["kind"] != "chapter" or meta["year"] != year:
            continue
        number = f'<span class="year-chapter-number">{meta["number"]}</span>' if meta.get("number") else ""
        chapters.append(
            f'<li><a href="{prefix}{escape(meta["page"])}">{number}<span>{escape(meta["title"])}</span></a></li>'
        )
    plans = plan_links(book, prefix, year)
    supplemental = (
        '<section class="library-section" aria-labelledby="plan-heading">'
        '<h2 id="plan-heading">Učebný plán</h2><ul class="year-chapters">' + plans + "</ul></section>"
    ) if plans else ""
    worksheets = (
        f'<a class="review-jump year-worksheet" href="{prefix}{book["worksheet_page"]}?rocnik={year}">'
        'Vytvoriť pracovný list</a>'
    ) if book["worksheet_page"] else ""
    return (
        overview_header(prefix, parents, f"{year}. ročník")
        + worksheets
        + '<section class="library-section" id="kapitoly" aria-labelledby="chapters-heading">'
        + '<h2 id="chapters-heading" tabindex="-1">Kapitoly</h2>'
        + '<ol class="year-chapters">' + "".join(chapters) + "</ol></section>"
        + supplemental
    )


def plans_main(book, page):
    prefix = root_prefix(page)
    return (
        overview_header(prefix, [(book["title"], subject_path(book["id"]))], "Učebné plány")
        + '<ul class="year-chapters">' + plan_links(book, prefix) + "</ul>"
    )


def render_book_nav(book, prefix, active_year=None, active_page=""):
    if book is None:
        return ""
    book_path = subject_path(book["id"])
    chapter_list = [
        '<div class="nav-book">',
        '<p class="nav-label">Predmet</p>',
        f'<a class="nav-home" href="{prefix}{book_path}">{escape(book["title"])}</a>',
        f'<a href="{prefix}index.html#subjects-heading">Všetky predmety</a>',
        '<ul class="nav-years">',
    ]
    for year in subject_years(book):
        selected = ' aria-current="true"' if year == active_year else ""
        chapter_list.append(f'<li><a href="{prefix}{year_path(book["id"], year)}"{selected}>{year}. ročník</a></li>')
    chapter_list.append("</ul>")
    if book["glossary"]:
        current = ' aria-current="page"' if active_page == book["glossary_page"] else ""
        chapter_list.append(f'<a href="{prefix}{book["glossary_page"]}"{current}>Slovník pojmov</a>')
    if book["worksheet_page"]:
        current = ' aria-current="page"' if active_page == book["worksheet_page"] else ""
        chapter_list.append(f'<a href="{prefix}{book["worksheet_page"]}"{current}>Pracovné listy</a>')
    chapter_list.append("</div>")
    return "\n".join(chapter_list)


def js_literal(value):
    return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")


def legacy_page(destination, title):
    route = escape(destination)
    return f"""<!doctype html>
<html lang="sk">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(title)}</title>
  <link rel="canonical" href="{route}">
  <script>
    const destination = new URL({js_literal(destination)}, location.href);
    destination.search = location.search;
    destination.hash = location.hash;
    location.replace(destination);
  </script>
</head>
<body>
  <main><p><a href="{route}">Otvoriť {escape(title)}</a></p></main>
</body>
</html>
"""


def legacy_library_router(book):
    if not book:
        return ""
    targets = {"kapitoly": subject_path(book["id"]) + "#kapitoly", "catalog-heading": subject_path(book["id"]) + "#kapitoly"}
    for year in subject_years(book):
        for anchor in (f"rocnik-{year}", f"rocnik-{year}-title"):
            targets[anchor] = year_path(book["id"], year)
    if book["glossary"]:
        for anchor in ["glossary", "glossary-heading", *(f'pojem-{term["id"]}' for term in book["glossary"])]:
            targets[anchor] = f'{book["glossary_page"]}#{anchor}'
    intro = next(((meta, data) for meta, data in book["chapters"] if meta["id"] == "uvod"), None)
    if intro:
        meta, data = intro
        targets["kapitola-1"] = meta["page"] + "#obsah"
        targets["intro-heading"] = meta["page"] + "#obsah"
        for lesson in data["lessons"]:
            anchors = {lesson["id"], f'{lesson["id"]}-heading', f'{lesson["id"]}-review'}
            for block in lesson["blocks"]:
                base = f'{lesson["id"]}-{block["id"]}'
                anchors.update((base, base + "-title"))
                for i, _ in enumerate(block.get("timeline", []), 1):
                    anchors.add(f"{base}-udalost-{i}")
            anchors.update(f'{lesson["id"]}-otazka-{q["id"]}' for q in lesson.get("questions", []))
            for anchor in sorted(anchors):
                targets[anchor] = f'{meta["page"]}#{anchor}'
    return f"""  <script>
    (() => {{
      const routes = {js_literal(targets)};
      const target = routes[location.hash.slice(1)];
      if (typeof target !== 'string') return;
      const destination = new URL(target, location.href);
      destination.search = location.search;
      location.replace(destination);
    }})();
  </script>"""
