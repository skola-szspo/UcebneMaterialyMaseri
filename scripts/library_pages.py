"""Shared paths and navigation for the library and each subject."""
import json
from html import escape


APP_PAGES = {
    "aplikacia/index.html": ("SZS Maser pre iPhone", "O aplikácii"),
    "aplikacia/podpora.html": ("Podpora SZS Maser", "Podpora"),
    "aplikacia/ochrana-sukromia.html": ("Ochrana súkromia SZS Maser", "Ochrana súkromia"),
}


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


def cover_plate(book, prefix):
    cover = book.get("cover")
    if not cover:
        return ""
    src = escape(prefix + cover)
    return f'<span class="cover-plate" aria-hidden="true"><img src="{src}" alt="" decoding="async"></span>'


def term_count(count, one, few, many):
    return f"{count} {one if count == 1 else few if 2 <= count <= 4 else many}"


def chapter_count(book, year=None):
    count = sum(meta["kind"] == "chapter" and (year is None or meta["year"] == year) for meta, _ in book["chapters"])
    return term_count(count, "kapitola", "kapitoly", "kapitol")


def tool_link(prefix, href, title, detail=""):
    description = f'<span class="library-detail">{escape(detail)}</span>' if detail else ""
    return (
        f'<li><a class="contents-link" href="{prefix}{escape(href)}">'
        f'<span><strong>{escape(title)}</strong>{description}</span></a></li>'
    )


def shelf_book(book):
    plate = cover_plate(book, "./")
    years = subject_years(book)
    detail = escape(chapter_count(book))
    year_shortcuts = ""
    if years:
        year_count = term_count(len(years), "ročník", "ročníky", "ročníkov")
        detail = f'<span class="shelf-year-summary">{year_count} · </span>{detail}'
        links = "".join(
            f'<li><a href="./{year_path(book["id"], year)}">{year}. ročník</a></li>'
            for year in years
        )
        year_shortcuts = (
            f'<nav class="shelf-year-links" aria-label="Ročníky učebnice {escape(book["title"])}">'
            f'<ul>{links}</ul></nav>'
        )
    style = " has-cover" if plate else ""
    return (
        f'<li class="shelf-item"><a class="library-card shelf-book{style}" href="./{subject_path(book["id"])}">'
        '<span class="shelf-copy">'
        f'<span class="library-code">{escape(book["code"])}</span>'
        f'<span class="shelf-title">{escape(book["title"])}</span>'
        f'<span class="library-detail">{detail}</span>'
        '<span class="shelf-action">Otvoriť učebnicu</span>'
        f'</span>{plate}</a>{year_shortcuts}</li>'
    )


def app_links(prefix, active_page=""):
    links = []
    for page, (_, label) in APP_PAGES.items():
        current = ' aria-current="page"' if page == active_page else ""
        links.append(f'<li><a href="{prefix}{page}"{current}>{label}</a></li>')
    return '<nav aria-label="Informácie o aplikácii"><ul class="app-links">' + "".join(links) + "</ul></nav>"


def library_main(title, books):
    entries = "".join(shelf_book(book) for book in books)
    return (
        overview_header("./", None, title)
        + '<section class="continue-reading" data-reading-resume="" hidden></section>'
        + '<section class="library-section" aria-labelledby="subjects-heading">'
        + '<h2 id="subjects-heading" tabindex="-1">Predmety</h2>'
        + f'<ul class="library-shelf">{entries}</ul></section>'
        + f'<footer class="footer">{app_links("./")}</footer>'
    )


def subject_masthead(book, prefix):
    plate = cover_plate(book, prefix)
    style = " has-cover" if plate else ""
    return (
        f'<header class="library-heading subject-heading">{breadcrumb(prefix, [])}'
        f'<div class="subject-masthead{style}"><div class="subject-identity">'
        f'<p class="library-code">{escape(book["code"])}</p>'
        f'<h1 id="page-heading" tabindex="-1">{escape(book["title"])}</h1>'
        f'</div>{plate}</div></header>'
    )


