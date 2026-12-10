"""Organize teaching chapters by purpose, retaining their original source text and links."""

import re
from collections import Counter, defaultdict
from html import escape

from lesson_presentation import note_kind


EXPLANATION = "vyklad"
PROCEDURES = "postupy"
ALERTS = "upozornenia"
REVIEW = "otazky"
SECTIONS = (
    (EXPLANATION, "Výklad"),
    (PROCEDURES, "Postupy"),
    (ALERTS, "Upozornenia"),
    (REVIEW, "Otázky"),
)
FIELDS = (
    ("paragraphs", ("paragraphRuns",)),
    ("items", ("itemRuns", "listMeta")),
    ("trailingParagraphs", ()),
)
ALIGNED = {key for field, aligned in FIELDS for key in (field, *aligned)}
# Only explicit openings establish a different reading context. Unlabelled
# prose and list items inherit the nearby source heading.
ALERT_LABEL = re.compile(
    r"^(?:(?:všeobecné|konkrétne|špecifické|dôležité|hlavné|relatívne|absolútne)\s+)?"
    r"(?:indikácie|kontraindikáci[ae]|hygienické a bezpečnostné|bezpečnosť pri|"
    r"hygiena(?: a bezpečnosť)?|klinické upozorneni[ae])\b", re.I,
)
PROCEDURE_LABEL = re.compile(
    r"^(?:\d+[.)]\s*)?(?:"
    r"(?:základné\s+)?(?:aplikačné techniky|princípy aplikácie|zásady aplikácie|smery účinného pôsobenia|"
    r"smery masážnych hmatov|smer masáže|smer hmatov|sled hmatov)|"
    r"(?:vyšetrovací|pracovný|terapeutický|liečebný) postup|"
    r"postup(?:\s+(?:aplikácie|masáže|liečby|pri|vyšetrenia|na pracovisku))?|"
    r"(?:liečebné možnosti a výkony|priebeh starostlivosti|metodika|dávkovanie|spôsob aplikácie|"
    r"formy aplikácie|možnosti aplikácie|technika aplikácie|poloha (?:maséra|pacienta|klienta)|"
    r"príprava (?:maséra|pacienta|klienta|na masáž|pracoviska)|trvanie (?:masáže|procedúry)|"
    r"dĺžka zostavy|poradie hmatov|masážna zostava|zostav[ay]|vykonanie masáže|diagnostické hmaty|"
    r"základn[éý] hmaty?|jednotlivé hmaty|trenie|vytieranie|roztieranie|hnetenie|tepanie|chvenie)"
    r")\b", re.I,
)
EXPLANATION_LABEL = re.compile(
    r"^(?:účinky|definícia|charakteristika|história|historické? (?:hľadisko|súvislosti)|"
    r"mechanizmus účinku|rozdelenie|kostra|anatómia|anatomicko-fyziologická podstata|"
    r"tkanivá|stavba|zloženie|fyziológia|nálezy reflexných zmien|faktory ovplyvňujúce účinky)\b", re.I,
)
ALERT_INSTRUCTIONS = re.compile(
    r"^(?:pri masáži vynechávame|nemasírujeme|nikdy\s+nemasírujeme|"
    r"pacienta s kontraindikáciou|všetky kontraindikácie|!+\s*pri všetkých procedúrach)\b", re.I,
)
EXPLICIT_CAUTION = re.compile(
    r"\b(?:hmat nesmie|pri bolestivých stavoch a upokojujúcej masáži sa tepanie vynecháva|"
    r"masáž sa nemá vykonávať)\b", re.I,
)


def heading_category(text):
    line = text.strip().lstrip("! ")
    if note_kind(text) or ALERT_LABEL.match(line) or ALERT_INSTRUCTIONS.match(text.strip()) or EXPLICIT_CAUTION.search(line):
        return ALERTS
    if PROCEDURE_LABEL.match(line):
        return PROCEDURES
    if EXPLANATION_LABEL.match(line):
        return EXPLANATION
    return ""


def source_boundary(line):
    """Detect a short introduction to what follows, including Word list labels."""
    return len(line) <= 95 and len(line.split()) <= 12 and not line.endswith((".", "!", "?", "…"))


def persistent_category(kind, line):
    if kind in (EXPLANATION, PROCEDURES) or source_boundary(line) or line.endswith((":", ",")):
        return kind
    return ""


