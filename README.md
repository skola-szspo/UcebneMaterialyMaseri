# UcebneMaterialyMaseri

Digitálna učebnica k 1. kapitole predmetu FYT, Úvod do fyzikálnej terapie, pre odbor masér/masérka. Obsahuje šesť tematických celkov, slovník, vyhľadávanie v učive a otázky s rozklikávacími odpoveďami po každom celku.

## Spustenie

Otvorte [učebnicu na GitHub Pages](https://skola-szspo.github.io/UcebneMaterialyMaseri/) aj na mobile.

Otvorte `index.html` v prehliadači alebo použite projekt ako statický web. Pri kopírovaní na iné zariadenie ponechajte priečinok `assets/` vedľa `index.html`. Učivo, obrázky, navigácia a vyhľadávanie fungujú aj bez internetu. Odkazy na pôvodné zdroje obrázkov vedú na web.

## Úprava učiva

- `data/chapter-1.json` obsahuje učivo, otázky, slovník a odkazy na obrázky. Zdrojom je 1. kapitola dokumentu `FYT 2026+tvvp.docx`.
- `web/` obsahuje šablónu, štýly a správanie webovej učebnice.
- `assets/` obsahuje štyri obrázky zo zdrojovej kapitoly.

Po úprave dát alebo webových súborov vygenerujte `index.html` príkazom:

```sh
python3 scripts/build.py
```

Na otvorenie vygenerovanej stránky Python netreba.

## Použitie v mobilnej aplikácii

Mobilná aplikácia môže použiť ten istý súbor `data/chapter-1.json` a priečinok `assets/`. Polia `lessons`, `blocks`, `questions` a `glossary` obsahujú text a štruktúru bez HTML. Každý celok, blok, otázka a heslo má vlastné ID. Pri úprave textu ID ponechajte, aby odkazy zo slovníka a uložené odkazy na učivo ostali platné. Odkaz zo slovníka tvorí dvojica `lessonId` a `blockId`.
