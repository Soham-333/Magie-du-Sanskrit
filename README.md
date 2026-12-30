# Magie du sanskrit — prototype Android

Application Android native en Kotlin et Jetpack Compose. Première version expérimentale destinée à être installée sur téléphone et améliorée avec des retours d'usage.

## Déjà présent dans le prototype
- Interface française / anglaise.
- Exploration des voyelles et consonnes devanāgarī.
- Atelier de tracé au doigt avec modes filigrane, pointillés, libre et révélation.
- Annulation du dernier trait, effacement et caractère suivant.
- Lecture vocale Android, selon les voix installées (Hindi peut servir de solution de repli).
- Navigation Découvrir / Écrire / Écouter / Progrès.

## Limites de cette première version
La reconnaissance automatique de l'écriture n'est pas intégrée. Le suivi de progression est rudimentaire. Les signes mātrā, ligatures, étapes de tracé certifiées, exercices et sauvegarde détaillée seront développés progressivement.

## Compilation et installation
GitHub Actions compile un APK debug à chaque push sur `main`. L'artifact `Magie-du-sanskrit-APK` est conservé 14 jours dans l'onglet Actions.
