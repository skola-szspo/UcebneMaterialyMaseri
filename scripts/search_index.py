"""Build the compact search data used by the static reader and its filters."""

import re


INTRO = 'uvod'
CAPTION_TYPE = re.compile(r'^(Obrázok|Tabuľka)\s+\d+\b', re.IGNORECASE)


def chapter_path(chapter_id):
    return 'index.html' if chapter_id == INTRO else f'kapitoly/{chapter_id}.html'


def clean(text):
    return ' '.join(text.split())


def source_heading(block, parts):
    if block.get('title'):
        return clean(block['title'])
    paragraphs = block.get('paragraphs', [])
    if not paragraphs:
        return ''
    line = paragraphs[0].split('\n')[0].strip()
    if len(line) > 80 or line.endswith(('.', '!', '?')) or len(parts) < 2:
        return ''
    return clean(line)


def block_text(block):
    parts = list(block.get('paragraphs', []))
    if block.get('items'):
        parts.append(' · '.join(clean(item) for item in block['items']))
    parts.extend(block.get('trailingParagraphs', []))
    table = block.get('table')
    if table:
        rows = [table.get('headers', []), *table['rows']]
        parts.extend(' · '.join(clean(cell) for cell in row if cell.strip()) for row in rows)
    figure = block.get('figure')
    if figure:
        alt = figure.get('alt', '')
        if alt and not alt.startswith('Obrázok z časti '):
            parts.append(alt)
        parts.append(figure.get('caption', ''))
    return list(dict.fromkeys(clean(part) for part in parts if part.strip()))


def build_entries(chapters, glossary, reviews):
    """Return catalogue metadata and search entries with stable generated anchors.

    Search rows contain chapter ID, target anchor, type, contextual title,
    excerpt candidates, lesson title, and optional source glossary aliases.
    """
    catalogue, entries = [], []
    by_path = {}
    for meta, data in chapters:
        chapter_id = meta['id']
        page = chapter_path(chapter_id)
        by_path[page] = chapter_id
        catalogue.append({
            'id': chapter_id, 'page': page, 'title': meta['title'],
            'year': meta['year'], 'kind': meta['kind'],
        })
        entries.append([chapter_id, 'kapitola-1' if chapter_id == INTRO else 'obsah', 'chapter', meta['title'], [], '', []])
        for lesson in data['lessons']:
            lesson_id = lesson['id']
            lesson_title = lesson['title']
            entries.append([chapter_id, lesson_id, 'lesson', lesson_title, [], '', []])
            blocks = lesson['blocks']
            for position, block in enumerate(blocks):
                block_id = f'{lesson_id}-{block["id"]}'
                parts = block_text(block)
                heading = source_heading(block, parts)
                kind = 'table' if 'table' in block else 'figure' if 'figure' in block else 'text'
                caption = CAPTION_TYPE.match(parts[0]) if block.get('kind') == 'caption' and parts else None
                if caption:
                    kind = 'figure' if caption[1].casefold() == 'obrázok' else 'table'
                    heading = parts[0]
                if parts:
                    # No duplicate title in the excerpt, including case and final punctuation.
                    distinct = [part for part in parts if part.casefold().rstrip('.: ') != heading.casefold().rstrip('.: ')]
                    result = [chapter_id, block_id, kind, heading, distinct, lesson_title, []]
                    # Several Word labels precede their list in a separate
                    # block. Show that list as context without indexing its
                    # words twice and sending those matches to the label.
                    if kind == 'text' and not any(len(part) >= 45 for part in distinct) and position + 1 < len(blocks):
                        following = blocks[position + 1]
                        if following.get('items') and not following.get('title') and not following.get('paragraphs'):
                            result.append(' · '.join(clean(item) for item in following['items'][:3]))
                    entries.append(result)
                for index, event in enumerate(block.get('timeline', []), 1):
                    entries.append([chapter_id, f'{block_id}-udalost-{index}', 'text', event['title'],
                                    [clean(event['text'])], lesson_title, []])
            for question in lesson.get('questions', reviews.get(lesson_id, [])):
                entries.append([chapter_id, f'{lesson_id}-otazka-{question["id"]}', 'question', question['question'],
                                [clean(question['answer'])], lesson_title, []])
    for entry in glossary:
        chapter_id = by_path.get(entry.get('page'), INTRO)
        entries.append([chapter_id, 'pojem-' + entry['id'], 'term', entry['term'],
                        [clean(entry['definition'])], '', entry.get('aliases', [])])
    return {'chapters': catalogue, 'entries': entries}
