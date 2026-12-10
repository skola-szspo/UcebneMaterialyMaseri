"""Build the compact search data used by the static reader and its filters."""

import re


CAPTION_TYPE = re.compile(r'^(Obrázok|Tabuľka)\s+\d+\b', re.IGNORECASE)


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
        parts.append(table.get('caption', ''))
        rows = [table.get('headers', []), *table['rows']]
        parts.extend(' · '.join(clean(cell) for cell in row if cell.strip()) for row in rows)
    figure = block.get('figure')
    if figure:
        alt = figure.get('alt', '')
        if alt and not alt.startswith('Obrázok z časti '):
            parts.append(alt)
        parts.append(figure.get('caption', ''))
    return list(dict.fromkeys(clean(part) for part in parts if part.strip()))


def build_entries(books):
    """Return catalogue metadata and search entries with stable generated anchors.

    Search rows contain a subject-scoped chapter ID, target anchor, type,
    contextual title, excerpt candidates, lesson title and any aliases.
    """
    subjects, catalogue, entries = [], [], []
    for book in books:
        subject_id = book['id']
        subjects.append({
            'id': subject_id, 'title': book['title'], 'code': book.get('code'),
            'glossaryPage': book['glossary_page'],
        })
        chapter_ids = {}
        for meta, data in book['chapters']:
            chapter_id = f"{subject_id}/{meta['id']}"
            chapter_ids[meta['id']] = chapter_id
            year = meta['year']
            catalogue.append({
                'id': chapter_id, 'subjectId': subject_id, 'page': meta['page'], 'title': meta['title'],
                'year': year, 'yearLabel': meta.get('year_label') or (f'{year}. ročník' if year else 'Podklady a literatúra'),
                'kind': meta['kind'],
            })
            entries.append([chapter_id, 'obsah', 'chapter', meta['title'], [], '', []])
            entries.extend(lesson_entries(chapter_id, data, book['reviews']))
        for entry in book['glossary']:
            chapter_id = chapter_ids[entry['chapter_id']]
            entries.append([chapter_id, 'pojem-' + entry['id'], 'term', entry['term'],
                            [clean(entry['definition'])], '', entry.get('aliases', [])])
    return {'subjects': subjects, 'chapters': catalogue, 'entries': entries}


def lesson_entries(chapter_id, data, reviews):
    for lesson in data['lessons']:
        lesson_id = lesson['id']
        lesson_title = lesson['title']
        yield [chapter_id, lesson_id, 'lesson', lesson_title, [], '', []]
        blocks = lesson['blocks']
        for position, block in enumerate(blocks):
            block_id = f'{lesson_id}-{block["id"]}'
            parts = block_text(block)
            heading = source_heading(block, parts)
            kind = 'table' if 'table' in block else 'figure' if 'figure' in block else 'text'
            caption_text = (block.get('table') or block.get('figure') or {}).get('caption', '')
            if not caption_text and block.get('kind') == 'caption' and parts:
                caption_text = parts[0]
            caption = CAPTION_TYPE.match(caption_text)
            if caption:
                kind = 'figure' if caption[1].casefold() == 'obrázok' else 'table'
                heading = clean(caption_text)
            if parts:
                # Do not repeat the title in the excerpt.
                distinct = [part for part in parts if part.casefold().rstrip('.: ') != heading.casefold().rstrip('.: ')]
                result = [chapter_id, block_id, kind, heading, distinct, lesson_title, []]
                # Word can put a label and its list in separate blocks. Use
                # the list as context but index its words at their own anchor.
                if kind == 'text' and not any(len(part) >= 45 for part in distinct) and position + 1 < len(blocks):
                    following = blocks[position + 1]
                    if following.get('items') and not following.get('title') and not following.get('paragraphs'):
                        result.append(' · '.join(clean(item) for item in following['items'][:3]))
                yield result
            for index, event in enumerate(block.get('timeline', []), 1):
                yield [chapter_id, f'{block_id}-udalost-{index}', 'text', event['title'],
                       [clean(event['text'])], lesson_title, []]
        for question in lesson.get('questions', reviews.get(lesson_id, [])):
            yield [chapter_id, f'{lesson_id}-otazka-{question["id"]}', 'question', question['question'],
                   [clean(question['answer'])], lesson_title, []]
