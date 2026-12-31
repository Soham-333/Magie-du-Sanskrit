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
import unicodedata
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
    # Keep .ws-noexport nodes: Wikisource uses some of them for editorial
    # section labels (including the Vallī headings needed by the Katha parser).
    for node in soup.select("sup, .reference, .mw-editsection"):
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
    # Wikisource headings are not consistently rendered as h2/h3/h4, so parse
    # the visible text stream and split strictly on the six vallī headings.
    # Preserve inline spans (Wikisource splits accented names across spans), while
    # inserting spaces only at block boundaries before extracting the plain text.
    for block in root.find_all(["p", "div", "h2", "h3", "h4", "h5", "h6", "li"]):
        block.insert_before(" ")
        block.insert_after(" ")
    text = re.sub(r"\s+", " ", root.get_text("", strip=False).strip())
    # Keep Max Muller's scholarly diacritics; removing combining marks silently
    # turns names into unaccented and misleading forms.
    text = unicodedata.normalize("NFC", text)
    heading_pattern = re.compile(r"\b(first|second|third|fourth|fifth|sixth)\s+vall[iîī]\b", re.I)
    headings = list(heading_pattern.finditer(text))
    print(f"Max Müller source text length: {len(text)}; preview: {text[:500]}", flush=True)
    print(f"Max Müller Vallī headings: {[m.group(0) for m in headings]}", flush=True)
    ordinal = {
        "first": 1, "second": 2, "third": 3,
        "fourth": 4, "fifth": 5, "sixth": 6,
    }
    result: dict[tuple[int, int], str] = {}
    verse_pattern = re.compile(r"(?<![A-Za-z0-9])(\d{1,2})\.\s*(?=[A-Z\"'(\[])")
    counts = {}
    for ix, heading in enumerate(headings):
        word = heading.group(1).lower()
        valli = ordinal[word]
        end = headings[ix + 1].start() if ix + 1 < len(headings) else len(text)
        section = text[heading.end():end]
        matches = list(verse_pattern.finditer(section))
        passages: dict[int, str] = {}
        for j, match in enumerate(matches):
            number = int(match.group(1))
            if number < 1 or number > 40:
                continue
            stop = matches[j + 1].start() if j + 1 < len(matches) else len(section)
            passage = section[match.end():stop]
            # Wikisource appends translator's explanatory prose, cross-references,
            # and footnote blocks to the verse text. Keep the translated mantra
            # itself: remove footnote tails, parenthetical editorial glosses,
            # and superscript reference markers before storing it.
            passage = re.split(r"\s*[↑†‡]\s*", passage, maxsplit=1)[0]
            passage = re.sub(r"\([^)]*\)", "", passage)
            passage = re.sub(r"\[[^\]]*\]", "", passage)
            passage = re.sub(r"\s+", " ", passage).strip(" \t\r\n:;—–-")
            passage = passage.replace("\u200b", "").replace("\ufeff", "")
            passage = re.sub(r"\s+(?:FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH)\s+ADHY[AÂ]YA\.?\s*$", "", passage, flags=re.I)
            # Use the Sanskrit-source spelling for the protagonist consistently.
            passage = re.sub(r"\bNakiketas\b", "Naciketas", passage)
            passage = re.sub(r"\s+([,.;:!?])", r"\1", passage)
            if passage and len(passage) < 1800:
                passages[number] = passage
        # Max Müller numbers the final three passages of the third vallī as 18–20;
        # the Sanskrit source numbers these same passages as 15–17.
        if valli == 3:
            for old, new in ((18, 15), (19, 16), (20, 17)):
                if old in passages:
                    passages[new] = passages.pop(old)
        counts[valli] = len(passages)
        for number, passage in passages.items():
            result[(valli, number)] = passage

    expected = {1: 29, 2: 25, 3: 17, 4: 15, 5: 15, 6: 18}
    print(f"Max Müller Katha English sections: {counts}", flush=True)
    missing = [
        f"{valli}.{number}"
        for valli, count in expected.items()
        for number in range(1, count + 1)
        if (valli, number) not in result
    ]
    if missing:
        raise RuntimeError(f"Max Müller Katha English extraction incomplete: {missing}")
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

