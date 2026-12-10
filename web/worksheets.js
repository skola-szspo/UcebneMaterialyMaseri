(() => {
  const page = document.querySelector('[data-worksheet]');
  if (!page) return;

  const content = JSON.parse(page.querySelector('#worksheet-data').textContent);
  const picker = page.querySelector('#worksheet-picker');
  const preview = page.querySelector('#worksheet-preview');
  const sheet = page.querySelector('#worksheet-sheet');
  const yearField = page.querySelector('#worksheet-year');
  const chapterField = page.querySelector('#worksheet-chapter');
  const topicList = page.querySelector('#worksheet-topics-list');
  const selectionCount = page.querySelector('#worksheet-selection-count');
  const selectedDetails = page.querySelector('#worksheet-selected');
  const selectedList = page.querySelector('#worksheet-selected-list');
  const studentButton = page.querySelector('#worksheet-open-student');
  const keyButton = page.querySelector('#worksheet-open-key');
  const printButton = page.querySelector('#worksheet-print');
  const retryButton = page.querySelector('#worksheet-retry');
  const previewStatus = page.querySelector('#worksheet-preview-status');
  const byId = new Map(content.topics.map(topic => [topic.id, topic]));
  const chapters = new Map(content.topics.map(topic => [topic.chapter, topic]));
  const params = new URLSearchParams(location.search);
  const requested = (params.get('temy') || '').split(',').filter(Boolean);
  const selected = new Set(requested.filter(id => byId.has(id)));
  const missingTopics = requested.some(id => !selected.has(id));
  const mode = params.get('verzia');
  const initialChapter = chapters.get(params.get('kapitola'));
  const years = [...new Set(content.topics.map(topic => topic.year))].sort((a, b) => a - b);

  function yearName(year) {
    return year ? `${year}. ročník` : 'Podklady';
  }

  function countOf(count, one, few, many) {
    return `${count} ${count === 1 ? one : count >= 2 && count <= 4 ? few : many}`;
  }

  function element(tag, text, className = '') {
    const node = document.createElement(tag);
    if (text !== null) node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  function selectedTopics() {
    return content.topics.filter(topic => selected.has(topic.id));
  }

  function topicContext(topic) {
    return `${yearName(topic.year)} / ${topic.chapterTitle}`;
  }

  function setStatus(node, text) {
    node.textContent = text;
    node.hidden = !text;
  }

  function worksheetUrl(version = '') {
    const url = new URL(location.href);
    url.search = '';
    url.hash = '';
    const topics = selectedTopics();
    if (topics.length) url.searchParams.set('temy', topics.map(topic => topic.id).join(','));
    if (version) url.searchParams.set('verzia', version);
    if (yearField.value) url.searchParams.set('rocnik', yearField.value);
    if (chapterField.value) url.searchParams.set('kapitola', chapterField.value);
    return url;
  }

  function updatePickerUrl() {
    try {
      history.replaceState(null, '', worksheetUrl());
    } catch (error) {
      // Some browsers restrict changing query parameters on a local file.
      // The worksheet and edit links still carry the selection explicitly.
      if (error.name !== 'SecurityError') throw error;
    }
  }

  function updateChapters(chapter = chapterField.value) {
    const options = [new Option('Všetky kapitoly', '')];
    for (const [id, topic] of chapters) {
      if (!yearField.value || String(topic.year) === yearField.value) {
        options.push(new Option(topic.chapterTitle, id));
      }
    }
    chapterField.replaceChildren(...options);
    if (options.some(option => option.value === chapter)) chapterField.value = chapter;
  }

  function renderSelection() {
    const topics = selectedTopics();
    const questionCount = topics.reduce((sum, topic) => sum + topic.questions.length, 0);
    selectionCount.textContent = topics.length
      ? `${countOf(topics.length, 'vybraná podkapitola', 'vybrané podkapitoly', 'vybraných podkapitol')} · ${countOf(questionCount, 'otázka', 'otázky', 'otázok')}`
      : 'Zatiaľ nie je vybraná žiadna podkapitola.';
    studentButton.disabled = !topics.length;
    keyButton.disabled = !topics.length;
    selectedDetails.hidden = !topics.length;
    const rows = topics.map(topic => {
      const li = element('li', null);
      const heading = element('div', null);
      heading.append(element('strong', topic.title), element('span', topicContext(topic), 'worksheet-topic-context'));
      const remove = element('button', 'Odobrať', 'tool-button');
      remove.type = 'button';
      remove.dataset.removeTopic = topic.id;
      remove.setAttribute('aria-label', `Odobrať podkapitolu ${topic.title}`);
      li.append(heading, remove);
      return li;
    });
    selectedList.replaceChildren(...rows);
  }

  function renderTopics() {
    const year = yearField.value;
    const chapter = chapterField.value;
    const groups = new Map();
    for (const topic of content.topics) {
      if ((year && String(topic.year) !== year) || (chapter && topic.chapter !== chapter)) continue;
      if (!groups.has(topic.chapter)) {
        const section = element('fieldset', null, 'worksheet-chapter-group');
        const legend = element('legend', topicContext(topic));
        section.append(legend);
        groups.set(topic.chapter, section);
      }
      const label = element('label', null, 'worksheet-topic');
      const checkbox = element('input', null);
      checkbox.type = 'checkbox';
      checkbox.value = topic.id;
      checkbox.checked = selected.has(topic.id);
      const wording = element('span', null);
      wording.append(element('strong', topic.title), element('small', countOf(topic.questions.length, 'otázka', 'otázky', 'otázok')));
      label.append(checkbox, wording);
      groups.get(topic.chapter).append(label);
    }
    topicList.replaceChildren(...groups.values());
    if (!groups.size) topicList.append(element('p', 'Pre tento výber nie sú dostupné podkapitoly s otázkami.'));
  }

  function setTopic(checkbox) {
    if (checkbox.checked) selected.add(checkbox.value);
    else selected.delete(checkbox.value);
    renderSelection();
    updatePickerUrl();
  }

  function renderSheet(answers) {
    const isKey = mode === 'ucitel';
    const topics = selectedTopics();
    const title = element('h2', isKey ? 'Hárok odpovedí pre učiteľa' : 'Pracovný list pre žiaka');
    title.id = 'worksheet-sheet-title';
    const header = element('header', null, 'worksheet-sheet-heading');
    header.append(element('p', content.subject), title);
    if (!isKey) {
      const identity = element('div', null, 'worksheet-identity');
      for (const field of ['Meno a priezvisko', 'Trieda', 'Dátum']) {
        identity.append(element('span', field));
      }
      header.append(identity);
      header.append(element('p', 'Odpovedz vlastnými slovami.', 'worksheet-instructions'));
    }
    const parts = [header];
    let number = 1;
    for (const topic of topics) {
      const group = element('section', null, 'worksheet-sheet-topic');
      const context = element('div', null, 'worksheet-sheet-context');
      context.append(element('p', topicContext(topic)), element('h3', topic.title));
      const questions = element('ol', null, 'worksheet-questions');
      questions.start = number;
      for (const [index, [, prompt]] of topic.questions.entries()) {
        const row = element('li', null);
        row.append(element('p', prompt, 'worksheet-question'));
        if (isKey) row.append(element('p', answers[topic.id][index][1], 'worksheet-answer'));
        else {
          const writing = element('div', null, 'worksheet-writing-space');
          writing.setAttribute('aria-hidden', 'true');
          writing.append(element('span', null), element('span', null));
          row.append(writing);
        }
        questions.append(row);
        number++;
      }
      group.append(context, questions);
      parts.push(group);
    }
    sheet.replaceChildren(...parts);
    sheet.hidden = false;
    printButton.disabled = false;
    setStatus(previewStatus, '');
  }

  function loadAnswers() {
    const script = document.createElement('script');
    script.src = page.dataset.answersSrc;
    retryButton.hidden = true;
    setStatus(previewStatus, 'Načítavam odpovede…');
    const failed = () => {
      setStatus(previewStatus, 'Hárok odpovedí sa nenačítal. Skús ho načítať znova.');
      retryButton.hidden = false;
    };
    script.addEventListener('load', () => {
      const answers = window.worksheetAnswerData;
      delete window.worksheetAnswerData;
      script.remove();
      const complete = selectedTopics().every(topic => {
        const items = answers?.[topic.id];
        return Array.isArray(items) && topic.questions.length === items.length &&
          topic.questions.every(([id], index) => items[index]?.[0] === id && typeof items[index][1] === 'string');
      });
      if (complete) renderSheet(answers);
      else failed();
    }, { once: true });
    script.addEventListener('error', () => {
      script.remove();
      failed();
    }, { once: true });
    document.head.append(script);
  }

  async function copyWorksheet() {
    const href = worksheetUrl(mode).href;
    try {
      if (window.ucebniceApp) await window.ucebniceApp.copyWorksheet(href);
      else await navigator.clipboard.writeText(href);
      setStatus(previewStatus, 'Odkaz je skopírovaný.');
    } catch {
      if (window.ucebniceApp) {
        setStatus(previewStatus, 'Odkaz sa nepodarilo skopírovať.');
        return;
      }
      const field = page.querySelector('#worksheet-share-url');
      field.closest('label').hidden = false;
      field.value = href;
      field.focus();
      field.select();
      setStatus(previewStatus, 'Skopíruj označený odkaz z poľa.');
    }
  }

  async function printWorksheet() {
    if (!window.ucebniceApp) {
      window.print();
      return;
    }
    try {
      await window.ucebniceApp.printWorksheet();
    } catch {
      setStatus(previewStatus, 'Tlač sa nepodarilo otvoriť.');
    }
  }

  yearField.replaceChildren(new Option('Všetky ročníky', ''), ...years.map(year => new Option(yearName(year), year)));
  const initialYear = String(initialChapter?.year ?? params.get('rocnik') ?? '');
  if (years.some(year => String(year) === initialYear)) yearField.value = initialYear;
  updateChapters(initialChapter?.chapter || '');

  if (selected.size && !missingTopics && (mode === 'ziak' || mode === 'ucitel')) {
    page.dataset.worksheetMode = mode;
    preview.hidden = false;
    page.querySelector('#worksheet-edit').href = worksheetUrl();
    printButton.addEventListener('click', printWorksheet);
    page.querySelector('#worksheet-copy').addEventListener('click', copyWorksheet);
    retryButton.addEventListener('click', loadAnswers);
    if (mode === 'ucitel') loadAnswers();
    else renderSheet();
    return;
  }

  picker.hidden = false;
  if (missingTopics) {
    setStatus(page.querySelector('#worksheet-picker-notice'), 'Niektoré podkapitoly z odkazu už nie sú dostupné.');
  }
  renderSelection();
  renderTopics();
  topicList.addEventListener('change', event => {
    if (event.target.matches('input[type="checkbox"]')) setTopic(event.target);
  });
  selectedList.addEventListener('click', event => {
    const remove = event.target.closest('[data-remove-topic]');
    if (!remove) return;
    selected.delete(remove.dataset.removeTopic);
    renderSelection();
    renderTopics();
    updatePickerUrl();
    const next = selectedList.querySelector('[data-remove-topic]') || yearField;
    next.focus();
  });
  page.querySelector('#worksheet-clear').addEventListener('click', () => {
    selected.clear();
    renderSelection();
    renderTopics();
    updatePickerUrl();
    yearField.focus();
  });
  yearField.addEventListener('change', () => {
    updateChapters();
    renderTopics();
    updatePickerUrl();
  });
  chapterField.addEventListener('change', () => {
    renderTopics();
    updatePickerUrl();
  });
  studentButton.addEventListener('click', () => location.assign(worksheetUrl('ziak')));
  keyButton.addEventListener('click', () => location.assign(worksheetUrl('ucitel')));
})();
