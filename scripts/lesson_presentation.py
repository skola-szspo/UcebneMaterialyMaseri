"""Present headings and numbered captions from the source without changing the curriculum data."""

import re
from collections import defaultdict
from pathlib import Path


CAPTION = re.compile(r"(?<!\w)Obrázok\s+([0-9]+)(?=\s|$)")
IMAGE = re.compile(r"^image([0-9]+)[.\-]")
SOURCE_FIELDS = (
    ("paragraphs", ("paragraphRuns",)),
    ("items", ("itemRuns", "listMeta")),
    ("trailingParagraphs", ()),
)
CLINICAL = re.compile(
    r"^[\s!]*(?:(?:(?:všeobecné|absolútne|relatívne|miestne|lokálne|celkové|špecifické|ďalšie)\s+)?"
    r"kontraindikáci[eí]\b|pozor\b|(?:nikdy\s+)?nemasírujeme\b|"
    r"nikdy\s+nemasírovať\b|nesmú\s+vzniknúť\b)", re.IGNORECASE,
)
SAFETY = re.compile(
    r"^\s*(?:hygienické zásady|bezpečnostné zásady|zásady bezpečnosti|bezpečnostné upozornenie)\b",
    re.IGNORECASE,
)
HEADING_LABEL = re.compile(
    r"^(?:\d+[.)]\s*)?(?:trenie|vytieranie|roztieranie|hnetenie|tepanie|chvenie|hmaty?|"
    r"postup|príprava|poloha|masáž|zostava|technika|smer|dávkovanie|aplikácia|"
    r"základné|ostatné|rozdelenie|účinky|využitie|indikácie|kontraindikácie|"
    r"diagnostika|liečba|história)\b",
    re.IGNORECASE,
)
ANATOMY_LABELS = {
    "bedro", "brada", "brucho", "chrbát", "čelo", "členkový kĺb", "dlaň", "hrudník",
    "koleno", "kolenný kĺb", "krk", "lýtko", "na prednej strane", "na zadnej strane", "noha",
    "päta", "plece", "predkolenie", "predlaktie", "priehlavok", "prsty", "rameno", "ruka",
    "sedacie svaly", "stehno", "stupaj", "šija", "zápästie",
}
FULL_BOLD = re.compile(r"(?:\s*<strong>[^<>]+</strong>\s*)+")


def note_kind(plain):
    if CLINICAL.match(plain):
        return "clinical"
    if SAFETY.match(plain):
        return "safety"
    return ""


def list_item_class(plain):
    """Return a class for an item that itself opens with a source warning."""
    kind = note_kind(plain)
    return f"{kind}-note" if kind else ""


def short_label(plain):
    label = plain.strip()
    return bool(label and len(label) <= 75 and len(label.split()) <= 10 and label[-1] not in ".!?,;")


def render_paragraph(content, plain, heading_tag="h3"):
    """Render standalone source labels as headings and mark explicit warnings."""
    label = plain.strip()
    kind = note_kind(label)
    marked = FULL_BOLD.fullmatch(content.replace("<em>", "").replace("</em>", ""))
    named_heading = HEADING_LABEL.match(label) or label.rstrip(":").casefold() in ANATOMY_LABELS
    if short_label(label) and marked and named_heading:
        classes = f"lesson-label {kind}-heading" if kind else "lesson-label"
        tag = heading_tag if heading_tag in {"h3", "h4", "h5", "h6"} else "h3"
        return f'<{tag} class="{classes}">{content}</{tag}>'
    classes = f' class="{kind}-note"' if kind else ""
    return f"<p{classes}>{content}</p>"


def figure_locations(lessons):
    found = defaultdict(list)
    for lesson in lessons:
        for block in lesson["blocks"]:
            figure = block.get("figure")
            if not figure or figure.get("caption"):
                continue
            image = IMAGE.match(Path(figure["src"]).name)
            if image:
                found[int(image[1])].append((lesson["id"], block))
    return found


def compact(value):
    return " ".join(value.split())


def trim_caption_runs(runs, prefix, first_number):
    """Keep every formatting run in the instructional text preceding a caption."""
    if not runs or not prefix:
        return []
    raw = "".join(run["text"] for run in runs)
    marker = next((match for match in CAPTION.finditer(raw) if match[1] == first_number), None)
    if not marker or compact(raw[:marker.start()]) != compact(prefix):
        return None
    limit = len(raw[:marker.start()].rstrip())
    kept = []
    for run in runs:
        if not limit:
            break
        content = run["text"][:limit]
        kept.append({**run, "text": content})
        limit -= len(content)
    return kept


def caption_plan(plain, runs, figures, reserved, caption_images):
    matches = list(CAPTION.finditer(plain))
    if not matches:
        return None
    prefix = plain[:matches[0].start()].rstrip()
    kept_runs = trim_caption_runs(runs, prefix, matches[0][1])
    if kept_runs is None:
        return None

    moves = []
    for index, match in enumerate(matches):
        number = match[1]
        asset_numbers = caption_images.get(number, [])
        if not asset_numbers or number in reserved or any(not figures.get(asset) for asset in asset_numbers):
            return None
        end = matches[index + 1].start() if index + 1 < len(matches) else len(plain)
        caption = plain[match.start():end].rstrip()
        if not caption[match.end() - match.start():].strip():
            return None
        group = [location for asset in asset_numbers for location in figures[asset]]
        moves.append((number, caption, group))
    return prefix, kept_runs, moves


