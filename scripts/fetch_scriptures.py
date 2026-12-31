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
from concurrent.futures import ThreadPoolExecutor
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
    def load_one(number: int) -> dict:
        url = f"{UPANISHAD_RAW}/data/{work}/{number}/index.json"
        item = json.loads(get_text(url))
        return {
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
        }

    # Fetch a small bounded batch concurrently; executor.map preserves source order.
    with ThreadPoolExecutor(max_workers=5) as pool:
        records = list(pool.map(load_one, range(1, count + 1)))
    if len(records) != count or any(not r["devanagari"] or not r["iast"] for r in records):
        raise RuntimeError(f"Incomplete Sanskrit/IAST source for {work}: {len(records)} records")
    print(f"{work}: retrieved {len(records)} Sanskrit/IAST records", flush=True)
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

MANDUKYA_ENGLISH = {
    1: "Om is this whole universe. Its explanation is this: all that is past, present and future is truly Om; and whatever is beyond the three times is also Om.",
    2: "All this is indeed Brahman. This Self is Brahman. This Self has four quarters.",
    3: "The first quarter is Vaiśvānara, whose field is the waking state, whose awareness is outward, who has seven limbs and nineteen mouths, and who experiences gross objects.",
    4: "The second quarter is Taijasa, whose field is the dream state, whose awareness is inward, who has seven limbs and nineteen mouths, and who experiences subtle objects.",
    5: "The third quarter is Prājña, in whom the sleeper desires no desire and sees no dream. He is unified, a mass of consciousness, full of bliss and enjoying bliss; consciousness is his doorway.",
    6: "This is the Lord of all, the knower of all, the inner ruler, the source of all; for it is the origin and dissolution of beings.",
    7: "The fourth is neither inwardly conscious nor outwardly conscious, neither both nor a mass of consciousness, neither ordinary consciousness nor unconsciousness. It is unseen, beyond worldly dealings, ungraspable, without distinguishing mark, unthinkable and indescribable; the essence of the awareness of the one Self, the cessation of all phenomena, peaceful, auspicious and non-dual. This is the Self, to be known.",
    8: "This very Self, considered in relation to the syllable Om, has four quarters. The sound-elements are the quarters, and the quarters are the sound-elements: A, U and M.",
    9: "Vaiśvānara, the waking state, is the sound A, the first element, because of beginning and pervasion. One who knows this obtains all desires and becomes foremost.",
    10: "Taijasa, the dream state, is the sound U, the second element, because of elevation and the middle position. One who knows this advances the continuity of knowledge and is treated equally; no one ignorant of Brahman is born in that lineage.",
    11: "Prājña, the deep-sleep state, is the sound M, the third element, because of measure and absorption. One who knows this measures the whole world and becomes its place of absorption.",
    12: "The fourth is without a sound-element, beyond worldly dealings, the cessation of phenomena, auspicious and non-dual. Thus Om is truly the Self. One who knows this enters the Self through the Self."
}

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
    "1.51": "Lorsque même cette impression est à son tour apaisée et que toutes les autres cessent, advient le samādhi sans semence.",
    "2.1": "L'ascèse, l'étude de soi et des textes sacrés, ainsi que l'abandon à Īśvara constituent le yoga de l'action, kriyā-yoga.",
    "2.2": "Ce yoga vise à cultiver le samādhi et à atténuer les afflictions.",
    "2.3": "Les afflictions sont l'ignorance, le sentiment du moi, le désir, l'aversion et l'attachement à la vie.",
    "2.4": "L'ignorance est le terrain où prennent racine les autres afflictions, qu'elles soient latentes, atténuées, interrompues ou pleinement manifestées.",
    "2.5": "L'ignorance consiste à prendre l'impermanent pour permanent, l'impur pour pur, la souffrance pour bonheur et le non-Soi pour le Soi.",
    "2.6": "Le sentiment du moi, asmitā, est l'identification du voyant avec l'instrument de la vision.",
    "2.7": "Le désir, rāga, s'attache à ce qui a été éprouvé comme plaisir.",
    "2.8": "L'aversion, dveṣa, s'attache à ce qui a été éprouvé comme souffrance.",
    "2.9": "L'attachement à la vie, qui subsiste par sa propre force, est enraciné même chez le sage.",
    "2.10": "Les formes subtiles de ces afflictions doivent être résorbées en leur cause.",
    "2.11": "Leurs manifestations grossières doivent être écartées par la méditation.",
    "2.12": "Le réservoir des actes karmiques prend racine dans les afflictions ; ses fruits sont éprouvés dans la vie présente ou dans une vie future.",
    "2.13": "Tant que cette racine subsiste, elle porte des fruits sous forme de naissance, de durée de vie et d'expériences de plaisir ou de douleur.",
    "2.14": "Ces fruits sont agréables ou pénibles selon que leurs causes sont la vertu ou le vice.",
    "2.15": "Pour celui qui discerne, tout est souffrance : à cause du changement, de l'angoisse, des impressions latentes et du conflit entre les qualités de la nature.",
    "2.16": "La souffrance qui n'est pas encore advenue doit être évitée.",
    "2.17": "La cause de cette souffrance à éviter est l'union du voyant et du visible.",
    "2.18": "Le visible est constitué des éléments et des facultés ; il a pour qualités la luminosité, l'activité et l'inertie, et sert à la fois l'expérience et la libération du voyant.",
    "2.19": "Les qualités se présentent sous quatre états : manifesté, non manifesté, seulement différencié et sans signe distinctif.",
    "2.20": "Le voyant n'est que pure conscience ; bien qu'il soit pur, il semble voir à travers les colorations de l'intellect.",
    "2.21": "Le visible existe pour lui, le voyant.",
    "2.22": "Pour celui qui a atteint son but, le visible a cessé d'être ; il ne disparaît pourtant pas pour les autres, car il leur est commun.",
    "2.23": "L'union du possesseur et du possédé permet de reconnaître la nature propre des deux pouvoirs : celui qui voit et celui qui est vu.",
    "2.24": "L'ignorance est la cause de cette union.",
    "2.25": "Lorsque l'ignorance disparaît, l'union disparaît également : c'est la cessation de ce qui devait être évité et l'autonomie du voyant.",
    "2.26": "Le moyen de détruire l'ignorance est une pratique ininterrompue du discernement.",
    "2.27": "La connaissance de celui qui discerne atteint sept degrés, jusqu'à son accomplissement.",
    "2.28": "Par la pratique des différents membres du yoga, les impuretés sont détruites et la connaissance resplendit jusqu'au discernement.",
    "2.29": "Les huit membres du yoga sont les disciplines, les observances, la posture, le contrôle du souffle, le retrait des sens, la concentration, la méditation et le samādhi.",
    "2.30": "Les disciplines sont la non-violence, la vérité, le non-vol, la continence et le non-possessivité.",
    "2.31": "Ces disciplines deviennent un grand vœu universel lorsqu'elles ne sont limitées ni par la naissance, ni par le lieu, ni par l'époque, ni par les circonstances.",
    "2.32": "Les observances sont la pureté, le contentement, l'ascèse, l'étude et l'abandon à Īśvara.",
    "2.33": "Lorsque surgissent des pensées contraires au yoga, on cultive les pensées opposées.",
    "2.34": "Les pensées contraires au yoga, telles que la violence, peuvent être accomplies, provoquées ou approuvées ; elles peuvent naître de l'avidité, de la colère ou de l'égarement, et être faibles, moyennes ou intenses. Elles engendrent une souffrance et une ignorance sans limites : il faut donc cultiver leurs opposés.",
    "2.35": "Lorsque la non-violence est fermement établie, toute hostilité cesse en présence du yogin.",
    "2.36": "Lorsque la vérité est fermement établie, les actes et leurs fruits se conforment à la parole du yogin.",
    "2.37": "Lorsque le non-vol est fermement établi, toutes les richesses se présentent au yogin.",
    "2.38": "Lorsque la continence est fermement établie, l'énergie est acquise.",
    "2.39": "Lorsque la non-possessivité est fermement établie, la connaissance des existences antérieures apparaît.",
    "2.40": "La pureté du corps engendre le désenchantement envers son propre corps et la fin de l'attachement au contact d'autrui.",
    "2.41": "La pureté fait aussi naître la clarté de l'être intérieur, la joie de l'esprit, la concentration, la maîtrise des sens et l'aptitude à connaître le Soi.",
    "2.42": "Du contentement naît un bonheur suprême.",
    "2.43": "L'ascèse détruit les impuretés et confère au corps et aux sens des pouvoirs particuliers.",
    "2.44": "Par l'étude et la récitation sacrée vient la communion avec la divinité choisie.",
    "2.45": "Par l'abandon à Īśvara, le samādhi est atteint.",
    "2.46": "La posture doit être stable et aisée.",
    "2.47": "La posture devient stable et aisée lorsque l'effort se relâche et que l'esprit se fixe sur l'illimité.",
    "2.48": "Alors, les couples d'opposés ne troublent plus le yogin.",
    "2.49": "La posture étant maîtrisée, vient le contrôle du mouvement de l'expiration et de l'inspiration.",
    "2.50": "Ce contrôle du souffle comporte des mouvements externes, internes ou suspendus ; il se règle selon le lieu, le temps et le nombre, et peut être long ou bref.",
    "2.51": "Le quatrième contrôle du souffle dépasse le domaine de l'expiration et de l'inspiration.",
    "2.52": "Alors s'amenuise le voile qui recouvre la lumière du citta.",
    "2.53": "Et le mental devient apte à la concentration.",
    "2.54": "Le retrait des sens se produit lorsque les facultés cessent de suivre leurs objets et, comme si elles imitaient le citta, se tournent vers leur nature intérieure.",
    "2.55": "De là naît la maîtrise suprême des sens.",
    "3.1": "La concentration, dhāraṇā, consiste à fixer le mental sur un lieu ou un objet déterminé.",
    "3.2": "La méditation, dhyāna, est le courant continu et ininterrompu de la pensée vers cet objet.",
    "3.3": "Lorsque la conscience, devenue comme vide de sa propre forme, ne fait resplendir que le sens de l'objet, il y a samādhi.",
    "3.4": "Ces trois pratiques réunies sur un même objet constituent saṃyama.",
    "3.5": "De la maîtrise de saṃyama naît la lumière de la connaissance.",
    "3.6": "Cette pratique doit être appliquée progressivement, par étapes.",
    "3.7": "Ces trois membres sont plus intérieurs que ceux qui les précèdent.",
    "3.8": "Mais même ces trois-là demeurent extérieurs au samādhi sans semence.",
    "3.9": "Lorsque les impressions de dispersion s'effacent et que les impressions de maîtrise apparaissent, le mental qui demeure dans cet intervalle connaît la transformation appelée cessation.",
    "3.10": "Par la répétition de cette pratique, le courant de la conscience devient paisible et stable.",
    "3.11": "Lorsque la dispersion diminue et que la concentration en un seul point se manifeste, le citta connaît la transformation du samādhi.",
    "3.12": "La transformation vers l'unité se produit lorsque l'impression passée et l'impression présente sont semblables et que l'esprit demeure unifié.",
    "3.13": "Par ces transformations s'expliquent les changements de propriété, de caractère temporel et d'état dans les éléments et les facultés.",
    "3.14": "Le substrat est ce qui demeure sous-jacent aux états passé, présent ou encore à venir.",
    "3.15": "La diversité des successions est la cause de la diversité des transformations.",
    "3.16": "Par saṃyama sur les trois transformations, on obtient la connaissance du passé et de l'avenir.",
    "3.17": "Le mot, son objet et l'idée qu'on s'en fait étant ordinairement confondus, saṃyama sur leur distinction donne la connaissance des sons émis par tous les êtres.",
    "3.18": "Par la perception des impressions latentes, vient la connaissance des vies antérieures.",
    "3.19": "Par saṃyama sur les signes présents dans le mental d'autrui, vient la connaissance de ce mental.",
    "3.20": "Mais non celle du contenu de ses pensées, car celui-ci n'est pas l'objet de ce saṃyama.",
    "3.21": "Par saṃyama sur la forme du corps, et par la séparation de sa puissance de manifestation d'avec la faculté visuelle, le corps du yogin devient imperceptible.",
    "3.22": "Par le même principe s'expliquent aussi la disparition des sons prononcés et celle des autres manifestations sensibles.",
    "3.23": "Le karma est de deux sortes : celui dont le fruit mûrit rapidement et celui dont le fruit mûrit plus tard. Par saṃyama sur ces deux formes, ou par les signes précurseurs de la mort, le yogin connaît le moment où il quittera son corps.",
    "3.24": "Par saṃyama sur l'amitié, la compassion et les autres qualités, le yogin acquiert la force propre à chacune d'elles.",
    "3.25": "Par saṃyama sur la force de l'éléphant et d'autres êtres, le yogin acquiert leur force respective.",
    "3.26": "Par saṃyama sur la lumière intérieure, vient la connaissance du subtil, du caché et du lointain.",
    "3.27": "Par saṃyama sur le soleil vient la connaissance des mondes.",
    "3.28": "Par saṃyama sur la lune vient la connaissance de l'organisation des astres.",
    "3.29": "Par saṃyama sur l'étoile polaire vient la connaissance du mouvement des astres.",
    "3.30": "Par saṃyama sur le centre du nombril vient la connaissance de la constitution du corps.",
    "3.31": "Par saṃyama sur le creux de la gorge, la faim et la soif cessent.",
    "3.32": "Par saṃyama sur la nāḍī appelée kūrma, le corps acquiert une parfaite stabilité.",
    "3.33": "Par saṃyama sur la lumière au sommet de la tête, on perçoit les êtres accomplis.",
    "3.34": "Ou bien, par l'intuition illuminatrice, toute connaissance peut être atteinte.",
    "3.35": "Par saṃyama sur le cœur, vient la connaissance du mental.",
    "3.36": "L'expérience naît de la non-discrimination entre le puruṣa et le sattva, bien que leurs fins soient différentes. Par saṃyama sur ce qui existe pour soi-même, vient la connaissance du puruṣa.",
    "3.37": "De cette intuition naissent la connaissance illuminatrice et les perceptions extraordinaires : audition, toucher, vision, goût et odorat.",
    "3.38": "Ces perceptions sont des obstacles au samādhi, mais elles apparaissent comme des pouvoirs dans l'état ordinaire.",
    "3.39": "Lorsque la cause de l'asservissement du citta est relâchée et que le yogin connaît les voies de son activité, sa conscience peut pénétrer un autre corps.",
    "3.40": "Par la maîtrise du souffle ascendant, udāna, le yogin ne s'enfonce pas dans l'eau ou la boue, ne rencontre pas d'obstacle sur les épines et peut quitter son corps à volonté.",
    "3.41": "Par la maîtrise du souffle équilibrant, samāna, le yogin est entouré d'un rayonnement.",
    "3.42": "Par saṃyama sur le lien entre l'ouïe et l'espace, vient l'audition divine.",
    "3.43": "Par saṃyama sur le lien entre le corps et l'espace, et par la méditation sur la légèreté du coton, le yogin se déplace dans l'espace.",
    "3.44": "Par saṃyama sur le grand état désincarné, dans lequel les fluctuations du mental se manifestent hors du corps, le voile qui recouvre la lumière est détruit.",
    "3.45": "Par saṃyama sur les formes grossières et subtiles des éléments, sur leurs caractères essentiels, sur leur inhérence et sur leur fonction dans l'expérience, vient la maîtrise des éléments.",
    "3.46": "De cette maîtrise naissent la petitesse et les autres pouvoirs, la perfection du corps et l'invulnérabilité de ses qualités.",
    "3.47": "La perfection du corps comprend la beauté, la grâce, la force et la solidité adamantine.",
    "3.48": "Par saṃyama sur la nature objective des facultés, leur pouvoir de connaissance, le sentiment du moi, leur inhérence aux qualités et leur fonction dans l'expérience, vient la maîtrise des sens.",
    "3.49": "De cette maîtrise viennent la rapidité du mental, l'indépendance des facultés à l'égard du corps et la maîtrise de la nature.",
    "3.50": "Par saṃyama sur la distinction entre sattva et puruṣa viennent la souveraineté sur tous les états et la connaissance de tout.",
    "3.51": "Par le détachement même envers ces pouvoirs, la semence de l'attachement est détruite et vient l'isolement libérateur, kaivalya.",
    "3.52": "Le yogin ne doit ni se laisser séduire ni s'enorgueillir des invitations des êtres célestes, de peur qu'un nouvel attachement ne renaisse.",
    "3.53": "Par saṃyama sur un instant et sur la succession des instants vient le discernement.",
    "3.54": "Par ce discernement, on distingue même les choses semblables que leur espèce, leur caractère ou leur lieu ne permettent pas de différencier.",
    "3.55": "La connaissance née du discernement est libératrice, embrasse simultanément tous les objets et toutes leurs variations.",
    "3.56": "L'isolement libérateur, kaivalya, advient lorsque la pureté du sattva devient égale à celle du puruṣa.",
    "4.1": "Les pouvoirs peuvent naître de la naissance, des plantes ou préparations, des formules, de l'ascèse ou du samādhi.",
    "4.2": "La transformation en une autre forme d'existence s'accomplit par le déploiement de la nature.",
    "4.3": "Les actes ne sont pas la cause directe des transformations de la nature ; ils ne font qu'écarter les obstacles, comme le paysan ouvre une brèche dans une digue pour laisser couler l'eau.",
    "4.4": "Les mentalités créées procèdent uniquement du sentiment du moi, ahaṃkāra.",
    "4.5": "Bien que les activités des différentes mentalités créées soient diverses, une seule conscience originelle les gouverne.",
    "4.6": "Parmi ces mentalités, celle qui naît du samādhi est libre de toute réserve latente de désir.",
    "4.7": "Les actes du yogin ne sont ni blancs ni noirs ; ceux des autres sont de trois sortes : noirs, blancs ou mêlés.",
    "4.8": "De ces actes se manifestent seulement les tendances qui conviennent à chaque condition d'existence ; les autres demeurent en attente.",
    "4.9": "La continuité des impressions et des souvenirs assure la succession des tendances, même lorsque les naissances, les lieux et les temps diffèrent.",
    "4.10": "Le désir de bonheur étant éternel, les tendances et les désirs n'ont pas de commencement.",
    "4.11": "Les désirs sont maintenus ensemble par leur cause, leur effet, leur support et les objets auxquels ils s'attachent ; lorsque ceux-ci disparaissent, les désirs disparaissent également.",
    "4.12": "Le passé et l'avenir existent dans leur propre nature ; les qualités de la nature suivent des modalités différentes.",
    "4.13": "Ces modalités sont manifestées ou subtiles et sont constituées des trois guṇa.",
    "4.14": "L'unité d'une chose tient à l'unité de sa transformation.",
    "4.15": "Un même objet étant perçu différemment selon les esprits et leurs désirs, l'objet et le mental sont de natures distinctes.",
    "4.16": "Un objet n'est pas dépendant d'un seul mental ; sinon, que deviendrait-il lorsqu'il ne serait pas connu par celui-ci ?",
    "4.17": "Un objet est connu ou inconnu selon qu'il colore ou non le mental.",
    "4.18": "Les fluctuations du mental sont toujours connues, car le maître du mental, le puruṣa, est immuable.",
    "4.19": "Le mental ne peut être lumineux par lui-même, puisqu'il est lui-même un objet de connaissance.",
    "4.20": "Il ne peut connaître simultanément le connaissant et lui-même comme objet.",
    "4.21": "Si l'on supposait un second mental pour connaître le premier, on tomberait dans une régression sans fin et dans la confusion des souvenirs.",
    "4.22": "La conscience pure demeure immuable ; lorsque le mental prend sa forme, il semble devenir conscient.",
    "4.23": "Coloré à la fois par le voyant et par le visible, le mental peut connaître tous les objets.",
    "4.24": "Bien qu'il soit traversé par d'innombrables tendances, le mental agit pour un autre, le puruṣa, parce qu'il fonctionne en combinaison.",
    "4.25": "Pour celui qui discerne, la croyance selon laquelle le mental serait le Soi cesse.",
    "4.26": "Alors le mental se tourne vers le discernement et s'incline vers l'isolement libérateur.",
    "4.27": "D'autres pensées peuvent encore surgir à partir des impressions latentes et interrompre ce discernement.",
    "4.28": "Ces impressions se détruisent comme les afflictions déjà décrites.",
    "4.29": "Pour celui qui demeure sans attachement même envers la connaissance du discernement, vient le samādhi appelé nuage de vertu, dharma-megha-samādhi.",
    "4.30": "De là vient la cessation des afflictions et des actes karmiques.",
    "4.31": "Alors, toutes les impuretés et tous les voiles ayant disparu, la connaissance devient infinie ; ce qui reste à connaître paraît insignifiant.",
    "4.32": "Les transformations successives des guṇa prennent fin, car elles ont accompli leur dessein.",
    "4.33": "La succession est la série des changements correspondant aux instants, et que l'on reconnaît à leur terme.",
    "4.34": "L'isolement libérateur, kaivalya, est le retour des guṇa à leur origine lorsque leur fonction pour le puruṣa est achevée ; ou bien c'est l'établissement de la puissance de conscience dans sa propre nature."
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
        # Generate strict IAST from the Devanāgarī source, avoiding legacy
        # transliteration typos such as "uavāca" and doubled initial vowels.
        verse["iast"] = transliterate(
            verse["devanagari"], sanscript.DEVANAGARI, sanscript.IAST
        ).strip()
        french_map = pages.get(chapter, {})
        # Burnouf's 1861 edition omits the later-recension question sometimes numbered 13.1.
        lookup = number - 1 if chapter == 13 and 1 not in french_map else number
        verse["french"] = french_map.get(lookup, "")
        verse["french_source"] = "É.-L. Burnouf, 1861" if verse["french"] else ""
    missing = sum(1 for verse in verses if not verse.get("french"))
    if missing:
        print("Gita French passages still missing:", [v["reference"] for v in verses if not v.get("french")], flush=True)
    path.write_text(json.dumps(verses, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Bhagavad Gita: {len(verses)} entries; French translation missing on {missing} passages", flush=True)
    if missing > 80:
        print("Warning: the Burnouf extraction left more than 80 French passages unmatched; check chapter numbering and source HTML.", flush=True)

def main() -> None:
    enrich_gita()
    mandukya = fetch_upanishad("mandukya", 12)
    for entry in mandukya:
        entry["english"] = MANDUKYA_ENGLISH.get(entry["number"], "")
        entry["french"] = MANDUKYA_FRENCH.get(entry["number"], "")
        entry["french_source"] = "Traduction française originale Chidakasha, d’après le sanskrit."
        entry["english_source"] = "Original English rendering by Chidakasha, based on the Sanskrit text; compared with R. E. Hume (1921)."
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
