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
    text = re.sub(r"\s+", " ", root.get_text(" ", strip=True))
    found: dict[int, str] = {}
    for number in range(1, 13):
        # The reader marks each passage with "n. n" followed by "Copy link to verse n".
        marker = re.search(rf"(?<!\d){number}\.\s+{number}(?=\s)", text)
        if not marker:
            raise RuntimeError(f"Hume Mandukya source marker {number}. {number} was not found")
        ending = re.search(rf"Copy link to verse {number}\b", text[marker.end():], re.I)
        if not ending:
            raise RuntimeError(f"Hume Mandukya passage {number} has no closing anchor")
        passage = text[marker.end():marker.end() + ending.start()].strip()
        passage = re.sub(r"^The mystic symbolism of the word ['’]Om['’]:\s*\(a\)[^.]*\.\s*", "", passage, flags=re.I)
        passage = re.sub(r"^\(b\)\s*representing in its phonetic elements the four states of the Self\s*", "", passage, flags=re.I)
        passage = re.sub(r"\s+", " ", passage).strip()
        if not passage:
            raise RuntimeError(f"Hume Mandukya passage {number} parsed as empty")
        found[number] = passage
    return found

def parse_js_array(source: str, key: str) -> list:
    match = re.search(r'patanjali_data\["' + re.escape(key) + r'"\]\s*=\s*(\[\[.*?\]\]);', source, re.S)
    if not match:
        raise RuntimeError(f"Could not locate patanjali_data[{key}]")
    array_text = re.sub(r",\s*([\]}])", r"\1", match.group(1))
    return json.loads(array_text)