def relocate_caption(lesson_id, move):
    number, caption, group = move
    caption_id = f"obrazok-{number}-popis"
    alt = CAPTION.sub("", caption, count=1).strip()
    blocks = []
    for original_lesson, block in group:
        figure = block["figure"]
        # Borrowed Word alt text sometimes names a different numbered diagram.
        # The verified caption supplies the original subject instead.
        figure["alt"] = alt
        if original_lesson != lesson_id:
            block.setdefault("presentationAliases", []).append(f'{original_lesson}-{block["id"]}')
        if len(group) > 1:
            figure["presentationCaptionId"] = caption_id
        blocks.append(block)
    last = blocks[-1]["figure"]
    last["caption"] = caption
    last["presentationId"] = caption_id
    # The final image is already associated with its own figcaption.
    last.pop("presentationCaptionId", None)
    return blocks


def move_source_captions(block, lesson_id, figures, reserved, moved, caption_images):
    relocated = []
    for field, aligned_fields in SOURCE_FIELDS:
        values = block.get(field, [])
        if not any(CAPTION.search(value) for value in values):
            continue
        originals = {name: block[name] for name in aligned_fields if name in block}
        aligned = {name: [] for name in originals}
        runs_name = "itemRuns" if field == "items" else "paragraphRuns" if field == "paragraphs" else ""
        original_runs = originals.get(runs_name, [])
        remaining = []
        for index, original in enumerate(values):
            runs = original_runs[index] if index < len(original_runs) else []
            plan = caption_plan(original, runs, figures, reserved, caption_images)
            if plan:
                value, runs, moves = plan
                for move in moves:
                    reserved.add(move[0])
                    newly_placed = relocate_caption(lesson_id, move)
                    moved.update(id(item) for item in newly_placed)
                    relocated.extend(newly_placed)
                if not value:
                    continue
            else:
                value = original
            remaining.append(value)
            for name, result in aligned.items():
                metadata = originals[name]
                result.append(runs if name == runs_name else metadata[index] if index < len(metadata) else {})
        block[field] = remaining
        block.update(aligned)
    return relocated


def has_content(block):
    return any(block.get(field) for field in ("title", "paragraphs", "items", "trailingParagraphs", "figure", "table", "timeline"))


def mark_following_lists(blocks):
    previous_note = ""
    for block in blocks:
        paragraphs = block.get("paragraphs", [])
        if paragraphs:
            last = paragraphs[-1]
            previous_note = note_kind(last) if short_label(last) and " – " not in last else ""
        if previous_note and block.get("items"):
            block["presentationListKind"] = previous_note
        elif block.get("table") or block.get("title") or block.get("trailingParagraphs"):
            previous_note = ""


def prepare_lessons(lessons, caption_images=None):
    """Move exact source captions to verified figures in transient build data.

    Preserves section IDs and old caption/figure fragments through aliases.
    Source JSON and the original teaching text are left intact.
    """
    figures = figure_locations(lessons) if caption_images else {}
    if not figures:
        for lesson in lessons:
            mark_following_lists(lesson["blocks"])
        return
    reserved = set()
    moved = set()
    placements = {}
    for lesson in lessons:
        for block in lesson["blocks"]:
            relocated = move_source_captions(block, lesson["id"], figures, reserved, moved, caption_images)
            if relocated:
                if not has_content(block):
                    relocated[0].setdefault("presentationAliases", []).append(f'{lesson["id"]}-{block["id"]}')
                placements[id(block)] = relocated

    for lesson in lessons:
        blocks = []
        for block in lesson["blocks"]:
            relocated = placements.get(id(block), [])
            if id(block) not in moved and (not relocated or has_content(block)):
                blocks.append(block)
            blocks.extend(relocated)
        lesson["blocks"] = blocks
        mark_following_lists(blocks)


def prepare_table_captions(lessons, presentation):
    """Keep Word table captions with their corresponding grid or raster image."""
    blocks = {
        f'{lesson["id"]}-{block["id"]}': (lesson["blocks"], block)
        for lesson in lessons for block in lesson["blocks"]
    }
    for anchor, settings in presentation.items():
        _, target = blocks[anchor]
        if "caption" in settings:
            target["table"]["caption"] = settings["caption"]
        if source_anchor := settings.get("captionFrom"):
            siblings, source = blocks[source_anchor]
            if source["kind"] != "caption" or len(source.get("paragraphs", [])) != 1:
                raise ValueError(f"Očakávaný samostatný popis tabuľky: {source_anchor}")
            target["figure"]["caption"] = source["paragraphs"][0]
            target["figure"]["alt"] = settings["alt"]
            target.setdefault("presentationAliases", []).append(source_anchor)
            siblings.remove(source)
