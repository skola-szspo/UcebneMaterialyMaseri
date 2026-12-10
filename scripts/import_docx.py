#!/usr/bin/env python3
"""Import the FYT Word source into the catalogue and reusable lesson data.

Usage: python3 scripts/import_docx.py [FYT 2026+tvvp.docx]
Pillow is used only by the importer to retain the visible Word image crops and
strip private image metadata. The generated website doesn't depend on Pillow.
"""

import argparse
from collections import Counter, defaultdict
from io import BytesIO
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from PIL import Image, ImageOps


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DOCX = ROOT / 'FYT 2026+tvvp.docx'
NS = {
    'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
    'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
    'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
    'wp': 'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing',
    'pic': 'http://schemas.openxmlformats.org/drawingml/2006/picture',
}
HEADING_STYLES = {'heading 1': 1, 'heading 2': 2, 'heading 4': 4}
SOURCE_CHAPTER_ONE = range(56, 214)
GENERATED_INDEX_START = 5412
LITERATURE_START = 5519
TABLE_HEADERS = {3, 4, 5, 6, 7, 8, 9, 10, 11, 12}
TABLE_KIND = {'text': 'text', 'list': 'text', 'note': 'text', 'caption': 'caption'}
SPACE = re.compile(r'[\t \u00a0]+')
CAPTION = re.compile(r'^(Obrázok|Tabuľka)\s+\d+\b', re.I)
FRONT_FIGURE_ALT = {
    'p0': 'Logo Strednej zdravotníckej školy v Prešove.',
    'p2': 'Masážne stoly v školskej učebni.',
}
FIXES = {
    'fyzikálnych predmetov': 'fyzikálnych podnetov',
    'implantovaný kardiostimulátorom': 'implantovaný kardiostimulátor',
    'myoskeletárneho systému': 'muskuloskeletálneho systému',
    'Shultza-Arndta': 'Schultza-Arndta',
    '5. str. p.n.l.': '5. stor. p. n. l.',
    'vakuová jenotka': 'vákuová jednotka',
    'vákuová jenotka': 'vákuová jednotka',
    'vegetatatívneho': 'vegetatívneho',
    'Vegetatatívne': 'Vegetatívne',
    'medzi organizmim a prostredím': 'medzi organizmom a prostredím',
    'VäZIVOVÁ': 'VÄZIVOVÁ',
    'Interné učebné texzy.': 'Interné učebné texty.',
    '5370 Mmasér/masérka': '5370 M masér/masérka',
    '5370 Nmasér/masérka': '5370 N masér/masérka',
}


def name(prefix, local):
    return f'{{{NS[prefix]}}}{local}'


def word(node, path, default=None):
    child = node.find(path, NS)
    return child.get(name('w', 'val'), default) if child is not None else default


def compact(text):
    return '\n'.join(SPACE.sub(' ', line).strip() for line in text.split('\n')).strip()


def fixed(text):
    for wrong, right in FIXES.items():
        text = text.replace(wrong, right)
    return text


def active(prop, key):
    flag = prop.find(f'w:{key}', NS) if prop is not None else None
    return flag is not None and flag.get(name('w', 'val'), '1') not in ('0', 'false', 'off')


def write_json(file, value):
    file.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def letters(value):
    result = ''
    while value:
        value, modulo = divmod(value - 1, 26)
        result = chr(97 + modulo) + result
    return result


