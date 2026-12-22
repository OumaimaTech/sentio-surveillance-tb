# -*- coding: utf-8 -*-
"""
Populations de référence — Préfecture de Tanger-Assilah.

IMPORTANT
    • Ces chiffres servent UNIQUEMENT à calculer le taux d'incidence (/100 000 hab.).
    • Ils ne sont JAMAIS écrits dans la base de données — c'est un simple fichier de
      référence applicatif, lu en mémoire.
    • Source à utiliser : RGPH 2014 (HCP Maroc) ou projections officielles.
      Remplacez/complétez les valeurs ci-dessous par les chiffres officiels avant
      d'utiliser les taux dans le rapport.

Comment l'utiliser :
    - POPULATION_TANGER_TOTAL : population totale → sert au taux d'incidence GLOBAL.
    - POPULATION_COMMUNES     : population par commune → sert au taux PAR COMMUNE.
      Tant qu'une commune vaut None, son taux n'est pas calculé (affiché « — »).
"""

# Libellé de source affiché dans l'interface (à adapter)
SOURCE_POPULATION = "RGPH 2014 (HCP) — à valider"

# Population totale de référence (préfecture Tanger-Assilah, RGPH 2014).
# NB : à vérifier / ajuster selon la source officielle.
POPULATION_TANGER_TOTAL = 1_065_601

# Population par commune — À COMPLÉTER avec les chiffres officiels.
# Laisser None tant que la valeur n'est pas vérifiée (le taux ne sera pas calculé).
# Les clés doivent correspondre EXACTEMENT aux libellés de la base (dim_lieu.commune).
POPULATION_COMMUNES = {
    "Tanger-Médina":    None,
    "Charf-Mghogha":    None,
    "Aouama":           None,
    "Béni Makada":      None,
    "Gzenaya":          None,
    "Aquouass Briech":  None,
    "Had Al Gharbia":   None,
    "Charf-Souani":     None,
    "Sahel Chamali":    None,
    "Sidi Yamani":      None,
    "Hjar Nhal":        None,
    "Dar Chaoui":       None,
    "Sebt Azzinate":    None,
    "Assilah":          None,
    "Al Manzla":        None,
}