YOGA_FRENCH = {
    "1.1": "Voici maintenant l'enseignement du yoga.",
    "1.2": "Le yoga est la cessation des fluctuations du citta, le champ de la pensée.",
    "1.3": "Alors le voyant demeure dans sa propre nature.",
    "1.4": "Dans les autres états, le voyant s'identifie aux fluctuations du mental.",
    "1.5": "Les fluctuations sont de cinq sortes ; elles peuvent être douloureuses ou non douloureuses.",
    "1.6": "Ce sont la connaissance juste, l'erreur, la construction verbale, le sommeil et la mémoire.",
    "1.7": "La perception directe, l'inférence et le témoignage digne de confiance sont les sources de connaissance juste.",
    "1.8": "L'erreur est une connaissance fausse qui ne repose pas sur la réalité propre de son objet.",
    "1.9": "La construction verbale naît de paroles auxquelles ne correspond aucune réalité.",
    "1.10": "Le sommeil est une fluctuation du mental fondée sur l'expérience de l'absence.",
    "1.11": "La mémoire est la conservation d'un objet déjà expérimenté, sans qu'il soit perdu.",
    "1.12": "La cessation de ces fluctuations s'obtient par la pratique et le détachement.",
    "1.13": "La pratique est l'effort soutenu pour demeurer fermement établi dans cette stabilité.",
    "1.14": "Elle devient solidement enracinée lorsqu'elle est poursuivie longtemps, sans interruption et avec soin.",
    "1.15": "Le détachement est la maîtrise de celui qui ne convoite plus les objets perçus ni ceux dont parlent les traditions.",
    "1.16": "Le détachement suprême naît de la connaissance du puruṣa ; il libère même du désir envers les qualités de la nature.",
    "1.17": "La concentration avec connaissance s'accompagne de raisonnement, d'examen subtil, de félicité et du sentiment d'être.",
    "1.18": "Il existe un autre samādhi, précédé par la pratique de la cessation ; seules subsistent alors les impressions latentes.",
    "1.19": "Chez ceux qui sont absorbés dans la nature sans avoir atteint le détachement suprême, cet état peut conduire à une nouvelle manifestation.",
    "1.20": "Pour les autres, cet état est atteint par la foi, l'énergie, la mémoire attentive, la concentration et le discernement.",
    "1.21": "Le succès est proche pour ceux dont l'aspiration et l'énergie sont intenses.",
    "1.22": "Il existe toutefois des degrés : doux, moyen ou intense.",
    "1.23": "Ou bien par l'abandon confiant à Īśvara.",
    "1.24": "Īśvara est un puruṣa particulier, que n'atteignent ni les afflictions, ni les actes, ni leurs fruits, ni les impressions latentes.",
    "1.25": "En lui, la connaissance omnisciente est sans limite.",
    "1.26": "Il est le maître des maîtres les plus anciens, car le temps ne le limite pas.",
    "1.27": "Son signe sonore est le praṇava : Om.",
    "1.28": "Sa répétition, accompagnée de la contemplation de son sens, constitue la pratique.",
    "1.29": "De cette pratique vient le retour de la conscience vers l'intérieur et la disparition des obstacles.",
    "1.30": "La maladie, l'inertie, le doute, la négligence, la paresse, l'attachement aux plaisirs sensoriels, l'illusion, l'impossibilité d'atteindre la concentration et son instabilité sont les obstacles qui dispersent le mental.",
    "1.31": "La souffrance, l'abattement, l'agitation du corps et une respiration irrégulière accompagnent cette dispersion.",
    "1.32": "Pour les écarter, il faut pratiquer la fixation du mental sur un seul principe ou objet.",
    "1.33": "La sérénité du citta se cultive par l'amitié envers les êtres heureux, la compassion envers ceux qui souffrent, la joie devant la vertu et l'équanimité devant ce qui est blâmable.",
    "1.34": "Ou bien par l'expulsion du souffle et sa rétention.",
    "1.35": "Ou bien par une expérience subtile des sens, qui stabilise le mental.",
    "1.36": "Ou bien par la contemplation d'une lumière intérieure, sereine et libre de souffrance.",
    "1.37": "Ou bien en prenant pour support un cœur libéré de l'attachement aux objets des sens.",
    "1.38": "Ou bien en s'appuyant sur la connaissance qui apparaît dans le rêve ou le sommeil profond.",
    "1.39": "Ou bien par la méditation sur tout objet qui inspire l'élévation.",
    "1.40": "La maîtrise du yogin s'étend du plus petit atome jusqu'à l'infiniment grand.",
    "1.41": "Lorsque les fluctuations du mental se sont apaisées, celui-ci devient semblable à un cristal transparent et prend la couleur de ce qui connaît, de l'acte de connaître ou de l'objet connu.",
    "1.42": "Lorsque le mot, son sens et la connaissance qu'on en a sont confondus, il s'agit de la concentration réflexive, savitarkā.",
    "1.43": "Lorsque la mémoire est purifiée et que le mental semble dépourvu de sa propre forme, l'objet seul resplendit : c'est la concentration non réflexive, nirvitarkā.",
    "1.44": "Par cette explication sont également décrites les concentrations qui portent sur les objets subtils, avec réflexion subtile ou sans réflexion subtile.",
    "1.45": "Le domaine des objets subtils s'achève dans la nature primordiale, prakṛti.",
    "1.46": "Toutes ces concentrations sont accompagnées d'une semence.",
    "1.47": "Lorsque la concentration sans réflexion subtile est parfaitement clarifiée, le mental devient limpide et stable.",
    "1.48": "La connaissance qui s'y manifeste est porteuse de vérité.",
    "1.49": "La connaissance issue du témoignage ou de l'inférence porte sur les objets généraux ; celle-ci porte sur le particulier, tel qu'il est directement connu.",
    "1.50": "L'impression née de cette connaissance fait obstacle aux autres impressions latentes.",
    "1.51": "Lorsque même cette impression est à son tour apaisée et que toutes les autres cessent, advient le samādhi sans semence."
}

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
                "english": english, "french": YOGA_FRENCH.get(f"{pada + 1}.{number}", ""),
                "french_source": "Traduction française originale Chidakasha, d’après le sūtra sanskrit."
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
