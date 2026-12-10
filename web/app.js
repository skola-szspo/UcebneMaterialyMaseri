(() => {
  const dialog = document.querySelector('#search-dialog');
  const topbar = document.querySelector('.topbar');
  const mobileContents = document.querySelector('#mobile-contents');
  const mobileSummary = mobileContents.querySelector('summary');
  const chapterLinks = [...document.querySelectorAll('.nav-scroll a[href^="#"]')];
  const sections = [...document.querySelectorAll('.lesson, .glossary, .catalog')];
  const intro = document.querySelector('#kapitola-1');
  const glossary = document.querySelector('#glossary');
  const introMenus = [...document.querySelectorAll('[data-intro-nav]')];
  const reviewLinks = [...document.querySelectorAll('[data-current-review]')];
  const defaultReview = reviewLinks[0]?.getAttribute('href');
  const years = [...document.querySelectorAll('.year-section')];
  const yearLinks = [...document.querySelectorAll('.year-nav a, .nav-book .nav-years a[href^="#"]')];
  function targetFrom(hash) {
    return document.getElementById(hash.slice(1));
  }

  function focusTarget(target) {
    const anchor = target.querySelector(
      ':scope > [data-search-title], :scope > h2, :scope > .lesson-heading > h2, :scope > .lesson-heading > h3'
    ) || target;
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
    selectYear(link.hash);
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

  function selectYear(hash) {
    if (!years.length) return;
    const year = years.find(section => '#' + section.id === hash);
    if (!year && hash !== '#kapitoly' && hash !== '') return;
    for (const section of years) section.hidden = !!year && section !== year;
    for (const link of yearLinks) {
      if (link.hash === (year ? hash : '#kapitoly')) link.setAttribute('aria-current', 'true');
      else link.removeAttribute('aria-current');
    }
    return year;
  }

  function syncFragment() {
    const year = selectYear(location.hash);
    if (year) year.scrollIntoView({ block: 'start' });
    openLinkedQuestion();
    const target = targetFrom(location.hash);
    if (target) focusTarget(target);
  }

  window.addEventListener('hashchange', syncFragment);
  syncFragment();

  let navigationFrame = null;
  let activeSection = null;

  function markCurrentSection() {
    navigationFrame = null;
    const line = topbar.getBoundingClientRect().bottom + 56;
    let active = null;
    for (const section of sections) {
      const bounds = section.getBoundingClientRect();
      if (bounds.top > line) break;
      if (bounds.bottom >= line) active = section;
    }
    if (intro) {
      const introStarted = intro.getBoundingClientRect().top <= line;
      const readingIntro = introStarted && glossary.getBoundingClientRect().top > line;
      for (const menu of introMenus) menu.hidden = !readingIntro;
    }
    if (activeSection === active) return;
    activeSection = active;
    for (const link of chapterLinks) {
      if (link.hash === '#' + active?.id) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    }
    const href = active?.dataset.review || defaultReview;
    for (const link of reviewLinks) {
      if (href) link.setAttribute('href', href);
    }
  }

  function scheduleCurrentSection() {
    if (navigationFrame === null) navigationFrame = requestAnimationFrame(markCurrentSection);
  }

  window.addEventListener('scroll', scheduleCurrentSection, { passive: true });
  window.addEventListener('resize', scheduleCurrentSection);
  mobileContents.addEventListener('toggle', () => {
    if (!mobileContents.open) return;
    markCurrentSection();
    const pane = mobileContents.querySelector('.nav-scroll');
    const current = pane.querySelector('[aria-current="location"]');
    if (!current) return;
    const scrollArea = pane.scrollHeight > pane.clientHeight ? pane : pane.closest('.mobile-nav');
    const paneBounds = scrollArea.getBoundingClientRect();
    const linkBounds = current.getBoundingClientRect();
    if (linkBounds.top < paneBounds.top || linkBounds.bottom > paneBounds.bottom) {
      scrollArea.scrollTop += linkBounds.top - paneBounds.top - (scrollArea.clientHeight - linkBounds.height) / 2;
    }
  });
  scheduleCurrentSection();

})();
