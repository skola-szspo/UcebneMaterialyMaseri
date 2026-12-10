# UcebneMaterialyMaseri

Digitálna knižnica pre odbor masér/masérka. Obsahuje predmet Fyzikálna terapia s učivom štyroch ročníkov zo zdrojového dokumentu `FYT 2026+tvvp.docx`. Každý ročník a kapitola majú vlastnú stránku. V kapitolách sú dostupné časti Výklad, Postupy, Upozornenia a Otázky podľa obsahu zdroja.

[Otvoriť učebnicu na GitHub Pages](https://skola-szspo.github.io/UcebneMaterialyMaseri/)

## Spustenie

Otvorte `index.html` v prehliadači alebo použite projekt ako statický web. Pri kopírovaní knižnice ponechajte vedľa `index.html` priečinky `predmety/`, `kapitoly/`, `assets/` a `aplikacia/` aj súbor `vyhladavanie.js`. Priečinok `kapitoly/` zachováva skoršie verejné odkazy. Na čítanie a vyhľadávanie v skopírovanej knižnici netreba internet.

## Čítanie a pracovné listy

Knižnica a stránka predmetu ponúkajú návrat k poslednej čítanej podkapitole. Pozícia sa uchováva v prehliadači na danom zariadení.

Pracovné listy sú dostupné z predmetu, ročníka a z časti Otázky pri kapitole. Vyberte témy, otvorte pracovný list pre žiakov alebo samostatný hárok odpovedí a použite tlač prehliadača. Každá verzia má vlastný odkaz s výberom tém.

## Úprava učiva

- `data/subjects.json` je zoznam predmetov. Pre každý predmet určuje identifikátor, skratku, katalóg kapitol a prípadné súbory s otázkami a slovníkom.
- `data/catalog.json` určuje poradie kapitol, ich názvy, ročníky a súbory s obsahom pre FYT.
- Súbory kapitol v `data/` obsahujú výklad, zoznamy, tabuľky a odkazy na obrázky. `chapter-1.json` obsahuje aj otázky a slovník prvej kapitoly.
- `data/review-years-*.json` obsahujú ďalšie otázky podľa ID podkapitoly. `data/glossary-book.json` dopĺňa slovník o pojmy z ďalších ročníkov.
- `web/` obsahuje šablónu, štýly a správanie webovej učebnice.

Po úprave dát alebo webových súborov vygenerujte web príkazom `python3 scripts/build.py`. Vygenerované súbory sú `index.html`, stránky v `predmety/` a `aplikacia/`, presmerovania v `kapitoly/` a `vyhladavanie.js`. Na otvorenie hotovej knižnice Python netreba.

Ak potrebujete znova načítať učivo z Wordu, použite `python3 scripts/import_docx.py 'FYT 2026+tvvp.docx'` v prostredí s balíkom Pillow a skontrolujte zmeny pred novým zostavením webu. Import zachová ručne spracovanú úvodnú kapitolu. Pôvodný dokument je uložený iba lokálne.

## Pridanie predmetu

Uložte jeho katalóg a dáta do vlastného podpriečinka v `data/`. Pridajte záznam s jedinečným `id`, skratkou `code` a cestou `catalog` do `data/subjects.json`. Časti `reviews`, `glossary`, `figurePresentation` a `tablePresentation` sú voliteľné. Súbory obsahu sa vyhľadávajú vzhľadom na priečinok katalógu predmetu. Heslá v samostatnom slovníku môžu pôvodnú kapitolu uviesť poľom `chapter_id`. Po zostavení pribudne predmet v knižnici, vlastné stránky ročníkov a jeho obsah vo vyhľadávaní.

## Aplikácia pre iPhone

Otvorte [projekt SZS Maser v Xcode](ios/Ucebnice.xcodeproj), vyberte schému `Ucebnice` a spustite ju na simulátore iPhonu s iOS 17 alebo novším. Xcode pri zostavení zabalí aktuálny vygenerovaný web do aplikácie. Po úprave učiva alebo webových súborov pred ďalším zostavením spustite `python3 scripts/build.py`.

Knižnica, vyhľadávanie, obrázky, otázky aj pracovné listy sú uložené v aplikácii a fungujú offline. Pozícia čítania sa ukladá v aplikácii na danom zariadení. Skopírovaný odkaz na pracovný list používa verejnú webovú adresu, aby sa dal otvoriť aj mimo aplikácie.

Pre simulátor netreba nastavovať podpisový tím. Identifikátor `sk.szspo.ucebnice` je pracovný identifikátor projektu. Pri spúšťaní na fyzickom iPhone vyberte v Xcode svoj podpisový tím.

Mobilná aplikácia môže použiť ten istý katalóg, súbory v `data/` a priečinok `assets/`. Údaje obsahujú text a štruktúru bez HTML. Každá podkapitola, blok, otázka a heslo má ID. Pri úprave textu ID ponechajte, aby odkazy zo slovníka a uložené odkazy na učivo ostali platné.
