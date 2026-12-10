(() => {
  const doc = document.documentElement;
  const dialog = document.querySelector('#search-dialog');
  const searchButton = document.querySelector('[data-open-search]');
  const searchInput = document.querySelector('#search');
  const searchStatus = document.querySelector('#search-status');
  const searchResults = document.querySelector('#search-results');
  const showMore = document.querySelector('#show-more');
  const topbar = document.querySelector('.topbar');
  const mobileContents = document.querySelector('#mobile-contents');
  const mobileSummary = mobileContents.querySelector('summary');
  const chapterLinks = [...document.querySelectorAll('.chapter-nav a[href^="#"]')];
  const sections = [...document.querySelectorAll('.lesson, .glossary, .catalog')];
  const normalize = value => value.normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLocaleLowerCase('sk')
    .replace(/\s+/g, ' ')
    .trim();

  function targetFrom(hash) {
    return document.getElementById(hash.slice(1));
  }

  function focusTarget(target) {
    const anchor = target.querySelector(':scope > [data-search-title], :scope > h2') || target;
    anchor.focus({ preventScroll: true });
    return anchor;
  }

  function goTo(target, emphasize = false) {
    if (target.matches('details')) target.open = true;
    focusTarget(target).scrollIntoView({ block: 'start' });
    if (emphasize) target.setAttribute('data-found', '');
  }

  function followLink(event, link) {
    if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    if (event.button !== 0 || !link.hash || !link.getAttribute('href').startsWith('#')) return;
    const target = targetFrom(link.hash);
    if (!target) return;

    event.preventDefault();
    const fromSearch = !!link.closest('#search-dialog');
    if (fromSearch) dialog.close();
    if (mobileContents.open) mobileContents.open = false;
    if (location.hash !== link.hash) history.pushState(null, '', link.hash);
    document.querySelector('[data-found]')?.removeAttribute('data-found');
    goTo(target, fromSearch);
  }

  document.addEventListener('click', event => {
    const link = event.target.closest('a[href^="#"]');
    if (link) followLink(event, link);
    if (mobileContents.open && !mobileContents.contains(event.target)) mobileContents.open = false;
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && mobileContents.open) {
      mobileContents.open = false;
      mobileSummary.focus();
    }
  });

  function openLinkedQuestion() {
    const target = targetFrom(location.hash);
    if (!target?.matches('details')) return;
    target.open = true;
    target.scrollIntoView({ block: 'start' });
  }

  window.addEventListener('hashchange', openLinkedQuestion);
  openLinkedQuestion();
  const initialTarget = targetFrom(location.hash);
  if (initialTarget) focusTarget(initialTarget);

  let navigationFrame = null;
  let activeSection = null;

  function markCurrentSection() {
    navigationFrame = null;
    const line = topbar.getBoundingClientRect().bottom + 56;
    let active = null;
    for (const section of sections) {
      if (section.getBoundingClientRect().top > line) break;
      active = section;
    }
    if (activeSection === active) return;
    activeSection = active;
    for (const link of chapterLinks) {
      if (link.hash === '#' + active?.id) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    }
  }

  function scheduleCurrentSection() {
    if (navigationFrame === null) navigationFrame = requestAnimationFrame(markCurrentSection);
  }

  window.addEventListener('scroll', scheduleCurrentSection, { passive: true });
  window.addEventListener('resize', scheduleCurrentSection);
  scheduleCurrentSection();

  if (typeof dialog.showModal !== 'function') return;

  const pageSize = 24;
  let entries;
  let loading = false;
  let searchError = false;
  let lastQuery = undefined;
  let hits = [];
  let drawn = 0;

  function loadSearch() {
    if (entries || loading) return;
    loading = true;
    searchError = false;
    const indexScript = document.createElement('script');
    function fail() {
      loading = false;
      searchError = true;
      indexScript.remove();
      renderSearch();
    }
    indexScript.src = doc.dataset.searchSrc;
    indexScript.onerror = fail;
    indexScript.onload = () => {
      if (!Array.isArray(window.fytSearchIndex)) {
        fail();
        return;
      }
      entries = window.fytSearchIndex.map(([page, id, title, text, kind, context, aliases]) => ({
        page, id, title, text, kind, context,
        titleKey: normalize(title),
        textKey: normalize(title + ' ' + text + ' ' + aliases),
      }));
      delete window.fytSearchIndex;
      loading = false;
      renderSearch();
    };
    document.head.append(indexScript);
  }

  const kindWeights = { term: 4, chapter: 3, lesson: 2, text: 1, question: 0, passage: 0 };

  function rank(entry, query, words) {
    if (!words.every(word => entry.textKey.includes(word))) return -1;
    const weight = kindWeights[entry.kind];
    if (entry.kind !== 'passage') {
      if (entry.titleKey === query) return 40 + weight;
      if (entry.titleKey.startsWith(query)) return 30 + weight;
      if (words.every(word => entry.titleKey.includes(word))) return 20 + weight;
    }
    if (entry.textKey.includes(query)) return 10 + weight;
    return weight;
  }

  function excerpt(text, query) {
    const key = normalize(text);
    const exact = key.indexOf(query);
    const hit = exact >= 0 ? exact : key.indexOf(query.split(' ')[0]);
    const start = Math.max(0, hit - 34);
    const end = Math.min(text.length, start + 140);
    return (start ? '…' : '') + text.slice(start, end) + (end < text.length ? '…' : '');
  }

  function drawNextPage(query) {
    const end = Math.min(drawn + pageSize, hits.length);
    const fragment = document.createDocumentFragment();
    for (const { entry } of hits.slice(drawn, end)) {
      const row = document.createElement('li');
      const link = document.createElement('a');
      const path = entry.page === doc.dataset.page ? '' : doc.dataset.root + entry.page;
      link.href = path + '#' + entry.id;
      const type = document.createElement('span');
      type.className = 'result-type';
      type.textContent = entry.kind === 'question' ? 'Otázka na zopakovanie · ' + entry.context : entry.context;
      const title = document.createElement('strong');
      title.className = 'result-title';
      title.textContent = entry.title;
      link.append(type, title);
      if (entry.text) {
        const snippet = document.createElement('span');
        snippet.className = 'result-snippet';
        snippet.textContent = excerpt(entry.text, query);
        link.append(snippet);
      }
      row.append(link);
      fragment.append(row);
    }
    searchResults.append(fragment);
    drawn = end;
    showMore.hidden = drawn === hits.length;
    searchStatus.textContent = hits.length
      ? 'Počet výsledkov: ' + hits.length + (drawn < hits.length ? ' · zobrazených ' + drawn : '')
      : 'Tento výraz sa nenašiel. Skús kratší výraz alebo iný tvar slova.';
  }

  function renderSearch() {
    const query = normalize(searchInput.value);
    if (lastQuery === query) return;
    searchResults.replaceChildren();
    showMore.hidden = true;
    drawn = 0;
    if (query.length < 2) {
      searchStatus.textContent = 'Zadaj aspoň dva znaky.';
      return;
    }
    if (!entries) {
      searchStatus.textContent = searchError
        ? 'Vyhľadávanie sa nenačítalo. Skús ho znovu otvoriť.'
        : 'Načítavam vyhľadávanie…';
      return;
    }
    lastQuery = query;
    const words = query.split(' ');
    hits = entries.map(entry => ({ entry, rank: rank(entry, query, words) }))
      .filter(hit => hit.rank >= 0)
      .sort((a, b) => b.rank - a.rank);
    drawNextPage(query);
  }

  function updateSearchViewport() {
    const viewport = window.visualViewport;
    if (viewport) dialog.style.setProperty('--visual-height', viewport.height + 'px');
  }

  searchButton.hidden = false;
  searchButton.addEventListener('click', () => {
    mobileContents.open = false;
    updateSearchViewport();
    dialog.showModal();
    searchInput.focus();
    searchInput.select();
    loadSearch();
    renderSearch();
  });
  window.visualViewport?.addEventListener('resize', updateSearchViewport);
  searchInput.addEventListener('input', () => {
    lastQuery = undefined;
    renderSearch();
  });
  searchInput.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.isComposing) {
      event.preventDefault();
      searchResults.querySelector('a')?.click();
    }
  });
  showMore.addEventListener('click', () => {
    const previouslyDrawn = drawn;
    drawNextPage(lastQuery);
    searchResults.children[previouslyDrawn]?.querySelector('a').focus();
  });
  dialog.addEventListener('click', event => {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      event.preventDefault();
      dialog.close();
    }
  });
})();
