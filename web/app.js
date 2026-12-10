(() => {
  const dialog = document.querySelector('#search-dialog');
  const topbar = document.querySelector('.topbar');
  const mobileContents = document.querySelector('#mobile-contents');
  const mobileSummary = mobileContents.querySelector('summary');
  const menuSection = mobileSummary.querySelector('[data-current-section]');
  const outlines = [...document.querySelectorAll('[data-topic-outline]')];
  const chapterLinks = [...document.querySelectorAll('.nav-scroll a[href^="#"]')];
  const topics = [...document.querySelectorAll('.lesson')];
  const panels = [...document.querySelectorAll('[data-chapter-section]')];
  const panelNav = document.querySelector('.chapter-section-nav');
  const panelLinks = [...document.querySelectorAll('[data-section-link]')];
  const reviewLinks = [...document.querySelectorAll('[data-current-review]')];
  const defaultReview = reviewLinks[0]?.getAttribute('href');
  let activePanel;
  let activeTopic;
  let navigationFrame = null;

  function targetFrom(hash) {
    return document.getElementById(hash.slice(1));
  }

  function showPanel(panel) {
    if (!panel || panel === activePanel) return;
    activePanel = panel;
    for (const candidate of panels) candidate.hidden = candidate !== panel;
    for (const outline of outlines) outline.hidden = outline.dataset.topicOutline !== panel.id;
    for (const link of panelLinks) {
      if (link.hash === '#' + panel.id) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    }
    const activeSectionLink = panelNav?.querySelector('[aria-current]');
    if (activeSectionLink) {
      menuSection.textContent = activeSectionLink.textContent;
      menuSection.hidden = false;
    }
    scheduleCurrentTopic();
  }

  function focusTarget(target) {
    const anchor = target.matches('[data-chapter-section]') ? target : target.querySelector(
      ':scope > [data-search-title], :scope > h2, :scope > .lesson-heading > :is(h2,h3,h4)'
    ) || target;
    anchor.focus({ preventScroll: true });
    return anchor;
  }

  function goTo(target, emphasize = false) {
    showPanel(target.closest('[data-chapter-section]'));
    if (target.matches('details.question')) target.open = true;
    const anchor = focusTarget(target);
    const destination = target.matches('[data-chapter-section]') && panelNav ? panelNav : anchor;
    destination.scrollIntoView({ block: 'start' });
    if (emphasize) target.setAttribute('data-found', '');
    scheduleCurrentTopic();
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

  function syncFragment() {
    const target = targetFrom(location.hash);
    showPanel(target?.closest('[data-chapter-section]') || panels[0]);
    if (target) goTo(target);
  }

  function markCurrentTopic() {
    navigationFrame = null;
    const line = topbar.getBoundingClientRect().bottom + 56;
    let active = null;
    for (const topic of topics) {
      if (!topic.getClientRects().length) continue;
      const bounds = topic.getBoundingClientRect();
      if (bounds.top > line) break;
      if (bounds.bottom >= line) active = topic;
    }
    if (activeTopic === active) return;
    activeTopic = active;
    if (active?.classList.contains('chapter-topic')) {
      document.dispatchEvent(new CustomEvent('fyt:reading-topic', { detail: active }));
    }
    const topicId = active?.dataset.originalLesson || active?.id;
    for (const link of chapterLinks) {
      if (link.hash === '#' + active?.id) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    }
    const topicReview = active?.dataset.review;
    const reviewLabel = topicReview === '#' + topicId + '-review'
      ? 'Otázky k tejto téme'
      : 'Otázky k tematickému celku';
    for (const link of reviewLinks) {
      link.setAttribute('href', topicReview || defaultReview);
      link.textContent = topicReview ? reviewLabel : 'Otázky v kapitole';
    }
  }

  function scheduleCurrentTopic() {
    if (navigationFrame === null) navigationFrame = requestAnimationFrame(markCurrentTopic);
  }

  function measureTopbar() {
    document.documentElement.style.setProperty('--topbar-height', topbar.offsetHeight + 'px');
    scheduleCurrentTopic();
  }

  measureTopbar();
  if (typeof ResizeObserver === 'function') new ResizeObserver(measureTopbar).observe(topbar);
  window.addEventListener('hashchange', syncFragment);
  window.addEventListener('scroll', scheduleCurrentTopic, { passive: true });
  window.addEventListener('resize', scheduleCurrentTopic);
  mobileContents.addEventListener('toggle', () => {
    if (!mobileContents.open) return;
    markCurrentTopic();
    const pane = mobileContents.querySelector('.nav-scroll');
    const current = pane?.querySelector('[aria-current="location"]');
    if (!current) return;
    const scrollArea = pane.scrollHeight > pane.clientHeight ? pane : pane.closest('.mobile-nav');
    const paneBounds = scrollArea.getBoundingClientRect();
    const linkBounds = current.getBoundingClientRect();
    if (linkBounds.top < paneBounds.top || linkBounds.bottom > paneBounds.bottom) {
      scrollArea.scrollTop += linkBounds.top - paneBounds.top - (scrollArea.clientHeight - linkBounds.height) / 2;
    }
  });
  syncFragment();
  scheduleCurrentTopic();
})();