def classify_block(block, context, imported):
    if block["kind"] == "alert" or block.get("presentationListKind") in {"clinical", "safety"}:
        return ALERTS
    title = block.get("title", "")
    direct = heading_category(title)
    if direct == ALERTS:
        return ALERTS
    if block["kind"] in {"definition", "role"} or not imported and not direct:
        return EXPLANATION
    return direct or context


def instructional_parts(block, context, imported, used_ids):
    initial = classify_block(block, context, imported)
    if not imported or block.get("figure") or "table" in block or "timeline" in block or block["kind"] == "caption":
        return [{**block, "sectionKind": initial}], context

    current = initial
    parts = []
    for field, aligned_fields in FIELDS:
        rows = block.get(field, [])
        plain_order = field == "items" and block.get("ordered") and not any(
            item.get("label") for item in block.get("listMeta", [])
        )
        for index, row in enumerate(rows):
            explicit = heading_category(row)
            kind = (explicit or current) if not plain_order else current
            if explicit and not plain_order:
                current = persistent_category(explicit, row.rstrip()) or current
            if not parts or parts[-1]["sectionKind"] != kind:
                metadata = {key: value for key, value in block.items() if key not in ALIGNED}
                if parts:
                    number = len(parts) + 1
                    part_id = f'{block["id"]}-cast-{number}'
                    while part_id in used_ids:
                        number += 1
                        part_id = f'{block["id"]}-cast-{number}'
                    used_ids.add(part_id)
                    metadata["id"] = part_id
                    metadata.pop("title", None)
                    metadata.pop("presentationAliases", None)
                parts.append({**metadata, "sectionKind": kind})
            part = parts[-1]
            part.setdefault(field, []).append(row)
            for name in aligned_fields:
                if name in block:
                    original = block[name]
                    empty = {} if name == "listMeta" else []
                    part.setdefault(name, []).append(original[index] if index < len(original) else empty)

    return (parts or [{**block, "sectionKind": initial}]), current


def prepare_section_blocks(lessons):
    """Assign and split transient blocks without modifying text, figures, or existing IDs."""
    for lesson in lessons:
        original = lesson["blocks"]
        if original and all("sectionKind" in block for block in original):
            continue
        imported = bool(re.fullmatch(r"p[0-9]+", lesson["id"]))
        context = heading_category(lesson["title"]) or EXPLANATION
        used_ids = {block["id"] for block in original}
        prepared = []
        for index, block in enumerate(original):
            parts, context = instructional_parts(block, context, imported, used_ids)
            parts[0]["sectionFirstBlock"] = index == 0
            prepared.extend(parts)
        lesson["blocks"] = prepared


def lesson_number(meta, lesson):
    return f'{meta["number"]}.{lesson["number"]}' if meta.get("number") and lesson.get("number") else ""


def heading_text(meta, lesson):
    number = lesson_number(meta, lesson)
    label = f'<span class="lesson-index">{escape(number)}</span> ' if number else ""
    return label + escape(lesson["title"])


def topic_map(lessons, reviews):
    grouped = defaultdict(list)
    for lesson in lessons:
        grouped[lesson.get("parentId")].append(lesson)

    def topic(lesson, parent_review=""):
        lesson_id = lesson["id"]
        questions = lesson.get("questions", reviews.get(lesson_id, []))
        review = f"#{lesson_id}-review" if questions else parent_review
        blocks = defaultdict(list)
        for block in lesson["blocks"]:
            blocks[block["sectionKind"]].append(block)
        children = [topic(child, review) for child in grouped[lesson_id]]
        own = set(blocks)
        if questions:
            own.add(REVIEW)
        available = own.union(*(child["available"] for child in children))
        canonical = next((section for section in (EXPLANATION, PROCEDURES, ALERTS, REVIEW) if section in own), "")
        if not canonical:
            canonical = next((section for section, _ in SECTIONS if section in available), EXPLANATION)
        # A heading-only source topic still needs a stable legacy fragment.
        available.add(canonical)
        return {
            "lesson": lesson, "blocks": blocks, "children": children, "questions": questions,
            "review": review, "available": available, "canonical": canonical,
        }

    return [topic(lesson) for lesson in grouped[None]]


def contextual_id(topic, category):
    lesson_id = topic["lesson"]["id"]
    return lesson_id if topic["canonical"] == category else f'{category}-{lesson_id}'


def outline_titles(topics):
    titles = [topic["lesson"].get("shortTitle") or topic["lesson"]["title"] for topic in topics]
    parts = [title.partition(" – ") for title in titles]
    prefixes = Counter(prefix for prefix, separator, suffix in parts if separator and suffix)
    shortened = [
        suffix[:1].upper() + suffix[1:] if suffix and prefixes[prefix] >= 3 else title
        for title, (prefix, _, suffix) in zip(titles, parts)
    ]
    occurrences = Counter(title.casefold() for title in shortened)
    return [label if occurrences[label.casefold()] == 1 else title for title, label in zip(titles, shortened)]


