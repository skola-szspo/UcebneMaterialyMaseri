(() => {
  const dialog = document.querySelector('#search-dialog');
  const searchButton = document.querySelector('[data-open-search]');
  const searchInput = document.querySelector('#search');
  const searchStatus = document.querySelector('#search-status');
  const searchResults = document.querySelector('#search-results');
  const topbar = document.querySelector('.topbar');
  const mobileContents = document.querySelector('#mobile-contents');
  const mobileSummary = mobileContents.querySelector('summary');
  const chapterLinks = [...document.querySelectorAll('.chapter-nav a')];
  const sections = [...document.querySelectorAll('.lesson, .glossary')];
  const normalize = value => value.normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLocaleLowerCase('sk')
    .replace(/\s+/g, ' ')
    .trim();

  function targetFrom(hash) {
    return document.getElementById(hash.slice(1));
  }

  function goTo(target, emphasize = false) {
    if (target.matches('details')) target.open = true;
    const anchor = target.querySelector(':scope > [data-search-title], :scope > h2') || target;
    anchor.focus({ preventScroll: true });
    anchor.scrollIntoView({ block: 'start' });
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
  window.addEventListener('hashchange', () => {
    const target = targetFrom(location.hash);
    if (target?.matches('details')) {
      target.open = true;
      target.scrollIntoView({ block: 'start' });
    }
  });
  const initialTarget = targetFrom(location.hash);
  if (initialTarget?.matches('details')) initialTarget.open = true;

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

  function searchableText(element) {
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        const owner = node.parentElement.closest('[data-search-item], [data-search-ignore], [data-search-title]');
        return owner === element ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
      },
    });
    const chunks = [];
    while (walker.nextNode()) chunks.push(walker.currentNode.textContent);
    return chunks.join(' ').replace(/\s+/g, ' ').trim();
  }

  const sectionEntries = sections.map(section => {
    const title = section.querySelector('h2').textContent.trim();
    return { id: section.id, title, type: 'Časť kapitoly', text: '', weight: 1, aliases: '' };
  });
  const blockEntries = [...document.querySelectorAll('[data-search-item]')].map(element => {
    const title = element.querySelector('[data-search-title]').textContent.trim();
    const term = element.matches('.term');
    const question = element.matches('.question');
    const lesson = element.closest('.lesson')?.dataset.navTitle;
    return {
      id: element.id,
      title,
      type: term ? 'Slovník pojmov' : question ? 'Otázka na zopakovanie · ' + lesson : lesson,
      text: searchableText(element),
      weight: term ? 2 : 0,
      aliases: element.dataset.searchAliases || '',
    };
  });

  const entries = [...sectionEntries, ...blockEntries].map(entry => ({
    ...entry,
    titleKey: normalize(entry.title),
    textKey: normalize(entry.title + ' ' + entry.text + ' ' + entry.aliases),
  }));

  function rank(entry, query, words) {
    if (!words.every(word => entry.textKey.includes(word))) return -1;
    if (entry.titleKey === query) return 30 + entry.weight;
    if (entry.titleKey.startsWith(query)) return 20 + entry.weight;
    if (words.every(word => entry.titleKey.includes(word))) return 10 + entry.weight;
    return entry.weight;
  }

  function excerpt(entry, query, words) {
    const text = entry.text;
    const key = normalize(text);
    const exact = key.indexOf(query);
    const hit = exact >= 0 ? exact : key.indexOf(words[0]);
    const start = Math.max(0, hit - 34);
    const end = Math.min(text.length, start + 140);
    return (start ? '…' : '') + text.slice(start, end) + (end < text.length ? '…' : '');
  }

  function renderSearch() {
    const query = normalize(searchInput.value);
    searchResults.replaceChildren();
    if (query.length < 2) {
      searchStatus.textContent = 'Zadaj aspoň dva znaky.';
      return;
    }
    const words = query.split(' ');
    const hits = entries.map(entry => ({ entry, rank: rank(entry, query, words) }))
      .filter(hit => hit.rank >= 0)
      .sort((a, b) => b.rank - a.rank);
    const count = hits.length;
    searchStatus.textContent = count
      ? 'Počet výsledkov: ' + count
      : 'Tento výraz sa nenašiel. Skús kratší výraz alebo iný tvar slova.';

    const fragment = document.createDocumentFragment();
    for (const { entry } of hits) {
      const row = document.createElement('li');
      const link = document.createElement('a');
      link.href = '#' + entry.id;
      const type = document.createElement('span');
      type.className = 'result-type';
      type.textContent = entry.type;
      const title = document.createElement('strong');
      title.className = 'result-title';
      title.textContent = entry.title;
      link.append(type, title);
      if (entry.text) {
        const snippet = document.createElement('span');
        snippet.className = 'result-snippet';
        snippet.textContent = excerpt(entry, query, words);
        link.append(snippet);
      }
      row.append(link);
      fragment.append(row);
    }
    searchResults.append(fragment);
  }

  function updateSearchViewport() {
    const viewport = window.visualViewport;
    if (!viewport) return;
    dialog.style.setProperty('--visual-height', viewport.height + 'px');
  }

  searchButton.hidden = false;
  searchButton.addEventListener('click', () => {
    mobileContents.open = false;
    updateSearchViewport();
    dialog.showModal();
    searchInput.focus();
    searchInput.select();
  });
  window.visualViewport?.addEventListener('resize', updateSearchViewport);
  searchInput.addEventListener('input', renderSearch);
  searchInput.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.isComposing) {
      event.preventDefault();
      searchResults.querySelector('a')?.click();
    }
  });
  dialog.addEventListener('click', event => {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    event.preventDefault();
    dialog.close();
  });
})();
