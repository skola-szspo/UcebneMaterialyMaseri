(() => {
  const documentInfo = document.documentElement.dataset;
  const currentUrl = new URL(window.location.href);
  const rootPrefix = documentInfo.root || '';
  if (!['https:', 'http:', 'file:'].includes(currentUrl.protocol) || !/^(?:\.\/|(?:\.\.\/)+)$/.test(rootPrefix)) return;

  const rootUrl = new URL(rootPrefix, currentUrl);
  const nativeApp = window.ucebniceApp;
  const storagePrefix = `szs-ucebnice:reading-progress:v1:${rootUrl.pathname}:`;
  const chapterPath = /^predmety\/([a-z0-9]+(?:-[a-z0-9]+)*)\/kapitoly\/[a-z0-9]+(?:-[a-z0-9]+)*\.html$/;
  const anchorId = /^[a-z0-9][a-z0-9._:-]*$/i;
  const storageKey = subject => storagePrefix + (subject ? `subject:${subject}` : 'latest');

  async function readProgress(subject) {
    try {
      const progress = nativeApp
        ? await nativeApp.loadReadingProgress(subject)
        : JSON.parse(window.localStorage.getItem(storageKey(subject)));
      if (!progress || typeof progress.page !== 'string' || typeof progress.topic !== 'string') return null;
      const path = chapterPath.exec(progress.page);
      if (!path || path[1] !== progress.subject || (subject && path[1] !== subject) || !anchorId.test(progress.topic)) return null;
      if (![progress.chapter, progress.title, progress.section].every(label => typeof label === 'string' && label.trim())) return null;
      return progress;
    } catch {
      // Private browsing or a restricted origin may block browser storage.
      return null;
    }
  }

  function saveProgress(progress) {
    if (nativeApp) {
      nativeApp.saveReadingProgress(progress).catch(() => {});
      return;
    }
    try {
      const serialized = JSON.stringify(progress);
      window.localStorage.setItem(storageKey(progress.subject), serialized);
      window.localStorage.setItem(storageKey(''), serialized);
    } catch {
      // Reading the chapter still works when browser storage is unavailable.
    }
  }

  function label(element) {
    return element?.textContent.replace(/\s+/g, ' ').trim() || '';
  }

  function labelledBy(section) {
    const heading = document.getElementById(section.getAttribute('aria-labelledby') || '');
    return section.contains(heading) ? label(heading) : '';
  }

  function visibleTopic(topic) {
    if (!(topic instanceof HTMLElement) || !topic.isConnected || !topic.matches('.lesson.chapter-topic[data-original-lesson]')) return null;
    const panel = topic.closest('#obsah [data-chapter-section]');
    if (!panel || topic.closest('[hidden]') || !anchorId.test(topic.id)) return null;
    if (window.getComputedStyle(topic).visibility !== 'visible') return null;
    const bounds = topic.getBoundingClientRect();
    if (bounds.bottom <= 0 || bounds.top >= window.innerHeight || !bounds.width || !bounds.height) return null;
    return panel;
  }

  const page = documentInfo.page || '';
  const pageMatch = chapterPath.exec(page);
  const subject = documentInfo.subject;
  if (documentInfo.view === 'chapter' && pageMatch && subject === pageMatch[1] && new URL(page, rootUrl).pathname === currentUrl.pathname) {
    let activeTopic;

    function rememberTopic() {
      if (document.visibilityState !== 'visible' || document.querySelector('dialog[open]')) return;
      const panel = visibleTopic(activeTopic);
      if (!panel) return;
      const chapter = label(document.getElementById('page-heading'));
      const title = labelledBy(activeTopic);
      const section = labelledBy(panel);
      if (chapter && title && section) saveProgress({ subject, page, topic: activeTopic.id, chapter, title, section });
    }

    document.addEventListener('fyt:reading-topic', event => {
      activeTopic = event.detail;
      rememberTopic();
    });
    document.addEventListener('visibilitychange', rememberTopic);
  }

  const placeholders = [...document.querySelectorAll('[data-reading-resume]')];
  if (!placeholders.length) return;

  async function showReadingLinks() {
    for (const [index, placeholder] of placeholders.entries()) {
      const progress = await readProgress(placeholder.dataset.readingResume || '');
      if (!progress) {
        placeholder.hidden = true;
        placeholder.replaceChildren();
        continue;
      }

      const target = new URL(progress.page, rootUrl);
      target.hash = progress.topic;
      const heading = document.createElement('h2');
      heading.id = `reading-resume-heading-${index + 1}`;
      heading.textContent = 'Pokračovať v čítaní';

      const link = document.createElement('a');
      link.href = target.href;
      link.className = 'continue-reading-link';

      const context = document.createElement('span');
      context.className = 'continue-reading-context';
      context.textContent = progress.chapter === progress.title ? progress.section : `${progress.chapter} · ${progress.section}`;

      const name = document.createElement('strong');
      name.className = 'continue-reading-topic';
      name.textContent = progress.title;
      link.append(name, context);

      placeholder.setAttribute('aria-labelledby', heading.id);
      placeholder.replaceChildren(heading, link);
      placeholder.hidden = false;
    }
  }

  showReadingLinks();
  window.addEventListener('pageshow', event => { if (event.persisted) showReadingLinks(); });
  window.addEventListener('storage', event => {
    if (!event.key || event.key.startsWith(storagePrefix)) showReadingLinks();
  });
})();
