#!/usr/bin/env python3
"""Build the offline scripture corpus used by Chidakasha.

Downloads the Sanskrit/IAST source editions and the separately identified,
public-domain English/French translations. Missing translations stay explicitly
empty; this script never substitutes English for French.
"""
from __future__ import annotations

import json
import re
import sys
import time
from urllib.error import HTTPError
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup
from indic_transliteration import sanscript
from indic_transliteration.sanscript import transliterate

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "app" / "src" / "main" / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)
UA = "Chidakasha-scripture-import/1.0 (educational scripture reader)"
UPANISHAD_RAW = "https://raw.githubusercontent.com/vedicscriptures/upanishads/main"
PYS_RAW = "https://raw.githubusercontent.com/rajesh-krishnan/pys/master/pys.html"

def get_bytes(url: str) -> bytes:
    req = Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/json,text/html,text/plain,*/*",
    })
    last = None
    for attempt in range(9):
        try:
            with urlopen(req, timeout=60) as response:
                return response.read()
        except HTTPError as exc:
            last = exc
            retry_after = exc.headers.get("Retry-After")
            if exc.code == 429:
                delay = int(retry_after) if retry_after and retry_after.isdigit() else min(20 * (attempt + 1), 120)
            elif exc.code in (500, 502, 503, 504):
                delay = min(5 * (attempt + 1), 45)
            else:
                raise
            print(f"HTTP {exc.code} for {url}; retrying in {delay}s (attempt {attempt + 1}/9)", flush=True)
            time.sleep(delay)
        except Exception as exc:
            last = exc
            delay = min(4 * (attempt + 1), 30)
            print(f"Download error for {url}; retrying in {delay}s (attempt {attempt + 1}/9): {exc}", flush=True)
            time.sleep(delay)
    raise RuntimeError(f"Unable to download {url}: {last}")

def get_text(url: str) -> str:
    return get_bytes(url).decode("utf-8-sig")

def write_json(name: str, data: list[dict]) -> None:
    target = ASSETS / name
    target.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{name}: {len(data)} records, {target.stat().st_size} bytes")

def fetch_upanishad(work: str, count: int) -> list[dict]:
    records = []
    for number in range(1, count + 1):
        url = f"{UPANISHAD_RAW}/data/{work}/{number}/index.json"
        item = json.loads(get_text(url))
        ref = item.get("reference", {})
        records.append({
            "group": int(item.get("adhyaya", 1) or 1),
            "subgroup": int(item.get("valli", 1) or 1),
            "number": int(item.get("number_in_valli", item.get("number", number)) or number),
            "order": number,
            "reference": f"{item.get('adhyaya', 1)}.{item.get('valli', 1)}.{item.get('number_in_valli', number)}",
            "devanagari": (item.get("text") or "").strip(),
            "iast": (item.get("iast") or "").strip(),
            "english": "",
            "french": "",
            "kind": item.get("kind", "mantra"),
        })
    return records

def parse_wikisource_html(url: str) -> BeautifulSoup:
    html = get_text(url)
    soup = BeautifulSoup(html, "html.parser")
    for node in soup.select("sup, .reference, .mw-editsection, .ws-noexport"):
        node.decompose()
    return soup

def numbered_paragraphs(soup: BeautifulSoup, max_number: int) -> dict[int, str]:
    """Extract numbered prose passages, preserving a number even when several share a paragraph."""
    root = soup.select_one("#mw-content-text .mw-parser-output") or soup
    found: dict[int, str] = {}
    pattern = re.compile(r"(?<![A-Za-zÀ-ÖØ-öø-ÿ0-9])(\d{1,2})\s*[.)]?\s*(?=[A-ZÀ-ÖØ-Þ«“‘])")
    for node in root.find_all(["p", "li", "div"]):
        if node.find(["p", "li", "div"]):
            continue
        text = " ".join(node.stripped_strings)
        if not text:
            continue
        matches = list(pattern.finditer(text))
        if not matches:
            continue
        for ix, match in enumerate(matches):
            number = int(match.group(1))
            if number < 1 or number > max_number:
                continue
            start = match.end()
            end = matches[ix + 1].start() if ix + 1 < len(matches) else len(text)
            passage = text[start:end].strip(" \t\r\n:;—–-")
            passage = re.sub(r"\s+", " ", passage).strip()
            if passage:
                found[number] = passage
    return found

def fetch_muller_katha() -> dict[tuple[int, int], str]:
    # F. Max Müller, The Sacred Books of the East, vol. XV (1884), public domain.
    url = "https://en.wikisource.org/wiki/Sacred_Books_of_the_East/Volume_15/Katha-upanishad"
    soup = parse_wikisource_html(url)
    root = soup.select_one("#mw-content-text .mw-parser-output") or soup
    sections: list[tuple[int, dict[int, str]]] = []
    current_valli = 0
    current: dict[int, str] = {}
    valli_words = {
        "first valli": 1, "second valli": 2, "third valli": 3,
        "fourth valli": 4, "fifth valli": 5, "sixth valli": 6,
    }
    for node in root.find_all(["h2", "h3", "h4", "p", "li"]):
        if node.name in ("h2", "h3", "h4"):
            title = " ".join(node.stripped_strings).lower().replace("î", "i").replace("â", "a")
            matched = next((v for phrase, v in valli_words.items() if phrase in title), None)
            if matched is not None:
                if current_valli:
                    sections.append((current_valli, current))
                current_valli, current = matched, {}
            continue
        if not current_valli:
            continue
        text = " ".join(node.stripped_strings)
        if not text:
            continue
        pattern = re.compile(r"(?<![A-Za-z0-9])(\d{1,2})\.\s*(?=[A-Z\"'(\[])")
        matches = list(pattern.finditer(text))
        for ix, match in enumerate(matches):
            number = int(match.group(1))
            if number < 1 or number > 40:
                continue
            passage = text[match.end():(matches[ix + 1].start() if ix + 1 < len(matches) else len(text))]
            passage = re.sub(r"\s+", " ", passage).strip(" \t\r\n:;—–-")
            if passage:
                current[number] = passage
    if current_valli:
        sections.append((current_valli, current))
    result: dict[tuple[int, int], str] = {}
    # Use the source edition's six-valli sequence. Missing individual text remains blank.
    for valli, passages in sections:
        for local, value in passages.items():
            result[(valli, local)] = value
    return result

MANDUKYA_FRENCH = {
    1: "Om ! Cette syllabe est tout cet univers. En voici l'explication : le passé, le présent et l'avenir, tout est véritablement la syllabe Om. Et ce qui dépasse les trois temps est également Om.",
    2: "Tout ceci est véritablement Brahman. Cet Ātman est Brahman. Cet Ātman possède quatre quarts.",
    3: "L'état de veille, tourné vers l'extérieur, connaît les objets extérieurs. Il a sept membres et dix-neuf ouvertures ; il jouit des objets grossiers. C'est Vaiśvānara, le premier quart.",
    4: "L'état de rêve, tourné vers l'intérieur, connaît les objets intérieurs. Il a sept membres et dix-neuf ouvertures ; il jouit des objets subtils. C'est Taijasa, le deuxième quart.",
    5: "Lorsque l'être endormi ne désire aucun désir et ne voit aucun rêve, il est dans le sommeil profond. Unifié, devenu masse de conscience, fait de félicité et jouissant de la félicité, avec la conscience pour ouverture, il est Prājña, le troisième quart.",
    6: "Celui-ci est le Seigneur de tout, l'Omniscient, le maître intérieur. Il est la source de tout, car il est l'origine et la dissolution des êtres.",
    7: "Ce n'est ni une conscience tournée vers l'intérieur, ni une conscience tournée vers l'extérieur, ni l'une et l'autre à la fois ; ce n'est pas une masse de conscience, ni une conscience ordinaire, ni une absence de conscience. Il est imperceptible, sans relation mondaine, insaisissable, sans signe distinctif, impensable et indéfinissable. Il est l'essence de la connaissance de l'unité de l'Ātman, l'apaisement de toute manifestation, paisible, bienheureux et non duel. C'est le quatrième : on le tient pour l'Ātman. C'est lui qu'il faut discerner.",
    8: "Cet Ātman, considéré sous le rapport de la syllabe Om, possède quatre quarts. Les éléments sonores (mātrā) sont les quarts, et les quarts sont les éléments sonores : A, U et M.",
    9: "Vaiśvānara, l'état de veille, est la lettre A, le premier élément, en raison de son association avec le commencement et avec l'obtention. Celui qui le connaît obtient tous les désirs et devient le premier.",
    10: "Taijasa, l'état de rêve, est la lettre U, le deuxième élément, en raison de son élévation et de sa position intermédiaire. Celui qui le connaît élève la continuité de la connaissance et devient égal ; nul ignorant de Brahman ne naît dans sa lignée.",
    11: "Prājña, l'état de sommeil profond, est la lettre M, le troisième élément, en raison de la mesure et de l'absorption. Celui qui le connaît mesure véritablement cet univers et en devient le lieu d'absorption.",
    12: "Le quatrième est sans élément sonore, sans relation mondaine, apaisement de toute manifestation, bienheureux et non duel. Ainsi, Om est véritablement l'Ātman. Celui qui le connaît, par son propre Ātman, entre dans l'Ātman."
}

def fetch_hume_mandukya() -> dict[int, str]:
    # R. E. Hume, The Thirteen Principal Upanishads (1921), public-domain translation.
    url = "https://www.unitiveknowledge.org/library/texts/mandukya-hume/mandukya"
    soup = parse_wikisource_html(url)
    root = soup.select_one("main") or soup.select_one("article") or soup
    lines = [re.sub(r"\s+", " ", line).strip() for line in root.get_text("\n", strip=True).splitlines()]
    found: dict[int, str] = {}
    current: int | None = None
    buffer: list[str] = []

    def store() -> None:
        nonlocal buffer, current
        if current is not None:
            passage = " ".join(buffer).strip()
            if passage:
                found[current] = passage
        buffer = []

    marker_pattern = re.compile(r"^(\d{1,2})\.\s+\1$")
    heading_prefixes = (
        "The mystic symbolism of the word",
        "(a) identified with",
        "(b) representing in its phonetic",
        "Copy link to verse",
    )
    for line in lines:
        marker = marker_pattern.match(line)
        if marker:
            store()
            candidate = int(marker.group(1))
            current = candidate if 1 <= candidate <= 12 else None
            continue
        if current is None or not line:
            continue
        if line == f"Copy link to verse {current}":
            store()
            current = None
            continue
        if any(line.startswith(prefix) for prefix in heading_prefixes):
            continue
        # The site may split one passage over several HTML blocks; join them as one
        # translation while keeping every passage number anchored to its own marker.
        buffer.append(line)
    store()
    if set(found) != set(range(1, 13)):
        missing = sorted(set(range(1, 13)) - set(found))
        raise RuntimeError(f"Hume Mandukya extraction incomplete; missing numbered passages: {missing}")
    return found

def parse_js_array(source: str, key: str) -> list:
    match = re.search(r'patanjali_data\["' + re.escape(key) + r'"\]\s*=\s*(\[\[.*?\]\]);', source, re.S)
    if not match:
        raise RuntimeError(f"Could not locate patanjali_data[{key}]")
    array_text = re.sub(r",\s*([\]}])", r"\1", match.group(1))
    return json.loads(array_text)

def build_yoga_sutras() -> list[dict]:
    source = get_text(PYS_RAW)
    sanskrit_padas = parse_js_array(source, "patanjali")
    vivekananda_padas = parse_js_array(source, "vivekananda")
    expected = [51, 55, 56, 34]
    if len(sanskrit_padas) != 4 or len(vivekananda_padas) != 4:
        raise RuntimeError("Yoga Sutra source does not contain four pādas")
    try:
        from indic_transliteration.sanscript import transliterate, ITRANS, DEVANAGARI, IAST
    except Exception as exc:
        raise RuntimeError("indic-transliteration is required for ITRANS conversion") from exc
    result = []
    for pada in range(4):
        if len(sanskrit_padas[pada]) != expected[pada] or len(vivekananda_padas[pada]) != expected[pada]:
            raise RuntimeError(f"Unexpected sutra count in pāda {pada + 1}")
        for number, (itrans, english) in enumerate(zip(sanskrit_padas[pada], vivekananda_padas[pada]), 1):
            clean = re.sub(r"\s*\|\|\s*\d+\s*\|\|\s*", "", itrans).strip()
            devanagari = transliterate(clean, ITRANS, DEVANAGARI)
            iast = transliterate(clean, ITRANS, IAST)
            english = re.sub(r"^\d+\.\s*", "", english.strip())
            result.append({
                "group": pada + 1, "subgroup": 0, "number": number,
                "reference": f"{pada + 1}.{number}",
                "devanagari": devanagari, "iast": iast,
                "english": english, "french": ""
            })
    if len(result) != 196:
        raise RuntimeError(f"Expected 196 Yoga Sutras, received {len(result)}")
    return result

def enrich_gita() -> None:
    path = ASSETS / "bhagavad_gita.json"
    if not path.exists():
        raise RuntimeError("bhagavad_gita.json is missing from app assets")
    verses = json.loads(path.read_text(encoding="utf-8"))
    pages: dict[int, dict[int, str]] = {}
    for chapter in range(1, 19):
        page = f"La_Bhagavad-Gîtâ,_ou_le_Chant_du_Bienheureux/Chapitre_{chapter}"
        query = urlencode({"action": "parse", "page": page, "prop": "text", "format": "json", "formatversion": 2, "maxlag": 5})
        api = "https://fr.wikisource.org/w/api.php?" + query
        response = json.loads(get_text(api))
        parsed = response.get("parse", {})
        text_value = parsed.get("text", "")
        html = text_value if isinstance(text_value, str) else text_value.get("*", "")
        if not html:
            raise RuntimeError(f"Wikisource returned no parsed HTML for Bhagavad Gita chapter {chapter}: {response}")
        soup = BeautifulSoup(html, "html.parser")
        pages[chapter] = numbered_paragraphs(soup, 80)
        print(f"Burnouf French chapter {chapter}/18: {len(pages[chapter])} numbered entries", flush=True)
        time.sleep(3.0)
    for verse in verses:
        chapter = int(verse["chapter"])
        number = int(verse["verse"])
        french_map = pages.get(chapter, {})
        # Burnouf's 1861 edition omits the later-recension question sometimes numbered 13.1.
        lookup = number - 1 if chapter == 13 and 1 not in french_map else number
        verse["french"] = french_map.get(lookup, "")
        verse["french_source"] = "É.-L. Burnouf, 1861" if verse["french"] else ""
    missing = sum(1 for verse in verses if not verse.get("french"))
    path.write_text(json.dumps(verses, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Bhagavad Gita: {len(verses)} entries; French translation missing on {missing} passages", flush=True)
    if missing > 80:
        print("Warning: the Burnouf extraction left more than 80 French passages unmatched; check chapter numbering and source HTML.", flush=True)

def main() -> None:
    enrich_gita()
    mandukya = fetch_upanishad("mandukya", 12)
    mandukya_en = fetch_hume_mandukya()
    for entry in mandukya:
        entry["english"] = mandukya_en.get(entry["number"], "")
        entry["french"] = MANDUKYA_FRENCH.get(entry["number"], "")
        entry["french_source"] = "Traduction française originale Chidakasha, d’après le sanskrit, contrôlée avec Hume (1921)."
    if len(mandukya) != 12:
        raise RuntimeError("Māṇḍūkya source count is not 12")
    write_json("mandukya_upanishad.json", mandukya)

    katha = fetch_upanishad("katha", 120)
    katha_en = fetch_muller_katha()
    for entry in katha:
        global_valli = (entry["group"] - 1) * 3 + entry["subgroup"]
        entry["english"] = katha_en.get((global_valli, entry["number"]), "")
        entry["french"] = ""
    if len(katha) != 120:
        raise RuntimeError("Kaṭha source count is not 120")
    write_json("katha_upanishad.json", katha)

    yoga = build_yoga_sutras()
    write_json("yoga_sutras.json", yoga)

    # Reuse the GPL-3 licenses of the two source corpora and record every edition.
    (ASSETS / "GPL-3.0-upanishads.txt").write_bytes(get_bytes("https://raw.githubusercontent.com/vedicscriptures/upanishads/main/LICENSE"))
    (ASSETS / "GPL-3.0-yoga-source.txt").write_bytes(get_bytes("https://raw.githubusercontent.com/rajesh-krishnan/pys/master/LICENSE"))
    print("Scripture corpus generation completed.")

if __name__ == "__main__":
    main()