def topic_links(meta, topics, category, nested=False):
    rows = []
    for topic, title in zip(topics, outline_titles(topics)):
        if category not in topic["available"]:
            continue
        items = topic_links(meta, topic["children"], category, nested=True)
        link = escape(contextual_id(topic, category))
        number = lesson_number(meta, topic["lesson"])
        label = f'<span class="nav-index">{escape(number)}</span> ' if number else ""
        rows.append(f'<li><a href="#{link}">{label}<span>{escape(title)}</span></a>{items}</li>')
    attrs = ' class="nav-sub"' if nested else ""
    return f'<ul{attrs}>{"".join(rows)}</ul>' if rows else ""


def render_topic(meta, topic, category, prefix, render_block, render_review, depth=0):
    if category not in topic["available"]:
        return ""
    lesson = topic["lesson"]
    lesson_id = escape(lesson["id"])
    target = escape(contextual_id(topic, category))
    title = heading_text(meta, lesson)
    review = escape(topic["review"])
    heading_id = f"{target}-heading"
    level = min(3 + depth, 5)
    heading = f"h{level}"
    block_heading = f"h{level + 1}"
    action = ""
    if review and category != REVIEW:
        count = len(topic["questions"])
        badge = f'<span class="review-count" aria-hidden="true">{count}</span>' if count else ""
        label = "Otázky na zopakovanie" if count else "Otázky k celku"
        action = f'<a class="review-jump" href="{review}">{label}{badge}</a>'
    html = [
        f'<section class="lesson chapter-topic{" sublesson" if depth else ""}" id="{target}" '
        f'aria-labelledby="{heading_id}" data-original-lesson="{lesson_id}" data-review="{review}" tabindex="-1">',
        f'<header class="lesson-heading"><{heading} id="{heading_id}" tabindex="-1">{title}</{heading}>{action}</header>',
    ]
    for block in topic["blocks"].get(category, []):
        visible = {**block, "sectionHeadingId": heading_id}
        html.append(render_block(lesson_id, visible, prefix, block_heading, lesson["title"], block.get("sectionFirstBlock", False)))
    html.extend(render_topic(meta, child, category, prefix, render_block, render_review, depth + 1) for child in topic["children"])
    if category == REVIEW:
        html.append(render_review(lesson, topic["questions"], block_heading))
    html.append("</section>")
    return "\n".join(item for item in html if item)


def render_chapter_sections(meta, lessons, reviews, prefix, render_block, render_review, worksheet_href=""):
    """Render category navigation and readable sections, with or without JavaScript."""
    topics = topic_map(lessons, reviews)
    available = [(category, label) for category, label in SECTIONS if any(category in topic["available"] for topic in topics)]
    if not available:
        return "", available
    multiple_sections = len(available) > 1
    html = []
    if multiple_sections:
        nav = [f'<li><a data-section-link href="#{category}">{label}</a></li>' for category, label in available]
        html.extend(['<nav class="chapter-section-nav" aria-label="Časti kapitoly"><ul>', *nav, "</ul></nav>"])
    single_section = "" if multiple_sections else " data-only-section"
    for category, label in available:
        heading = f"{category}-heading"
        html.extend([
            f'<section class="chapter-content-section" data-chapter-section{single_section} '
            f'id="{category}" aria-labelledby="{heading}" tabindex="-1">',
            f'<h2 id="{heading}" data-search-title tabindex="-1">{label}</h2>',
        ])
        if category == PROCEDURES and any(section == ALERTS for section, _ in available):
            html.append('<a class="review-jump section-related" href="#upozornenia">Upozornenia v kapitole</a>')
        if category == REVIEW:
            html.append('<p class="review-instructions">Najprv odpovedz vlastnými slovami. Potom otvor otázku a porovnaj si odpoveď.</p>')
            if worksheet_href:
                html.append(
                    f'<a class="review-jump section-related" href="{escape(worksheet_href)}">Vytvoriť pracovný list</a>'
                )
        html.extend(render_topic(meta, topic, category, prefix, render_block, render_review) for topic in topics)
        html.append("</section>")
    outlines = [(category, label, topic_links(meta, topics, category)) for category, label in available]
    return "\n".join(item for item in html if item), outlines