def year_link(book, prefix, year):
    route = year_path(book["id"], year)
    return (
        f'<li><a class="contents-link year-link" href="{prefix}{route}">'
        f'<strong>{year}. ročník</strong>'
        f'<span class="library-detail">{chapter_count(book, year)}</span></a></li>'
    )


def subject_main(book):
    prefix = root_prefix(subject_path(book["id"]))
    years = "".join(year_link(book, prefix, year) for year in subject_years(book))
    supplements = [tool_link(prefix, book["glossary_page"], "Slovník pojmov")] if book["glossary"] else []
    if book["worksheet_page"]:
        supplements.append(tool_link(prefix, book["worksheet_page"], "Pracovné listy"))
    supplements.extend(
        tool_link(prefix, meta["page"], meta["title"])
        for meta, _ in book["chapters"] if meta["kind"] not in {"chapter", "plan"}
    )
    if any(meta["kind"] == "plan" for meta, _ in book["chapters"]):
        supplements.append(tool_link(prefix, f'predmety/{book["id"]}/ucebne-plany.html', "Učebné plány"))
    references = (
        '<section class="library-section" aria-labelledby="references-heading">'
        '<h2 id="references-heading" tabindex="-1">Podklady</h2>'
        '<ul id="study-tools-heading" class="contents-list contents-tools" tabindex="-1">' + "".join(supplements) + "</ul></section>"
    ) if supplements else ""
    return (
        subject_masthead(book, prefix)
        + f'<section class="continue-reading" data-reading-resume="{escape(book["id"])}" hidden></section>'
        + '<section class="library-section" id="kapitoly" aria-labelledby="years-heading">'
        + '<h2 id="years-heading" tabindex="-1">Ročníky</h2>'
        + f'<ul class="contents-list book-years">{years}</ul></section>'
        + references
    )


def plan_links(book, prefix, year=None):
    return "".join(
        tool_link(prefix, meta["page"], meta["title"])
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
        ordinal = meta.get("number")
        value = f' value="{ordinal}"' if ordinal else ""
        number = f'<span class="year-chapter-number" aria-hidden="true">{ordinal}</span>' if ordinal else ""
        label = f' aria-label="Kapitola {ordinal}. {escape(meta["title"])}"' if ordinal else ""
        chapters.append(
            f'<li{value}><a class="contents-link chapter-link" href="{prefix}{escape(meta["page"])}"{label}>'
            f'{number}<span class="chapter-link-title">{escape(meta["title"])}</span></a></li>'
        )
    plans = plan_links(book, prefix, year)
    supplemental = (
        '<section class="library-section" aria-labelledby="plan-heading">'
        '<h2 id="plan-heading">Učebný plán</h2><ul class="contents-list contents-tools">' + plans + "</ul></section>"
    ) if plans else ""
    worksheets = (
        f'<a class="year-worksheet" href="{prefix}{book["worksheet_page"]}?rocnik={year}">'
        'Vytvoriť pracovný list</a>'
    ) if book["worksheet_page"] else ""
    standards = []
    for meta, _ in book["chapters"]:
        anchor = meta.get("yearAnchors", {}).get(str(year))
        if anchor:
            standards.append(
                f'<a class="year-standards" href="{prefix}{escape(meta["page"])}#{escape(anchor)}">'
                'Vzdelávacie štandardy</a>'
            )
    return (
        overview_header(prefix, parents, f"{year}. ročník")
        + '<section class="library-section" id="kapitoly" aria-labelledby="chapters-heading">'
        + '<div class="contents-heading"><h2 id="chapters-heading" tabindex="-1">Kapitoly</h2>'
        + worksheets + "".join(standards) + '</div>'
        + '<ol class="contents-list year-chapters" role="list">' + "".join(chapters) + "</ol></section>"
        + supplemental
    )


def plans_main(book, page):
    prefix = root_prefix(page)
    return (
        overview_header(prefix, [(book["title"], subject_path(book["id"]))], "Učebné plány")
        + '<ul class="contents-list contents-tools">' + plan_links(book, prefix) + "</ul>"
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
