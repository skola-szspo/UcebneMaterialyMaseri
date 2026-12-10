(() => {
  const doc = document.documentElement;
  const dialog = document.querySelector('#search-dialog');
  const trigger = document.querySelector('[data-open-search]');
  if (!trigger || typeof dialog?.showModal !== 'function') return;

  const queryField = dialog.querySelector('#search');
  const filters = dialog.querySelector('.search-filters');
  const subjectField = dialog.querySelector('#search-subject');
  const yearField = dialog.querySelector('#search-year');
  const chapterField = dialog.querySelector('#search-chapter');
  const typeField = dialog.querySelector('#search-type');
  const status = dialog.querySelector('#search-status');
  const broadenButton = dialog.querySelector('#broaden-search');
  const results = dialog.querySelector('#search-results');
  const moreButton = dialog.querySelector('#show-more');
  const retryButton = dialog.querySelector('#retry-search');
  const pageSize = 20;
  const types = {
    chapter: 'Kapitola', lesson: 'Časť kapitoly', term: 'Pojem', text: 'Učivo',
    question: 'Otázka na zopakovanie', table: 'Tabuľka', figure: 'Obrázok',
  };
  const relevance = { chapter: -5, lesson: -8, term: 11, text: 10, question: 3, table: 5, figure: 1 };
  const normalize = value => value.normalize('NFD').replace(/\p{M}/gu, '')
    .toLocaleLowerCase('sk').replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
  const hasWord = (text, word) => ` ${text} `.includes(` ${word} `);
  let subjects = [];
  let chapters = [];
  let entries;
  let loadState = 'idle';
  let matches = [];
  let drawn = 0;
  let pendingFrame = 0;

  function setOptions(field, allLabel, options) {
    const selection = field.value;
    field.replaceChildren(new Option(allLabel, ''), ...options);
    if (options.some(option => option.value === selection)) field.value = selection;
    field.disabled = !options.length;
  }

  function chaptersInSubject() {
    const subject = subjectField.value;
    return chapters.filter(chapter => !subject || chapter.subjectId === subject);
  }

  function updateYearOptions() {
    const years = new Map(chaptersInSubject().map(chapter => [chapter.year, chapter.yearLabel]));
    const labels = [...years].sort(([yearA], [yearB]) => {
      if (!yearA || !yearB) return Number(!yearA) - Number(!yearB);
      return yearA - yearB;
    });
    setOptions(yearField, 'Všetky ročníky', labels.map(([year, label]) => new Option(label, year)));
  }

  function updateChapterOptions() {
    const year = yearField.value;
    const showSubject = subjects.length > 1 && !subjectField.value;
    const options = chaptersInSubject().filter(chapter => !year || String(chapter.year) === year).map(chapter => {
      const label = showSubject ? `${chapter.title} (${chapter.subject.code || chapter.subject.title})` : chapter.title;
      return new Option(label, chapter.id);
    });
    setOptions(chapterField, 'Všetky kapitoly a podklady', options);
  }

  function loadIndex() {
    if (entries || loadState === 'loading') return;
    loadState = 'loading';
    retryButton.hidden = true;
    const script = document.createElement('script');
    function fail() {
      script.remove();
      loadState = 'error';
      render();
    }
    script.src = doc.dataset.searchSrc;
    script.onerror = fail;
    script.onload = () => {
      const index = window.fytSearchIndex;
      if (!Array.isArray(index?.subjects) || !Array.isArray(index?.chapters) || !Array.isArray(index?.entries)) {
        fail();
        return;
      }
      subjects = index.subjects;
      const bySubject = new Map(subjects.map(subject => [subject.id, subject]));
      chapters = index.chapters.map(chapter => ({ ...chapter, subject: bySubject.get(chapter.subjectId) }));
      const byId = new Map(chapters.map(chapter => [chapter.id, chapter]));
      entries = index.entries.map(([chapterId, id, type, title, parts, lesson, aliases, context = '']) => {
        const titleKey = normalize(title);
        const partKeys = parts.map(normalize);
        const aliasKeys = aliases.map(normalize);
        const contextTitle = title || lesson || byId.get(chapterId).title;
        return {
          id, type, title: contextTitle, lesson, parts, aliases, titleKey, partKeys, aliasKeys, context,
          chapter: byId.get(chapterId),
          key: [titleKey, ...partKeys, ...aliasKeys].join(' '),
        };
      });
      delete window.fytSearchIndex;
      script.remove();
      loadState = 'ready';
      const multipleSubjects = subjects.length > 1;
      filters.classList.toggle('has-subject-filter', multipleSubjects);
      subjectField.closest('label').hidden = !multipleSubjects;
      setOptions(subjectField, 'Všetky predmety', subjects.map(subject => {
        const label = subject.code ? `${subject.code} · ${subject.title}` : subject.title;
        return new Option(label, subject.id);
      }));
      if (multipleSubjects && bySubject.has(doc.dataset.subject)) subjectField.value = doc.dataset.subject;
      updateYearOptions();
      updateChapterOptions();
      render();
    };
    document.head.append(script);
  }

  function score(entry, query, words) {
    if (!words.every(word => entry.key.includes(word))) return -1;
    const heading = entry.type === 'chapter' || entry.type === 'lesson';
    const weight = relevance[entry.type];
    const exactAlias = entry.aliasKeys.includes(query);
    const titlePhrase = hasWord(entry.titleKey, query);
    if (entry.titleKey === query) return (heading ? 105 : 130) + weight;
    if (exactAlias) return 124 + weight;

    const fullPassage = entry.partKeys.some(key => hasWord(key, query));
    const partialPassage = entry.partKeys.some(key => key.includes(query));
    if (fullPassage) return (titlePhrase ? 108 : 91) + weight;
    if (titlePhrase) return (heading ? 83 : 102) + weight;
    if (partialPassage) return 75 + weight;
    if (entry.titleKey.includes(query)) return (heading ? 61 : 75) + weight;
    const bestPart = entry.partKeys.some(key => words.every(word => key.includes(word)));
    const allTitle = words.every(word => entry.titleKey.includes(word));
    if (bestPart || allTitle) return 58 + weight;
    return 40 + weight;
  }

  // Keep the original display positions while matching with the same folding
  // as the index so diacritics and punctuation don't shift highlighted text.
  function mappedText(text) {
    let key = '';
    let offset = 0;
    const intervals = [];
    for (const char of text) {
      const folded = normalize(char);
      if (folded) {
        key += folded;
        for (let i = 0; i < folded.length; i++) intervals.push([offset, offset + char.length]);
      } else if (/\p{M}/u.test(char) && intervals.length) {
        intervals.at(-1)[1] = offset + char.length;
      } else if (key && !key.endsWith(' ')) {
        key += ' ';
        intervals.push([offset, offset + char.length]);
      }
      offset += char.length;
    }
    return { key, intervals };
  }

  function highlight(element, text, query, words) {
    const { key, intervals } = mappedText(text);
    const needles = key.includes(query) ? [query, ...words.filter(word => word !== query)] : words;
    const ranges = [];
    for (const needle of needles) {
      let hit = key.indexOf(needle);
      while (hit !== -1) {
        ranges.push([intervals[hit][0], intervals[hit + needle.length - 1][1]]);
        hit = key.indexOf(needle, hit + needle.length);
      }
    }
    ranges.sort((a, b) => a[0] - b[0] || b[1] - a[1]);
    const combined = [];
    for (const range of ranges) {
      const last = combined.at(-1);
      if (last && last[1] >= range[0]) last[1] = Math.max(last[1], range[1]);
      else combined.push(range);
    }
    let cursor = 0;
    for (const [start, end] of combined) {
      element.append(text.slice(cursor, start));
      const mark = document.createElement('mark');
      mark.textContent = text.slice(start, end);
      element.append(mark);
      cursor = end;
    }
    element.append(text.slice(cursor));
  }

  function cutSnippet(text, query, words) {
    const { key, intervals } = mappedText(text);
    const exact = key.indexOf(query);
    const partial = words.map(word => key.indexOf(word)).filter(index => index >= 0);
    const position = exact >= 0 ? exact : partial.length ? Math.min(...partial) : 0;
    const limit = 156;
    if (text.length <= limit) return text;
    const startHint = Math.max(0, intervals[position][0] - 42);
    const nextGap = text.indexOf(' ', startHint);
    const start = startHint && nextGap >= 0 && nextGap < intervals[position][0] ? nextGap + 1 : startHint;
    const endHint = start + limit;
    const previousGap = text.lastIndexOf(' ', endHint);
    const end = endHint < text.length && previousGap > endHint - 24 ? previousGap : endHint;
    return (start ? '…' : '') + text.slice(start, end).trim() + (end < text.length ? '…' : '');
  }

  function chooseExcerpt(entry, query, words) {
    const title = normalize(entry.title);
    if (hasWord(title, query)) {
      const context = entry.parts.find(part => part.length >= 45 && normalize(part) !== title) || entry.context;
      if (context) return cutSnippet(context, query, words);
    }
    let selected = '';
    let bestScore = -1;
    for (let index = 0; index < entry.parts.length; index++) {
      const candidate = entry.parts[index];
      const key = entry.partKeys[index];
      if (!key || key === title) continue;
      const matches = words.filter(word => key.includes(word)).length;
      const whole = words.filter(word => hasWord(key, word)).length;
      const phrase = key.includes(query) ? 18 : 0;
      const context = Math.min(candidate.length, 100) / 25;
      const rating = matches * 8 + whole * 2 + phrase + context;
      if (rating > bestScore) {
        selected = candidate;
        bestScore = rating;
      }
    }
    const excerpt = selected.length >= 45 ? selected : entry.context || selected;
    return excerpt ? cutSnippet(excerpt, query, words) : '';
  }

  function displayTrail(entry) {
    const title = normalize(entry.title);
    const { subject, yearLabel } = entry.chapter;
    const parts = [yearLabel, entry.chapter.title, entry.lesson];
    if (subjects.length > 1) parts.unshift(subject.code || subject.title);
    const trail = [];
    const included = new Set([title]);
    for (const label of parts) {
      const key = normalize(label);
      if (key && !included.has(key)) {
        included.add(key);
        trail.push(label);
      }
    }
    return trail.join(' / ');
  }

  function resultRow(entry, query, words) {
    const row = document.createElement('li');
    const link = document.createElement('a');
    const page = entry.type === 'term' ? entry.chapter.subject.glossaryPage : entry.chapter.page;
    link.href = (page === doc.dataset.page ? '' : doc.dataset.root + page) + '#' + entry.id;

    const meta = document.createElement('span');
    meta.className = 'search-result-meta';
    const type = document.createElement('span');
    type.className = 'result-type';
    if (entry.type === 'chapter' && entry.chapter.kind !== 'chapter') {
      type.textContent = entry.chapter.kind === 'plan' ? 'Učebný plán' : 'Podklad';
    } else if (entry.type === 'lesson' && entry.chapter.kind !== 'chapter') {
      type.textContent = 'Časť podkladu';
    } else {
      type.textContent = types[entry.type];
    }
    const trail = document.createElement('span');
    trail.textContent = displayTrail(entry);
    meta.append(type, trail);

    const title = document.createElement('strong');
    title.className = 'result-title';
    highlight(title, entry.title, query, words);
    link.append(meta, title);
    const aliasIndex = entry.aliasKeys.findIndex(key => key.includes(query));
    const matchingAlias = aliasIndex >= 0 && !normalize(entry.title).includes(query);
    const excerpt = chooseExcerpt(entry, query, words);
    if (matchingAlias || excerpt) {
      const snippet = document.createElement('span');
      snippet.className = 'result-snippet';
      if (matchingAlias) {
        snippet.append('Súvisiaci výraz: ');
        highlight(snippet, entry.aliases[aliasIndex], query, words);
        if (excerpt) snippet.append(' · ');
      }
      if (excerpt) highlight(snippet, excerpt, query, words);
      link.append(snippet);
    }
    row.append(link);
    return row;
  }

  function drawPage(query, words) {
    const end = Math.min(drawn + pageSize, matches.length);
    const fragment = document.createDocumentFragment();
    for (const { entry } of matches.slice(drawn, end)) fragment.append(resultRow(entry, query, words));
    results.append(fragment);
    drawn = end;
    moreButton.hidden = drawn === matches.length;
    status.textContent = matches.length
      ? `Počet výsledkov: ${matches.length}${drawn < matches.length ? ` · zobrazených ${drawn}` : ''}`
      : 'Žiadne výsledky. Skús iný tvar slova alebo uprav filtre.';
  }

  function render() {
    if (pendingFrame) cancelAnimationFrame(pendingFrame);
    pendingFrame = 0;
    drawn = 0;
    matches = [];
    results.replaceChildren();
    moreButton.hidden = true;
    broadenButton.hidden = true;
    retryButton.hidden = loadState !== 'error';
    if (loadState === 'error') {
      status.textContent = 'Vyhľadávanie sa nenačítalo.';
      return;
    }
    const query = normalize(queryField.value);
    if (query.length < 2) {
      status.textContent = 'Zadaj aspoň dva znaky.';
      return;
    }
    if (!entries) {
      status.textContent = 'Načítavam vyhľadávanie…';
      return;
    }
    const words = query.split(' ');
    const subject = subjectField.value;
    const year = yearField.value;
    const chapter = chapterField.value;
    const type = typeField.value;
    for (const entry of entries) {
      if (subject && entry.chapter.subjectId !== subject) continue;
      if (chapter && entry.chapter.id !== chapter) continue;
      if (year && String(entry.chapter.year) !== year) continue;
      const group = entry.type === 'chapter' || entry.type === 'lesson' ? 'heading' : entry.type;
      if (type && group !== type) continue;
      const rank = score(entry, query, words);
      if (rank >= 0) matches.push({ entry, rank });
    }
    matches.sort((a, b) => b.rank - a.rank);
    drawPage(query, words);
    broadenButton.hidden = !!matches.length || !subject || subjects.length < 2;
  }

  function scheduleRender() {
    if (!pendingFrame) pendingFrame = requestAnimationFrame(render);
  }

  function fitViewport() {
    if (window.visualViewport) {
      dialog.style.setProperty('--visual-height', `${window.visualViewport.height}px`);
    }
  }

  trigger.hidden = false;
  trigger.addEventListener('click', () => {
    const mobileContents = document.querySelector('#mobile-contents');
    if (mobileContents?.open) mobileContents.open = false;
    fitViewport();
    trigger.focus({ preventScroll: true });
    dialog.showModal();
    queryField.focus();
    queryField.select();
    loadIndex();
    render();
  });
  window.visualViewport?.addEventListener('resize', fitViewport);
  dialog.addEventListener('click', event => {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !event.isComposing) {
      event.preventDefault();
      dialog.close();
    }
  });
  retryButton.addEventListener('click', () => {
    loadIndex();
    queryField.focus();
    render();
  });
  function updateSubjectScope() {
    updateYearOptions();
    updateChapterOptions();
    render();
  }

  subjectField.addEventListener('change', updateSubjectScope);
  broadenButton.addEventListener('click', () => {
    subjectField.value = '';
    yearField.value = '';
    chapterField.value = '';
    updateSubjectScope();
    status.focus({ preventScroll: true });
  });
  yearField.addEventListener('change', () => {
    updateChapterOptions();
    render();
  });
  chapterField.addEventListener('change', render);
  typeField.addEventListener('change', render);
  queryField.addEventListener('input', event => {
    if (!event.isComposing) scheduleRender();
  });
  queryField.addEventListener('compositionend', scheduleRender);
  queryField.addEventListener('keydown', event => {
    if (event.isComposing || (event.key !== 'Enter' && event.key !== 'ArrowDown')) return;
    if (pendingFrame) render();
    const first = results.querySelector('a');
    if (!first) return;
    event.preventDefault();
    if (event.key === 'Enter') first.click();
    else first.focus();
  });
  results.addEventListener('keydown', event => {
    const link = event.target.closest('a');
    if (!link || (event.key !== 'ArrowDown' && event.key !== 'ArrowUp')) return;
    const row = link.closest('li');
    const next = event.key === 'ArrowDown'
      ? row.nextElementSibling?.querySelector('a')
      : row.previousElementSibling?.querySelector('a') || queryField;
    if (next) {
      event.preventDefault();
      next.focus();
    }
  });
  moreButton.addEventListener('click', () => {
    if (pendingFrame) render();
    const firstNew = drawn;
    const query = normalize(queryField.value);
    drawPage(query, query.split(' '));
    results.children[firstNew]?.querySelector('a')?.focus();
  });
})();
