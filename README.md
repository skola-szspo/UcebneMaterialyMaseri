# UcebneMaterialyMaseri

Digitálna učebnica fyzikálnej terapie pre odbor masér/masérka. Zahŕňa učivo štyroch ročníkov zo zdrojového dokumentu `FYT 2026+tvvp.docx`, učebné plány, ilustrácie, tabuľky a literatúru. Po tematických celkoch sú otázky s rozklikávacími odpoveďami. Vyhľadávanie prehľadáva všetky ročníky.

[Otvoriť učebnicu na GitHub Pages](https://skola-szspo.github.io/UcebneMaterialyMaseri/)

## Spustenie

Otvorte `index.html` v prehliadači alebo použite projekt ako statický web. Pri kopírovaní učebnice ponechajte vedľa `index.html` priečinky `kapitoly/` a `assets/` aj súbor `vyhladavanie.js`. Na čítanie a hľadanie v takto skopírovanej učebnici netreba internet. Odkazy na pôvodné zdroje obrázkov a literatúry môžu viesť na web.

## Úprava učiva

- `data/catalog.json` určuje poradie kapitol, ich názvy, ročníky a súbory s obsahom.
- Súbory kapitol v `data/` obsahujú výklad, zoznamy, tabuľky a odkazy na obrázky. `chapter-1.json` obsahuje aj otázky a slovník prvej kapitoly.
- `data/review-years-*.json` obsahujú ďalšie otázky podľa ID podkapitoly. `data/glossary-book.json` dopĺňa slovník o pojmy z ďalších ročníkov.
- `web/` obsahuje šablónu, štýly a správanie webovej učebnice.

Po úprave dát alebo webových súborov vygenerujte web príkazom `python3 scripts/build.py`. Vygenerované súbory sú `index.html`, `kapitoly/*.html` a `vyhladavanie.js`. Na otvorenie hotovej učebnice Python netreba.

Ak potrebujete znova načítať učivo z Wordu, použite `python3 scripts/import_docx.py 'FYT 2026+tvvp.docx'` v prostredí s balíkom Pillow a skontrolujte zmeny pred novým zostavením webu. Import zachová ručne spracovanú úvodnú kapitolu. Pôvodný dokument je uložený iba lokálne.

## Použitie v mobilnej aplikácii

Mobilná aplikácia môže použiť ten istý katalóg, súbory v `data/` a priečinok `assets/`. Údaje obsahujú text a štruktúru bez HTML. Každá podkapitola, blok, otázka a heslo má ID. Pri úprave textu ID ponechajte, aby odkazy zo slovníka a uložené odkazy na učivo ostali platné.
