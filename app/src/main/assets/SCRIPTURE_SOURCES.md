# CHIDAKASHA — Sources du corpus de textes sacrés

Les corpus sont générés hors ligne pendant la compilation et embarqués dans l'APK. Chaque passage conserve sa référence de chapitre / vallī / pāda.

## Bhagavad Gītā

- Sanskrit (devanāgarī) : dépôt `gita/gita`, fichier `data/verse.json` — 701 entrées.
- IAST : recalculé à partir du texte devanāgarī avec `indic-transliteration` (mode IAST), pour éviter des erreurs présentes dans certaines translittérations héritées de la source.
- Anglais : traduction attribuée à Śrī Purohit Swami, fournie dans `gita/gita/data/translation.json`.
- Français : édition d'Émile-Louis Burnouf (1861), domaine public ; quatre passages non alignés par le découpage de cette édition utilisent une traduction originale Chidakasha fondée sur le sanskrit.
- Licence du jeu de données : Unlicense, conservée dans le dépôt source.

**Variante de recension :** le jeu de données comprend 701 entrées et conserve le passage 13.1. Certaines éditions présentent 700 versets et ne numérotent pas ce passage séparément. L'application signale cette différence au lecteur.

## Māṇḍūkya Upaniṣad

- Sanskrit et IAST : dépôt `vedicscriptures/upanishads`, 12 mantras.
- Français et anglais : traductions originales Chidakasha établies à partir du sanskrit ; la formulation anglaise a été comparée à la traduction de Robert Ernest Hume (1921).
- Licence de la source numérique : GPL-3.0 ; fichier de licence inclus dans les ressources de l'application.

## Kaṭha Upaniṣad

- Sanskrit et IAST : dépôt `vedicscriptures/upanishads`, 120 entrées.
- Anglais : traduction de F. Max Müller, *The Sacred Books of the East*, volume XV (1884), domaine public.
- Français : traduction originale Chidakasha établie à partir du sanskrit.
- Le corpus compte 119 mantras principaux et une invocation de paix finale numérotée 2.3.19. La numérotation de la troisième vallī diffère de celle de l'édition de Max Müller ; la correspondance est explicitement remappée.
- Licence de la source numérique : GPL-3.0 ; fichier de licence inclus dans les ressources de l'application.

## Yoga Sūtra de Patañjali

- Texte de travail ITRANS : dépôt `rajesh-krishnan/pys`, quatre pāda, 196 sūtra dans cette édition.
- Devanāgarī et IAST : produits par conversion du texte ITRANS avec `indic-transliteration`.
- Anglais : traduction attribuée à Swami Vivekananda, *Rāja Yoga* (1896), domaine public.
- Français : traduction originale Chidakasha établie à partir des sūtra sanskrits.
- Licence de la source numérique : GPL-3.0 ; fichier de licence inclus dans les ressources de l'application.

## Présentation et état éditorial

Dans l'application, chaque passage est présenté dans cet ordre : devanāgarī, IAST, puis traduction française ou anglaise selon le choix général de langue.

Les traductions originales Chidakasha sont des traductions de travail établies pour l'application ; elles ne sont pas présentées comme une édition critique ou une traduction académique révisée par un comité. Les divergences de recension et les références d'édition doivent être conservées lors des corrections futures.

## Sources principales

- https://github.com/gita/gita
- https://github.com/vedicscriptures/upanishads
- https://github.com/rajesh-krishnan/pys
- https://fr.wikisource.org/wiki/La_Bhagavad-G%C3%AEt%C3%A2,_ou_le_Chant_du_Bienheureux
- https://en.wikisource.org/wiki/Sacred_Books_of_the_East/Volume_15/Katha-upanishad
- https://www.unitiveknowledge.org/library/texts/mandukya-hume/mandukya