KATHA_ENGLISH_EXCEPTIONS = {
    "2.3.19": "May we be protected together. May we be nourished together. May we work together with great energy. May our study be luminous and free from hostility. Om, peace, peace, peace."
}

KATHA_FRENCH = {
    "1.1.1": "Vājaśravas, désireux d'obtenir les fruits du sacrifice, donna tous ses biens. Il avait un fils nommé Naciketas.",
    "1.1.2": "Alors que les dons destinés aux prêtres étaient emmenés, la foi entra dans le cœur de Naciketas, encore enfant, et il se mit à réfléchir.",
    "1.1.3": "Ces vaches ont bu leur eau, mangé leur herbe, donné leur lait et sont désormais stériles : sans joie, assurément, sont les mondes où va celui qui offre de telles vaches.",
    "1.1.4": "Il dit à son père : « Père, à qui me donneras-tu ? » Il le répéta une deuxième puis une troisième fois. Le père répondit : « Je te donne à la Mort. »",
    "1.1.5": "Le fils pensa : « Je vais le premier parmi beaucoup qui doivent mourir ; je vais au milieu de beaucoup qui meurent. Quelle tâche Yama aura-t-il aujourd'hui à accomplir à mon égard ? »",
    "1.1.6": "Regarde ce qui advint à ceux qui nous précédèrent et ce qui adviendra à ceux qui viendront ensuite. Le mortel mûrit comme le grain ; comme le grain, il renaît.",
    "1.1.7": "Un brahmane qui entre dans une maison en hôte est semblable au feu Vaiśvānara. On apaise ce feu par une offrande : apporte de l'eau, ô Vaivasvata !",
    "1.1.8": "L'homme de peu de discernement qui laisse un brahmane séjourner chez lui sans nourriture perd ses espérances, ses attentes, ses mérites, ses bonnes œuvres, ses fils et ses troupeaux.",
    "1.1.9": "Yama revint et dit : « Ô brahmane, hôte vénérable, tu es demeuré trois nuits chez moi sans manger. En réparation, choisis trois faveurs. Que le bien soit avec toi et avec moi. »",
    "1.1.10": "Naciketas dit : « Ô Mort, que mon père Gautama retrouve la paix, qu'il soit bienveillant et libéré de sa colère envers moi ; qu'il me reconnaisse et m'accueille lorsque tu m'auras renvoyé. Telle est ma première faveur. »",
    "1.1.11": "Yama répondit : « Par ma grâce, ton père Auddālaki Āruṇi te reconnaîtra et t'accueillera comme auparavant. Après t'avoir vu revenu de la gueule de la Mort, il dormira paisiblement et sa colère aura disparu. »",
    "1.1.12": "Naciketas dit : « Dans le monde céleste, aucune peur n'existe. Tu n'y es pas, ô Mort, et nul ne craint la vieillesse. Ayant dépassé la faim, la soif et la douleur, les êtres se réjouissent dans le monde céleste. »",
    "1.1.13": "« Tu connais, ô Mort, le feu sacrificiel qui conduit au ciel. Enseigne-le-moi, car j'ai foi en toi. Ceux qui atteignent le monde céleste participent à l'immortalité : telle est ma deuxième faveur. »",
    "1.1.14": "Yama dit : « Je vais te révéler ce feu céleste ; apprends-le de moi. Il est le moyen d'atteindre les mondes infinis et leur fondement assuré. Sache qu'il demeure caché dans le lieu secret. »",
    "1.1.15": "Yama lui enseigna le feu, origine des mondes, ainsi que les briques requises pour l'autel, leur nombre et leur disposition. Naciketas répéta fidèlement l'enseignement ; la Mort, satisfaite, reprit la parole.",
    "1.1.16": "Yama, réjoui, lui accorda une faveur supplémentaire : « Ce feu sacrificiel portera désormais ton nom. Reçois aussi cette guirlande aux couleurs multiples. »",
    "1.1.17": "Celui qui accomplit trois fois le rite du feu de Naciketas, uni à la triade et aux trois devoirs, dépasse la naissance et la mort. Connaissant ce feu divin, né de Brahman, il atteint la paix éternelle.",
    "1.1.18": "Celui qui connaît les trois feux de Naciketas et accomplit le sacrifice selon cette connaissance rejette les liens de la mort et, libéré de la douleur, se réjouit dans le monde céleste.",
    "1.1.19": "« Voilà, Naciketas, le feu qui conduit au ciel et que tu as choisi comme deuxième faveur. Les hommes le nommeront d'après toi. Choisis maintenant ta troisième faveur. »",
    "1.1.20": "Naciketas dit : « Lorsqu'un homme meurt, un doute subsiste : les uns affirment qu'il demeure, les autres qu'il n'est plus. Instruit par toi, je voudrais connaître la vérité. C'est ma troisième faveur. »",
    "1.1.21": "La Mort répondit : « Même les dieux ont jadis douté à ce sujet. La vérité est subtile et difficile à saisir. Choisis une autre faveur, Naciketas ; ne me demande pas de répondre à celle-ci. »",
    "1.1.22": "Naciketas dit : « Si même les dieux ont douté et si tu déclares toi-même cette connaissance difficile, nul autre maître ne saurait m'instruire comme toi. Aucune faveur ne peut égaler celle-ci. »",
    "1.1.23": "Yama dit : « Choisis des fils et des petits-fils qui vivront cent ans, des troupeaux, des éléphants, de l'or et des chevaux. Choisis de vastes domaines et vis autant d'années que tu le souhaites. »",
    "1.1.24": "« Demande richesse et longue vie. Deviens puissant sur la vaste terre, Naciketas ; je ferai de toi le jouisseur de tous les désirs. »",
    "1.1.25": "« Demande tous les plaisirs difficiles à obtenir parmi les mortels. Voici de belles jeunes femmes, leurs chars et leurs instruments de musique : qu'elles te servent. Mais ne m'interroge plus sur la mort. »",
    "1.1.26": "Naciketas répondit : « Ces plaisirs durent jusqu'au lendemain, ô Mort, et épuisent la vigueur des sens. Même une vie entière est brève. Garde pour toi les chars, les danses et les chants. »",
    "1.1.27": "« La richesse ne rend aucun homme satisfait. Posséderons-nous des richesses après t'avoir vu ? Vivrons-nous aussi longtemps que tu règnes ? Je ne choisis que la faveur que je t'ai demandée. »",
    "1.1.28": "« Quel mortel, sachant qu'il vieillit ici-bas et ayant approché les immortels qui ne vieillissent pas, pourrait encore se réjouir d'une longue vie après avoir considéré les plaisirs de la beauté et de l'amour ? »",
    "1.1.29": "« Dis-moi donc, ô Mort, ce qu'il en est de cette grande destinée au-delà de la mort, objet de doute. Naciketas ne choisit aucune autre faveur que la connaissance de ce mystère. »",
    "1.2.1": "Yama dit : « Le Bien est autre que l'Agréable. Leurs buts diffèrent et tous deux enchaînent l'homme. Celui qui choisit le Bien avance vers sa véritable fin ; celui qui choisit l'Agréable la manque. »",
    "1.2.2": "« Le Bien et l'Agréable se présentent à l'homme. Le sage les examine et les distingue ; il préfère le Bien à l'Agréable. Le sot choisit l'Agréable, poussé par l'avidité et le désir de jouissance. »",
    "1.2.3": "« Naciketas, après avoir considéré tous les plaisirs, réels ou seulement séduisants, tu les as rejetés. Tu n'as pas pris le chemin de la richesse où tant d'hommes se perdent. »",
    "1.2.4": "« L'ignorance et la connaissance conduisent à des fins opposées. Je te tiens, Naciketas, pour un chercheur de connaissance : les plaisirs eux-mêmes ne t'ont pas détourné. »",
    "1.2.5": "« Les insensés demeurent dans l'obscurité, se croyant sages et savants. Ils errent, trébuchant sans cesse, comme des aveugles conduits par des aveugles. »",
    "1.2.6": "« L'au-delà ne se révèle jamais à l'enfant insouciant, abusé par l'illusion de la richesse. Il pense : “Ce monde seul existe ; il n'y en a pas d'autre”, et retombe maintes fois sous mon pouvoir. »",
    "1.2.7": "« Beaucoup ne peuvent même pas entendre parler du Soi ; beaucoup, même après l'avoir entendu, ne le comprennent pas. Merveilleux est celui qui peut l'enseigner ; merveilleux celui qui le comprend lorsqu'un maître compétent l'enseigne. »",
    "1.2.8": "« Le Soi n'est pas aisément connu lorsqu'il est enseigné par un maître inférieur, même après de nombreuses réflexions. Il faut qu'un autre l'enseigne : il est plus subtil que le plus subtil. »",
    "1.2.9": "« Cette connaissance ne s'obtient pas par le seul raisonnement. Enseignée par un maître qui la connaît, elle devient claire. Tu l'as reçue, Naciketas ; puissions-nous trouver toujours des chercheurs de ta trempe. »",
    "1.2.10": "Naciketas dit : « Je sais que les trésors sont éphémères, car l'éternel ne s'obtient pas par ce qui ne l'est pas. J'ai accompli le feu de Naciketas au moyen de choses passagères, puis j'ai reçu de toi ce qui ne passe pas. »",
    "1.2.11": "Yama dit : « Tu as vu les accomplissements des désirs, le fondement du monde, les récompenses infinies des bonnes actions et les demeures célestes ; pourtant, sage et résolu, tu as tout rejeté. »",
    "1.2.12": "« Le sage qui, par la méditation du Soi, reconnaît l'Ancien, difficile à voir, caché dans les profondeurs du cœur, divin et intérieur, laisse loin derrière lui la joie comme la douleur. »",
    "1.2.13": "« Le mortel qui a entendu cet enseignement et l'a pleinement compris, qui a discerné l'Être subtil au-delà des qualités, se réjouit d'avoir atteint ce qui est digne de joie. La demeure du Brahman lui est ouverte, Naciketas. »",
    "1.2.14": "Naciketas dit : « Ce que tu vois comme n'étant ni ceci ni cela, ni cause ni effet, ni passé ni avenir, révèle-le-moi. »",
    "1.2.15": "Yama dit : « Cette parole que proclament tous les Veda, vers laquelle tendent toutes les austérités et que recherchent ceux qui vivent dans la discipline sacrée, je vais te la dire brièvement : c'est Om. »",
    "1.2.16": "« Cette syllabe impérissable est Brahman ; elle est aussi le Suprême. Celui qui connaît cette syllabe obtient tout ce qu'il désire. »",
    "1.2.17": "« Cette syllabe est le meilleur support, le support suprême. Celui qui la connaît est honoré dans le monde de Brahmā. »",
    "1.2.18": "« Le Soi connaissant ne naît pas et ne meurt pas. Il ne provient de rien et rien ne provient de lui. Il est ancien, non-né, éternel et immuable ; le corps peut être tué, lui ne l'est pas. »",
    "1.2.19": "« Si le meurtrier pense tuer, ou si le tué pense être tué, tous deux ne connaissent pas la vérité. Le Soi ne tue pas et n'est pas tué. »",
    "1.2.20": "« Le Soi, plus petit que le plus petit et plus grand que le plus grand, est caché dans le cœur de chaque être. Celui qui est sans désir et sans chagrin contemple sa grandeur par la grâce du Créateur. »",
    "1.2.21": "« Assis, il voyage au loin ; couché, il va partout. Qui, sinon moi, peut connaître ce Dieu qui se réjouit et ne se réjouit pas ? »",
    "1.2.22": "« Le sage qui connaît le Soi sans corps au milieu des corps, immuable au milieu des choses changeantes, vaste et omniprésent, ne connaît plus la souffrance. »",
    "1.2.23": "« Ce Soi ne s'obtient ni par l'étude des Veda, ni par l'intelligence, ni par beaucoup d'érudition. Il se révèle à celui qu'il choisit ; le Soi se donne à lui comme sien. »",
    "1.2.24": "« Celui qui n'a pas abandonné le mal, qui n'est ni paisible ni maître de lui-même, ou dont le mental n'est pas apaisé, ne peut atteindre le Soi, même par la connaissance. »",
    "1.2.25": "« Qui donc connaît Celui pour qui les brahmanes et les kṣatriya ne sont que nourriture, et pour qui la mort elle-même est un condiment ? »",
    "1.3.1": "Deux êtres boivent les fruits de leurs actes dans le monde, entrés dans la caverne du cœur et établis au lieu suprême. Ceux qui connaissent Brahman les appellent ombre et lumière ; ainsi parlent aussi les sacrificateurs du rite des trois feux de Naciketas.",
    "1.3.2": "Puissions-nous maîtriser le feu de Naciketas, pont pour ceux qui accomplissent le sacrifice, et aussi le Brahman suprême, impérissable, pour ceux qui désirent traverser jusqu'à la rive sans peur.",
    "1.3.3": "Sache que le Soi est le maître du char, que le corps est le char, que l'intellect est le cocher et que le mental en tient les rênes.",
    "1.3.4": "Les sens sont les chevaux, les objets des sens leurs chemins. Lorsque le Soi est uni au corps, aux sens et au mental, les sages l'appellent celui qui jouit de l'expérience.",
    "1.3.5": "Celui qui manque de discernement et dont le mental n'est pas maîtrisé voit ses sens devenir indociles, comme de mauvais chevaux sous un cocher.",
    "1.3.6": "Celui qui possède le discernement et dont le mental est toujours maîtrisé tient ses sens sous contrôle, comme un cocher conduit de bons chevaux.",
    "1.3.7": "Celui qui manque de discernement, qui est inattentif et impur, n'atteint jamais cette demeure ; il retourne au cycle des naissances.",
    "1.3.8": "Mais celui qui possède le discernement, demeure attentif et pur, atteint cette demeure d'où il ne renaît plus.",
    "1.3.9": "Celui dont l'intellect est le cocher et qui tient fermement les rênes du mental parvient au terme du chemin, la demeure suprême de Viṣṇu.",
    "1.3.10": "Au-delà des sens se trouvent les objets ; au-delà des objets, le mental ; au-delà du mental, l'intellect ; au-delà de l'intellect, le Grand Soi.",
    "1.3.11": "Au-delà du Grand se trouve le Non-manifesté ; au-delà du Non-manifesté, le Puruṣa. Au-delà du Puruṣa, il n'y a rien : c'est le terme, le but suprême.",
    "1.3.12": "Ce Soi est caché dans tous les êtres et ne se manifeste pas. Les voyants subtils le perçoivent grâce à un intellect aigu et subtil.",
    "1.3.13": "Le sage doit retenir la parole et le mental, les ramener dans l'intellect ; il doit ensuite ramener l'intellect dans le Grand Soi, puis le Grand dans le Soi paisible.",
    "1.3.14": "Levez-vous, éveillez-vous ! Approchez les meilleurs maîtres et comprenez. Le chemin est difficile à parcourir, aussi tranchant que le fil d'un rasoir : ainsi disent les sages.",
    "1.3.15": "Celui qui discerne l'Être sans son, sans toucher, sans forme, impérissable, sans goût, éternel et sans odeur, sans commencement ni fin, au-delà du Grand et immuable, échappe à la gueule de la Mort.",
    "1.3.16": "Celui qui récite ou écoute le récit ancien de Naciketas, enseigné par la Mort, est honoré dans le monde de Brahman.",
    "1.3.17": "Celui qui fait entendre ce mystère suprême dans une assemblée consacrée à Brahman, ou avec recueillement au moment du śrāddha, obtient un fruit infini.",
    "2.1.1": "Le Soi incréé a percé les ouvertures des sens vers l'extérieur ; c'est pourquoi l'homme regarde dehors et non en lui-même. Un sage, désirant l'immortalité, détourna son regard et contempla le Soi intérieur.",
    "2.1.2": "Les enfants courent après les plaisirs extérieurs et tombent dans le piège de la mort largement tendu. Les sages, connaissant l'immortalité, ne cherchent pas de permanence parmi les choses qui ne durent pas.",
    "2.1.3": "Ce par quoi nous connaissons la forme, le goût, l'odeur, les sons et les contacts, c'est aussi par cela que nous connaissons ce qui est au-delà. C'est cela que tu as demandé.",
    "2.1.4": "Le sage qui sait que le grand Soi omniprésent est ce par quoi il perçoit tous les objets, dans le sommeil comme dans la veille, ne s'afflige plus.",
    "2.1.5": "Celui qui connaît comme son propre Soi cet être vivant qui goûte les objets, toujours proche, maître du passé et de l'avenir, ne craint plus rien. C'est cela.",
    "2.1.6": "Celui qui connaît l'être né le premier de l'ardeur créatrice, avant les eaux, qui est entré dans le cœur et y demeure, né des éléments : c'est cela.",
    "2.1.7": "Celui qui connaît aussi Aditi, unie à toutes les divinités, qui se lève avec le souffle vital, entre dans le cœur et y demeure, née des éléments : c'est cela.",
    "2.1.8": "Agni, qui voit tout, est caché dans les deux bâtons à feu, protégé comme un enfant par sa mère. Chaque jour, au réveil, les hommes l'honorent par leurs offrandes. C'est cela.",
    "2.1.9": "Là où le soleil se lève et là où il se couche, tous les dieux sont contenus ; nul ne dépasse ce principe. C'est cela.",
    "2.1.10": "Ce qui est ici est aussi là-bas ; ce qui est là-bas est aussi ici. Celui qui voit une différence entre les deux va de mort en mort.",
    "2.1.11": "C'est par le mental que ce Brahman doit être atteint ; alors aucune différence ne subsiste. Celui qui voit une différence ici va de mort en mort.",
    "2.1.12": "Le Puruṣa, de la taille d'un pouce, demeure au centre du Soi, maître du passé et de l'avenir ; celui qui le connaît ne craint plus rien. C'est cela.",
    "2.1.13": "Ce Puruṣa, de la taille d'un pouce, est semblable à une lumière sans fumée ; maître du passé et de l'avenir, il est le même aujourd'hui et demain. C'est cela.",
    "2.1.14": "Comme l'eau de pluie tombant sur une crête de montagne ruisselle de tous côtés sur les rochers, ainsi celui qui voit des différences entre les qualités se disperse en les poursuivant.",
    "2.1.15": "Comme l'eau pure versée dans l'eau pure demeure une seule eau, ainsi le Soi du sage qui connaît devient un avec la pureté.",
    "2.2.1": "Il existe une cité aux onze portes, appartenant au Non-né, dont la pensée est toujours droite. Celui qui l'approche ne connaît plus le chagrin ; libéré des liens de l'ignorance, il devient libre. C'est cela.",
    "2.2.2": "Il est le cygne dans le ciel lumineux, le souffle dans l'espace, le feu sur l'autel, l'hôte dans la jarre rituelle ; il demeure parmi les hommes et les dieux, dans le rite et dans le ciel. Il naît dans les eaux, sur la terre et dans les montagnes. Il est le Vrai, le Grand.",
    "2.2.3": "C'est lui qui fait monter le souffle et qui fait descendre le souffle. Toutes les facultés le servent, ce digne d'adoration qui siège au centre.",
    "2.2.4": "Lorsque cet être incarné, qui demeure dans le corps, en est séparé et libéré, que reste-t-il alors ? C'est cela.",
    "2.2.5": "Aucun mortel ne vit par le seul souffle ascendant ni par le souffle descendant. Nous vivons par un autre principe dans lequel ces deux souffles reposent.",
    "2.2.6": "Alors, ô Gautama, je vais t'enseigner ce mystère, le Brahman ancien, ainsi que ce qui advient au Soi après la mort.",
    "2.2.7": "Certains entrent dans une matrice pour recevoir un corps ; d'autres entrent dans des formes sans vie, selon leurs actes et leur connaissance.",
    "2.2.8": "Ce Puruṣa suprême, éveillé en nous lorsque nous dormons et façonnant l'un après l'autre de merveilleux objets, est la lumière, il est Brahman, l'immortel. Tous les mondes sont contenus en lui ; nul ne le dépasse. C'est cela.",
    "2.2.9": "Comme le feu unique, entré dans le monde, prend des formes différentes selon ce qu'il consume, le Soi unique présent en tous les êtres semble différent selon les formes qu'il pénètre ; pourtant il demeure aussi au-delà d'elles.",
    "2.2.10": "Comme l'air unique, entré dans le monde, prend des formes différentes selon les lieux qu'il pénètre, le Soi unique en tous les êtres semble différent selon ce qu'il habite ; pourtant il demeure aussi au-delà.",
    "2.2.11": "Comme le soleil, œil du monde, n'est pas souillé par les impuretés extérieures qu'il éclaire, le Soi unique en tous les êtres n'est jamais souillé par la souffrance du monde ; il demeure au-delà.",
    "2.2.12": "Il est l'unique souverain, le Soi intérieur de tous les êtres, qui rend multiple l'unique forme. Aux sages qui le perçoivent en eux appartient la félicité éternelle, non aux autres.",
    "2.2.13": "Il est l'unique penseur éternel, qui accomplit les désirs de nombreux êtres. Aux sages qui le reconnaissent en eux appartient la paix éternelle, non aux autres.",
    "2.2.14": "Les sages perçoivent cette félicité suprême, indescriptible, et disent : « C'est cela. » Comment la comprendre ? Possède-t-elle sa propre lumière ou reflète-t-elle une autre lumière ?",
    "2.2.15": "Le soleil n'y brille pas, ni la lune, ni les étoiles, ni les éclairs, encore moins ce feu. Lorsqu'il brille, tout brille après lui ; par sa lumière, tout cet univers est illuminé.",
    "2.3.1": "Il existe un arbre ancien dont les racines croissent vers le haut et les branches vers le bas. C'est lui que l'on appelle la lumière, Brahman, l'immortel. Tous les mondes sont contenus en lui ; nul ne le dépasse. C'est cela.",
    "2.3.2": "Tout cet univers, issu de lui, tremble dans son souffle. Ce Brahman est une grande puissance redoutable, semblable à une épée levée. Ceux qui le connaissent deviennent immortels.",
    "2.3.3": "Par crainte de Brahman, le feu brûle ; par crainte, le soleil brille ; Indra, Vāyu et la Mort elle-même courent, comme par crainte.",
    "2.3.4": "Si l'homme ne parvient pas à le connaître avant que son corps ne se défasse, il doit reprendre un corps dans les mondes de la création.",
    "2.3.5": "On peut le voir clairement dans le corps comme dans un miroir ; dans le monde des ancêtres, comme dans un rêve ; chez les Gandharva, comme dans l'eau ; dans le monde de Brahmā, comme dans la lumière et l'ombre.",
    "2.3.6": "Ayant compris que les sens sont distincts du Soi et que leur apparition et leur disparition leur appartiennent, le sage ne s'afflige plus.",
    "2.3.7": "Au-delà des sens se trouve le mental ; au-delà du mental, l'être suprême ; au-delà de cet être, le Grand Soi ; au-delà du Grand, le Non-manifesté suprême.",
    "2.3.8": "Au-delà du Non-manifesté se trouve le Puruṣa, omniprésent et entièrement imperceptible. Toute créature qui le connaît est libérée et atteint l'immortalité.",
    "2.3.9": "Sa forme ne peut être vue : nul ne le contemple avec l'œil. Le cœur, la sagesse et le mental le rendent présent. Ceux qui le connaissent deviennent immortels.",
    "2.3.10": "Lorsque les cinq facultés de connaissance demeurent immobiles avec le mental, et que l'intellect lui-même ne bouge plus, cet état est appelé l'état suprême.",
    "2.3.11": "Cette maîtrise ferme des sens est appelée yoga. Il faut alors rester vigilant, car le yoga peut apparaître et disparaître.",
    "2.3.12": "Le Soi ne peut être atteint par la parole, le mental ou l'œil. Comment pourrait-on le saisir, sinon en reconnaissant : « Il est » ?",
    "2.3.13": "On doit le reconnaître par l'affirmation « Il est » et par la reconnaissance de la réalité du visible comme de l'invisible. Une fois ainsi reconnu, son être véritable se révèle.",
    "2.3.14": "Lorsque tous les désirs qui demeurent dans le cœur sont dissipés, le mortel devient immortel et atteint Brahman.",
    "2.3.15": "Lorsque tous les nœuds du cœur sont tranchés ici-bas, le mortel devient immortel : tel est l'enseignement.",
    "2.3.16": "Il existe cent et une artères du cœur. L'une monte jusqu'au sommet de la tête ; par elle, celui qui s'élève atteint l'immortel. Les autres conduisent vers différentes destinées.",
    "2.3.17": "Le Puruṣa, de la taille d'un pouce, le Soi intérieur, demeure toujours au cœur des hommes. Qu'on l'extraie du corps avec fermeté, comme on tire la moelle d'un roseau. Qu'on le connaisse comme lumineux et immortel.",
    "2.3.18": "Ayant reçu de la Mort cette connaissance et l'enseignement complet du yoga, Naciketas fut libéré du désir et de la mort, et atteignit Brahman. Il en sera de même pour quiconque connaît ainsi le Soi.",
    "2.3.19": "Qu’il nous protège ensemble. Qu’il nous nourrisse ensemble. Puissions-nous accomplir ensemble de grandes choses. Que notre étude soit lumineuse et que nous ne nous querellions jamais. Om, paix, paix, paix."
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

GITA_FRENCH_EXCEPTIONS = {
    "3.6": "Celui qui réfrène les organes d'action tout en laissant son mental se fixer sur les objets des sens est un être égaré ; il est appelé hypocrite.",
    "12.16": "Celui qui n'attend rien, qui est pur et habile, impartial, libre de trouble et qui renonce à toute entreprise intéressée, ce dévot m'est cher.",
    "13.35": "Ceux qui, par l'œil de la connaissance, discernent ainsi la différence entre le champ et le connaisseur du champ, et comprennent la libération des êtres hors de la nature matérielle, atteignent le Suprême.",
    "17.23": "Om Tat Sat est considéré comme la triple désignation de Brahman. Par elle furent autrefois institués les brahmanes, les Veda et les sacrifices."
}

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
        burnouf = french_map.get(lookup, "")
        verse["french"] = burnouf or GITA_FRENCH_EXCEPTIONS.get(verse["reference"], "")
        if burnouf:
            verse["french_source"] = "É.-L. Burnouf, 1861"
        elif verse["reference"] in GITA_FRENCH_EXCEPTIONS:
            verse["french_source"] = "Traduction française originale Chidakasha, d’après le sanskrit."
        else:
            verse["french_source"] = ""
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
    missing_mandukya = [e["reference"] for e in mandukya if not e["english"] or not e["french"]]
    if len(mandukya) != 12 or missing_mandukya:
        raise RuntimeError(f"Māṇḍūkya corpus incomplete: {missing_mandukya}")
    write_json("mandukya_upanishad.json", mandukya)

    katha = fetch_upanishad("katha", 120)
    katha_en = fetch_muller_katha()
    for entry in katha:
        global_valli = (entry["group"] - 1) * 3 + entry["subgroup"]
        key = f"{entry['group']}.{entry['subgroup']}.{entry['number']}"
        entry["english"] = KATHA_ENGLISH_EXCEPTIONS.get(key, katha_en.get((global_valli, entry["number"]), ""))
        entry["french"] = KATHA_FRENCH.get(key, "")
        entry["french_source"] = "Traduction française originale Chidakasha, d’après le sanskrit." if entry["french"] else ""
    if len(katha) != 120:
        raise RuntimeError("Kaṭha source count is not 120")
    missing_katha_fr = [e["reference"] for e in katha if not e["french"]]
    missing_katha_en = [e["reference"] for e in katha if not e["english"]]
    print(f"Kaṭha translations: French missing {len(missing_katha_fr)} {missing_katha_fr}; English missing {len(missing_katha_en)} {missing_katha_en}", flush=True)
    if missing_katha_fr or missing_katha_en:
        raise RuntimeError("Kaṭha corpus is not fully bilingual; see missing references above.")
    write_json("katha_upanishad.json", katha)

    yoga = build_yoga_sutras()
    missing_yoga = [e["reference"] for e in yoga if not e["english"] or not e["french"] or not e["devanagari"] or not e["iast"]]
    if len(yoga) != 196 or missing_yoga:
        raise RuntimeError(f"Yoga Sūtra corpus incomplete: {missing_yoga}")
    write_json("yoga_sutras.json", yoga)

    # Reuse the GPL-3 licenses of the two source corpora and record every edition.
    (ASSETS / "GPL-3.0-upanishads.txt").write_bytes(get_bytes("https://raw.githubusercontent.com/vedicscriptures/upanishads/main/LICENSE"))
    (ASSETS / "GPL-3.0-yoga-source.txt").write_bytes(get_bytes("https://raw.githubusercontent.com/rajesh-krishnan/pys/master/LICENSE"))
    print("Scripture corpus generation completed.")

if __name__ == "__main__":
    main()