def roman(value):
    result = ''
    for number, token in ((1000, 'M'), (900, 'CM'), (500, 'D'), (400, 'CD'), (100, 'C'),
                          (90, 'XC'), (50, 'L'), (40, 'XL'), (10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')):
        count, value = divmod(value, number)
        result += token * count
    return result


class Numbering:
    def __init__(self, tree):
        self.abstract = {
            e.get(name('w', 'abstractNumId')): self.levels(e) for e in tree.findall('w:abstractNum', NS)
        }
        self.instances = {
            e.get(name('w', 'numId')): (word(e, 'w:abstractNumId'), self.overrides(e))
            for e in tree.findall('w:num', NS)
        }
        self.counts = defaultdict(dict)

    @staticmethod
    def level(e):
        return {
            'format': word(e, 'w:numFmt', 'bullet'),
            'template': word(e, 'w:lvlText', '•'),
            'start': int(word(e, 'w:start', '1')),
            'restart': word(e, 'w:lvlRestart'),
        }

    def levels(self, e):
        return {int(lvl.get(name('w', 'ilvl'))): self.level(lvl) for lvl in e.findall('w:lvl', NS)}

    def overrides(self, instance):
        result = {}
        for block in instance.findall('w:lvlOverride', NS):
            level = int(block.get(name('w', 'ilvl')))
            own_level = block.find('w:lvl', NS)
            entry = self.level(own_level) if own_level is not None else {}
            start = word(block, 'w:startOverride')
            if start is not None:
                entry['start'] = int(start)
            result[level] = entry
        return result

    @staticmethod
    def format(value, fmt):
        if fmt == 'lowerLetter':
            return letters(value)
        if fmt == 'upperLetter':
            return letters(value).upper()
        if fmt == 'lowerRoman':
            return roman(value).lower()
        if fmt == 'upperRoman':
            return roman(value)
        return str(value)

    def read(self, paragraph):
        num_id = word(paragraph, 'w:pPr/w:numPr/w:numId')
        if num_id not in self.instances:
            return None
        depth = int(word(paragraph, 'w:pPr/w:numPr/w:ilvl', '0'))
        abstract, overrides = self.instances[num_id]
        level_defs = self.abstract[abstract]
        level = dict(level_defs.get(depth, {}), **overrides.get(depth, {}))
        kind = level.get('format', 'bullet')
        if kind == 'bullet':
            return {'id': num_id, 'level': depth, 'label': '•', 'ordered': False}
        counter = self.counts[num_id]
        counter[depth] = counter.get(depth, level.get('start', 1) - 1) + 1
        for other_depth in tuple(counter):
            if other_depth > depth and level_defs.get(other_depth, {}).get('restart') != '0':
                del counter[other_depth]

        def substitute(match):
            level_index = int(match.group(1)) - 1
            definition = dict(level_defs.get(level_index, {}), **overrides.get(level_index, {}))
            return self.format(counter.get(level_index, definition.get('start', 1)), definition.get('format'))

        label = re.sub(r'%([1-9])', substitute, level.get('template', f'%{depth + 1}.'))
        return {'id': num_id, 'level': depth, 'label': label, 'ordered': True}


class Source:
    def __init__(self, archive, asset_prefix='', *, table_headers=TABLE_HEADERS):
        self.archive = archive
        self.asset_prefix = asset_prefix
        self.table_headers = table_headers
        self.body = self.parse('word/document.xml').find('w:body', NS)
        self.styles = {
            s.get(name('w', 'styleId')): word(s, 'w:name') for s in self.parse('word/styles.xml')
        }
        self.relationships = {
            rel.get('Id'): (rel.get('Type').rsplit('/', 1)[-1], rel.get('Target'), rel.get('TargetMode'))
            for rel in self.parse('word/_rels/document.xml.rels')
        }
        self.numbering = Numbering(self.parse('word/numbering.xml'))
        self.footnotes = {
            f.get(name('w', 'id')): compact(' '.join(t.text or '' for t in f.findall('.//w:t', NS)))
            for f in self.parse('word/footnotes.xml')
        }
        self.stats = Counter()
        self.written_assets = set()

    def parse(self, entry):
        return ET.fromstring(self.archive.read(entry))

    def style(self, node):
        return self.styles.get(word(node, 'w:pPr/w:pStyle'), '')

    def run_text(self, run):
        text = []
        for token in run:
            if token.tag == name('w', 't'):
                text.append(token.text or '')
            elif token.tag == name('w', 'tab'):
                text.append(' ')
            elif token.tag == name('w', 'br') and token.get(name('w', 'type'), 'textWrapping') == 'textWrapping':
                text.append('\n')
            elif token.tag == name('w', 'noBreakHyphen'):
                text.append('‑')
        return ''.join(text)

    def read_text(self, node):
        runs = []
        for run in node.findall('.//w:r', NS):
            content = self.run_text(run)
            if not content:
                continue
            prop = run.find('w:rPr', NS)
            bits = {'text': content}
            if active(prop, 'b'):
                bits['bold'] = True
            if active(prop, 'i'):
                bits['italic'] = True
            if prop is not None:
                script = word(prop, 'w:vertAlign')
                if script in ('subscript', 'superscript'):
                    bits['script'] = script
            if runs and {k: v for k, v in runs[-1].items() if k != 'text'} == {k: v for k, v in bits.items() if k != 'text'}:
                runs[-1]['text'] += content
            else:
                runs.append(bits)
        text = compact(''.join(bits['text'] for bits in runs))
        replacement = fixed(text)
        if replacement != text:
            self.stats['corrected_paragraphs'] += 1
            return replacement, []
        if any(len(part) > 1 for part in runs):
            return text, runs
        return text, []

    def notes(self, node, source_id):
        result = []
        for ref in node.findall('.//w:footnoteReference', NS):
            key = ref.get(name('w', 'id'))
            note = self.footnotes.get(key)
            if note:
                result.append({'id': f'{source_id}-pozn{key}', 'type': 'note', 'text': f'(Poznámka {key} v zdroji: {note})'})
                self.stats['footnotes'] += 1
        return result

    def table(self, node, index):
        rows, spans = [], []
        for row_idx, row in enumerate(node.findall('w:tr', NS)):
            values = []
            for column_idx, cell in enumerate(row.findall('w:tc', NS)):
                content = []
                for p in cell.findall('w:p', NS):
                    text, _ = self.read_text(p)
                    numbering = self.numbering.read(p)
                    if text and numbering:
                        text = ('  ' * numbering['level']) + f'{numbering["label"]} {text}'
                    content.append(text)
                values.append('\n'.join(content).strip())
                span = int(word(cell, 'w:tcPr/w:gridSpan', '1'))
                if span > 1:
                    spans.append({'row': row_idx, 'col': column_idx, 'colspan': span})
            rows.append(values)
        table = {'headers': rows[0], 'rows': rows[1:]} if index in self.table_headers else {'headers': [], 'rows': rows}
        if spans:
            table['spans'] = spans
        self.stats['tables'] += 1
        return {'id': f'table-{index + 1}', 'type': 'table', 'table': table}

    def media_file(self, pic):
        blip = pic.find('pic:blipFill/a:blip', NS)
        rid = blip.get(name('r', 'embed')) if blip is not None else None
        relation = self.relationships.get(rid)
        if relation is None or relation[0] != 'image' or relation[2] == 'External':
            raise ValueError(f'Unsupported image relationship {rid}')
        source = Path(relation[1])
        rect = pic.find('pic:blipFill/a:srcRect', NS)
        crop = tuple(int(rect.get(axis, '0')) if rect is not None else 0 for axis in ('l', 't', 'r', 'b'))
        suffix = '' if not any(crop) else '-crop-' + '-'.join(str(n) for n in crop)
        transform = pic.find('pic:spPr/a:xfrm', NS)
        angle = int(transform.get('rot', '0')) / 60000 if transform is not None else 0
        flip_h = transform is not None and transform.get('flipH') in ('1', 'true')
        flip_v = transform is not None and transform.get('flipV') in ('1', 'true')
        if angle:
            suffix += f'-rot-{angle:g}'
        if flip_h:
            suffix += '-flip-h'
        if flip_v:
            suffix += '-flip-v'
        ext = '.png' if source.suffix.lower() == '.png' else '.jpg'
        filepath = ROOT / 'assets' / 'source' / (self.asset_prefix + source.stem + suffix + ext)
        if filepath not in self.written_assets:
            with Image.open(BytesIO(self.archive.read(f'word/{source.as_posix()}'))) as embedded:
                picture = ImageOps.exif_transpose(embedded)
                if any(crop):
                    l, t, r, b = crop
                    w, h = picture.size
                    picture = picture.crop((round(w*l/100000), round(h*t/100000),
                                            round(w*(1-r/100000)), round(h*(1-b/100000))))
                if flip_h:
                    picture = ImageOps.mirror(picture)
                if flip_v:
                    picture = ImageOps.flip(picture)
                if angle:
                    picture = picture.rotate(-angle, expand=True)
                if ext == '.jpg':
                    picture = picture.convert('RGB')
                    picture.save(filepath, quality=91, optimize=True)
                else:
                    # Convert palette and grayscale sources to strip source chunks and profiles.
                    format = 'RGBA' if 'A' in picture.getbands() or 'transparency' in picture.info else 'RGB'
                    picture = picture.convert(format)
                    picture.info.clear()
                    picture.save(filepath, optimize=True)
            self.written_assets.add(filepath)
        return './' + filepath.relative_to(ROOT).as_posix()

    def figures(self, paragraph, context, pid):
        events = []
        for drawing in paragraph.findall('.//w:drawing', NS):
            props = drawing.find('.//wp:docPr', NS)
            source_alt = props.get('descr', '') if props is not None else ''
            # Some Word alt fields are local user paths, not descriptions.
            path_or_url = re.match(r'^(?:[a-z]:[\\/]|\\\\|/|file:|https?://)', source_alt.strip(), re.I)
            if pid in FRONT_FIGURE_ALT:
                alt = FRONT_FIGURE_ALT[pid]
            elif source_alt and not path_or_url:
                alt = compact(source_alt)
            else:
                alt = ''
            for pic in drawing.findall('.//pic:pic', NS):
                self.stats['figures'] += 1
                events.append({
                    'id': f'{pid}-obr{len(events) + 1}',
                    'type': 'figure',
                    'figure': {'src': self.media_file(pic), 'alt': alt or f'Obrázok z časti {context}', 'caption': ''},
                    'has_source_alt': bool(alt),
                })
        return events


def chapter_id(index):
    identifiers = {
        214: 'mechanoterapia', 426: 'klasicka-masaz', 598: 'masazne-hmaty', 685: 'sportova-masaz',
        936: 'zostavy-klasickej-masaze', 1753: 'lavove-kamene', 2037: 'bankovanie', 2147: 'reflexna-masaz',
        2310: 'vazivova-technika', 2615: 'periostova-technika', 2735: 'reflexna-masaz-nohy',
        2988: 'makke-struktury', 3088: 'segmentova-technika', 3470: 'manualna-lymfodrenaz',
        4113: 'termoterapia', 4321: 'hydroterapia', 4634: 'specifika-segmentovej-techniky',
        4874: 'fototerapia', 5012: 'elektroterapia', 5094: 'balneoterapia', 5348: 'bioklimatoterapia',
    }
    return identifiers.get(index, f'p{index}')


def display_title(title):
    return title.capitalize() if title.isupper() else title


def partition(events):
    groups = []
    for event in events:
        kind = event['type']
        token = kind
        if kind == 'list':
            token += event['numbering']['id']
        if groups and groups[-1][0] == token and len(groups[-1][1]) < 8 and kind in ('text', 'list'):
            groups[-1][1].append(event)
        else:
            groups.append((token, [event]))
    return [group for _, group in groups]


def render_blocks(events):
    # Floating drawings remain in Word body order. Preserve caption paragraphs
    # verbatim and use a nearby numbered caption as alt text only when unique.
    for i, event in enumerate(events):
        if event['type'] != 'figure' or event['has_source_alt']:
            continue
        following = events[i+1:i+5]
        for candidate in following:
            if candidate['type'] == 'figure':
                break
            if candidate['type'] == 'caption' and candidate['text'].startswith('Obrázok'):
                event['figure']['alt'] = candidate['text'].replace('\n', ' ')
                break
    blocks = []
    for group in partition(events):
        first = group[0]
        kind = first['type']
        block = {'id': first['id'], 'kind': TABLE_KIND.get(kind, kind)}
        if kind == 'figure':
            block['figure'] = first['figure']
        elif kind == 'table':
            block['table'] = first['table']
        elif kind == 'list':
            block['items'] = [event['text'] for event in group]
            block['ordered'] = first['numbering']['ordered']
            block['listMeta'] = [
                {'level': event['numbering']['level'], 'label': event['numbering']['label']} for event in group
            ]
        else:
            block['paragraphs'] = [event['text'] for event in group]
            runs = [event.get('runs', []) for event in group]
            if any(runs):
                block['paragraphRuns'] = runs
        blocks.append(block)
    return blocks


def make_chapter(id, title, year, kind, number=None, filename=None):
    reference = {'id': id, 'title': title, 'year': year, 'file': filename or id + '.json', 'kind': kind}
    if number is not None:
        reference['number'] = number
    return reference


def make_lesson(pid, title, level, number, parent=None):
    lesson = {'id': pid, 'title': title, 'shortTitle': title, 'level': level, 'number': number, 'events': []}
    if parent:
        lesson['parentId'] = parent
    return lesson


def import_book(source, source_name):
    catalogue = {'title': 'Fyzikálna terapia',
                 'source': {'file': source_name, 'note': 'Interný metodický materiál pre odbor masér/masérka, Stredná zdravotnícka škola, Sládkovičova 36, Prešov.'},
                 'chapters': []}
    specs = catalogue['chapters']
    generated = {}

    def add_chapter(reference):
        specs.append(reference)
        chapter = {'id': reference['id'], 'title': reference['title'], 'lessons': []}
        generated[reference['file']] = chapter
        return chapter

    chapter = add_chapter(make_chapter('studijny-program', 'Študijný program a učebné zdroje', 0, 'appendix'))
    lesson = None
    year, chapter_number, paragraph_index, table_index = 0, 0, 0, 0
    parent = None
    records = list(source.body)
    counts = source.stats

    def initial_lesson(pid):
        if not chapter['lessons']:
            chapter['lessons'].append(make_lesson(pid, chapter['title'], 2, 1))
        return chapter['lessons'][-1]

    for node in records:
        if node.tag == name('w', 'tbl'):
            index = table_index
            table_index += 1
            if paragraph_index in SOURCE_CHAPTER_ONE:
                counts['existing_tables'] += 1
                continue
            lesson = lesson or initial_lesson(f'p{paragraph_index}-tab')
            lesson['events'].append(source.table(node, index))
            continue
        if node.tag == name('w', 'sdt'):
            counts['generated_contents_controls'] += 1
            continue
        if node.tag != name('w', 'p'):
            continue
        index = paragraph_index
        paragraph_index += 1
        pid = f'p{index}'
        if index in SOURCE_CHAPTER_ONE:
            if index == SOURCE_CHAPTER_ONE.start:
                chapter_number += 1
                specs.append(make_chapter('uvod', 'Úvod do fyzikálnej terapie', year, 'chapter', chapter_number, 'chapter-1.json'))
                source.stats['existing_footnotes'] = 3
            continue
        if GENERATED_INDEX_START <= index < LITERATURE_START:
            if node.find('.//w:t', NS) is not None:
                counts['generated_index_paragraphs'] += 1
            continue

        text, runs = source.read_text(node)
        style = source.style(node)
        level = HEADING_STYLES.get(style)
        if level == 1:
            parent = None
            lesson = None
            plan = re.fullmatch(r'UČEBNÝ PLÁN (\d)\. ROČNÍK', text)
            title = display_title(text)
            if plan:
                year = int(plan.group(1))
                chapter = add_chapter(make_chapter(f'ucebny-plan-{year}', title, year, 'plan'))
            elif index == LITERATURE_START:
                chapter = add_chapter(make_chapter('literatura', title, 0, 'appendix'))
            else:
                chapter_number += 1
                chapter = add_chapter(make_chapter(chapter_id(index), title, year, 'chapter', chapter_number))
            counts['chapter_headings'] += 1
            continue
        if level in (2, 4) and text:
            lesson = make_lesson(pid, text, level, len(chapter['lessons']) + 1, parent if level == 4 else None)
            chapter['lessons'].append(lesson)
            if level == 2:
                parent = pid
            counts['lesson_headings'] += 1
        elif text:
            lesson = lesson or initial_lesson(pid + '-text')
            event = {'id': pid, 'type': 'text', 'text': text, 'runs': runs}
            if style == 'caption' or CAPTION.match(text) or re.match(r'^\(?Zdroj\s*:', text):
                event['type'] = 'caption'
                counts['captions_and_credits'] += 1
            else:
                numbering = source.numbering.read(node)
                if numbering:
                    event.update(type='list', numbering=numbering)
                    counts['list_items'] += 1
            lesson['events'].append(event)
            counts['body_paragraphs'] += 1
        if node.find('.//w:drawing', NS) is not None or node.find('.//w:footnoteReference', NS) is not None:
            lesson = lesson or initial_lesson(pid + '-text')
            lesson['events'].extend(source.figures(node, lesson['title'], pid))
            lesson['events'].extend(source.notes(node, pid))

    for content in generated.values():
        for entry in content['lessons']:
            entry['blocks'] = render_blocks(entry.pop('events'))
    return catalogue, generated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', metavar='DOCX', type=Path, nargs='?', default=DEFAULT_DOCX)
    args = parser.parse_args()
    (ROOT / 'assets' / 'source').mkdir(parents=True, exist_ok=True)
    (ROOT / 'data').mkdir(exist_ok=True)
    with ZipFile(args.source) as archive:
        source = Source(archive)
        catalogue, generated = import_book(source, args.source.name)
        for filename, content in generated.items():
            write_json(ROOT / 'data' / filename, content)
        write_json(ROOT / 'data' / 'catalog.json', catalogue)
        print(json.dumps({
            'catalogue_entries': len(catalogue['chapters']),
            'generated_unique_images': len(source.written_assets),
            **source.stats,
        }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
