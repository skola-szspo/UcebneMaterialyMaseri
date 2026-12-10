#!/usr/bin/env python3
"""Import the RRC book and its year standards into a separate subject."""

import json
import re
import sys
from pathlib import Path
from zipfile import ZipFile

from docx import Document
from docx.table import Table

import import_docx as importer


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "rrc"
STANDARDS_TITLE = "Rozpracované vzdelávacie štandardy zo ŠVP"


def slug(value):
    value = value.lower().replace("ľ", "l").replace("ĺ", "l").replace("ŕ", "r")
    value = value.replace("á", "a").replace("ä", "a").replace("č", "c").replace("ď", "d")
    value = value.replace("é", "e").replace("í", "i").replace("ň", "n").replace("ó", "o")
    value = value.replace("ô", "o").replace("ř", "r").replace("š", "s").replace("ť", "t")
    value = value.replace("ú", "u").replace("ý", "y").replace("ž", "z")
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-")


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def curriculum(path):
    doc = Document(path)
    lessons = []
    current = None
    index = -1
    table_index = 0
    for element in doc.iter_inner_content():
        if isinstance(element, Table):
            table_index += 1
            if current is None:
                raise ValueError(f"Tabuľka {table_index} v {path.name} je pred prvým nadpisom ročníka.")
            rows = [[importer.compact(cell.text) for cell in row.cells] for row in element.rows]
            blocks = current["blocks"]
            block = blocks[-1] if blocks else None
            if not block or block.get("title") != STANDARDS_TITLE or "table" in block:
                block = {"id": f"table-{table_index}"}
                blocks.append(block)
            block.update(kind="table", table={"headers": rows[0], "rows": rows[1:]})
            continue
        index += 1
        text = importer.compact(element.text)
        if not text:
            continue
        if re.fullmatch(r"[34]\. ročník", text, re.I):
            if current and current["id"] == f"rocnik-{text[0]}":
                # The TVVP repeats the grade heading before its detailed standards.
                continue
            if current:
                lessons.append(current)
            current = {"id": f"rocnik-{text[0]}", "title": text.capitalize(), "shortTitle": text.capitalize(),
                       "level": 2, "number": int(text[0]), "blocks": []}
            continue
        if current is None:
            current = {"id": "ciele-rocnikov", "title": "Ciele a vzdelávacie štandardy",
                       "shortTitle": "Ciele a štandardy", "level": 2, "number": 1, "blocks": []}
        if text.casefold() in {"ciele výchovy a vzdelávania", STANDARDS_TITLE.casefold()}:
            current["blocks"].append({"id": f"p{index}", "kind": "text", "title": text})
        elif element.style.name == "List Paragraph":
            if not current["blocks"] or "items" not in current["blocks"][-1]:
                current["blocks"].append({"id": f"p{index}", "kind": "text", "items": [], "ordered": False})
            current["blocks"][-1]["items"].append(text)
        else:
            current["blocks"].append({"id": f"p{index}", "kind": "text", "paragraphs": [text]})
    if current:
        lessons.append(current)
    return {"id": "ciele-vzdelavania", "title": "Ciele a vzdelávacie štandardy", "lessons": lessons}


def main():
    if len(sys.argv) != 3:
        raise SystemExit("Použitie: python3 scripts/import_rrc.py 'RRC.docx' 'tvvp rrc.docx'")
    source_path, curriculum_path = map(Path, sys.argv[1:])
    OUT.mkdir(parents=True, exist_ok=True)
    (ROOT / "assets" / "source").mkdir(parents=True, exist_ok=True)

    # Reuse the Word structure reader while disabling FYT-only omissions.
    importer.SOURCE_CHAPTER_ONE = range(0)
    importer.GENERATED_INDEX_START = 1495
    importer.LITERATURE_START = 1487
    with ZipFile(source_path) as archive:
        source = importer.Source(archive, asset_prefix='rrc-', table_headers={1, 2, 3, 4})
        catalog, generated = importer.import_book(source, source_path.name)

    catalog["title"] = "Rekondično-relaxačné cvičenia"
    catalog["chapters"] = [entry for entry in catalog["chapters"] if entry["id"] != "studijny-program"]
    generated.pop("studijny-program.json", None)
    chapter_no = 0
    for entry in catalog["chapters"]:
        previous_title = entry["title"]
        previous_file = next((name for name, value in generated.items()
                              if value.get("title", "").casefold() == previous_title.casefold()), None)
        title = importer.display_title(previous_title)
        if title.startswith("Úvod do PROBLEMATIKY "):
            title = title.replace("PROBLEMATIKY", "problematiky").replace("REKONDIČNO-RELAXAČNÝCH CVIČENÍ", "rekondično-relaxačných cvičení")
        entry["title"] = title
        entry["id"] = slug(title)
        entry["file"] = entry["id"] + ".json"
        if entry["kind"] == "chapter":
            chapter_no += 1
            entry["number"] = chapter_no
            entry["year"] = 3 if title.casefold() != "problematika svalových disbalancií" and chapter_no < 11 else 4
        if previous_file is not None:
            value = generated.pop(previous_file)
            value["id"] = entry["id"]
            value["title"] = title
            generated[entry["file"]] = value

    # Avoid the generated lists of figures/tables; keep the book's bibliography.
    catalog["chapters"] = [entry for entry in catalog["chapters"] if entry["title"] not in {"Zoznam obrázkov", "Zoznam tabuliek"}]
    for name in list(generated):
        if name.startswith("zoznam-obrazkov") or name.startswith("zoznam-tab"):
            generated.pop(name)

    curriculum_data = curriculum(curriculum_path)
    curriculum_data["source"] = {"file": curriculum_path.name, "note": "Ciele a rozpracované vzdelávacie štandardy pre 3. a 4. ročník."}
    catalog["source"] = {
        "file": source_path.name,
        "relatedFile": curriculum_path.name,
        "note": "Interný metodický materiál pre odbor masér/masérka. Text neprešiel autorizáciou. "
                "© Stredná zdravotnícka škola, Sládkovičova 36, Prešov 2025.",
    }
    catalog["chapters"].append({"id": "ciele-vzdelavania", "title": "Ciele a vzdelávacie štandardy", "year": 0,
                                "file": "ciele-vzdelavania.json", "kind": "appendix"})
    generated["ciele-vzdelavania.json"] = curriculum_data

    for filename, content in generated.items():
        write(OUT / filename, content)
    write(OUT / "catalog.json", catalog)
    library_path = ROOT / "data" / "subjects.json"
    library = json.loads(library_path.read_text(encoding="utf-8"))
    for entry in library["subjects"]:
        if entry["id"] == "rrc":
            break
    else:
        entry = {"id": "rrc"}
        library["subjects"].append(entry)
    entry.update(code="RRC", catalog="rrc/catalog.json")
    entry.setdefault("cover", "assets/source/rrc-image5.png")
    write(library_path, library)
    print(json.dumps({"chapters": len(catalog["chapters"]), "lessons": sum(len(v["lessons"]) for k, v in generated.items() if k.endswith(".json")),
                      "images": len(source.written_assets)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
