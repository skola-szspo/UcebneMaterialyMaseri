"""Build a subject's worksheet picker and its separate answer data."""

import hashlib
import json
from html import escape

from library_pages import overview_header, subject_path


def worksheet_answers_path(subject_id):
    return f'predmety/{subject_id}/pracovne-listy-odpovede.js'


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')


def _topics(book):
    for meta, data in book['chapters']:
        if meta['kind'] != 'chapter':
            continue
        for lesson in data['lessons']:
            questions = lesson.get('questions', book['reviews'].get(lesson['id'], []))
            if questions:
                yield meta, lesson, questions


def _topic_id(meta, lesson):
    return f'{meta["id"]}/{lesson["id"]}'


def worksheet_answer_data(book):
    answers = {
        _topic_id(meta, lesson): [[str(question['id']), question['answer']] for question in questions]
        for meta, lesson, questions in _topics(book)
    }
    return f'window.worksheetAnswerData = {_json(answers)};\n'


def worksheet_page(book, prefix):
    metadata = {
        'subject': book['title'],
        'topics': [
            {
                'id': _topic_id(meta, lesson), 'year': meta['year'], 'chapter': meta['id'],
                'chapterTitle': meta['title'], 'title': lesson['title'],
                'questions': [[str(question['id']), question['question']] for question in questions],
            }
            for meta, lesson, questions in _topics(book)
        ],
    }
    version = hashlib.sha256(worksheet_answer_data(book).encode('utf-8')).hexdigest()[:10]
    answers_src = escape(prefix + worksheet_answers_path(book['id']) + f'?v={version}')
    heading = overview_header(prefix, [(book['title'], subject_path(book['id']))], 'Pracovné listy')
    return f'''<div class="worksheet-page" data-worksheet data-answers-src="{answers_src}">
  <div class="worksheet-page-heading">{heading}</div>
  <noscript><p>Na výber tém a otvorenie listu povoľ JavaScript v prehliadači.</p></noscript>
  <section id="worksheet-picker" aria-labelledby="worksheet-picker-title" hidden>
    <h2 id="worksheet-picker-title">Vyber podkapitoly</h2>
    <p>Otázky môžeš spojiť z viacerých kapitol aj ročníkov.</p>
    <fieldset class="worksheet-filters">
      <legend class="sr-only">Filtrovať podkapitoly</legend>
      <label>Ročník <select id="worksheet-year"></select></label>
      <label>Kapitola <select id="worksheet-chapter"></select></label>
    </fieldset>
    <div class="worksheet-selection">
      <p class="worksheet-count" id="worksheet-selection-count" role="status"></p>
      <div class="worksheet-actions">
        <button class="tool-button worksheet-primary" id="worksheet-open-student" type="button" disabled>List pre žiaka</button>
        <button class="tool-button" id="worksheet-open-key" type="button" disabled>Hárok odpovedí</button>
      </div>
    </div>
    <p id="worksheet-picker-notice" class="worksheet-notice" role="status" hidden></p>
    <details id="worksheet-selected" class="worksheet-selected" hidden>
      <summary>Vybrané podkapitoly</summary>
      <ul id="worksheet-selected-list"></ul>
      <button class="tool-button" id="worksheet-clear" type="button">Zrušiť celý výber</button>
    </details>
    <div id="worksheet-topics-list" class="worksheet-topics-list"></div>
  </section>
  <div class="worksheet-preview" id="worksheet-preview" hidden>
    <div class="worksheet-toolbar">
      <a class="tool-button" id="worksheet-edit" href="?">Upraviť výber</a>
      <button class="tool-button worksheet-primary" id="worksheet-print" type="button" disabled>Vytlačiť alebo uložiť ako PDF</button>
      <button class="tool-button" id="worksheet-copy" type="button">Skopírovať odkaz</button>
    </div>
    <label class="worksheet-copy-field" hidden>Odkaz na list
      <input id="worksheet-share-url" type="url" readonly>
    </label>
    <p id="worksheet-preview-status" class="worksheet-notice" role="status" hidden></p>
    <button class="tool-button" id="worksheet-retry" type="button" hidden>Načítať odpovede znova</button>
    <article id="worksheet-sheet" class="worksheet-sheet" aria-labelledby="worksheet-sheet-title" hidden></article>
  </div>
  <script type="application/json" id="worksheet-data">{_json(metadata)}</script>
</div>'''
