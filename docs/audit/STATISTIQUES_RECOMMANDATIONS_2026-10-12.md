# Statistiques de recommandation — 2026-10-12

Rapport **régénéré le 2026-12-08** sur le catalogue `data/mouse_db.json` du même jour : chaque régénération remplace les chiffres ci-dessous, la date du titre reste celle de la définition de la grille.

Grille : **18 522 profils** (longueurs 140–240 mm  largeurs 60–125 mm  trois prises  trois thénars (sauté en Fingertip)  cinq modes et cinq budgets personnalisés).

Une « recommandation » = une souris affichée dans le résultat, à l'une des trois places (match idéal, alternative, troisième place — intitulée « 💸 L'économie » quand elle est moins chère que les deux autres, « ➕ L'autre option » sinon). Comptage fait avec le moteur et la sélection réels, sans aucune donnée ajoutée pour l'étude.

## Résultats vides et repli de coque (2026-10-12)

- **Profils sans aucun résultat : 420** sur 18522 (2.3 %).
  - budget inférieur à la souris qui convient la moins chère : 420
  - dont profils où au moins une souris est « à vérifier » faute d'une donnée publiée (compatibilité de prise) : **0**
- **Profils où DEUX places montrent la même coque : 795** (4.3 %).
  C'est le repli documenté de `result_slots()` : quand la zone ne contient rien d'autre, une place reprend la même coque plutôt que de disparaître — mesuré, jamais supposé. Depuis la décision du 2026-10-12, la préférence « jamais deux fois la même coque » vaut pour les TROIS places : la troisième ne prend une variante déjà affichée que si aucune autre coque n'existe dans sa fenêtre. Les paires concernées, par fréquence :
  - `atk_a9_plus` + `atk_a9_ultimate` : 657 profils
  - `atk_f1_ultimate` + `atk_f1_v2` : 51 profils
  - `pulsar_xlite_crazylight_mini` + `pulsar_xlite_v4_mini` : 42 profils
  - `pulsar_x2_crazylight_mini` + `pulsar_x2_v3_mini` : 30 profils
  - `pulsar_zywoo_chosen_gen2_mini` + `pulsar_zywoo_chosen_gen3_mini` : 15 profils
  Depuis la décision du 2026-10-12, l'alternative est déjà élargie une fois au-delà de la zone du mode (±5 points) — mais uniquement vers une souris qui ne coûte pas plus cher que le match idéal, et seulement quand la zone du mode ne contient que des variantes de la coque retenue. Le repli ci-dessus ne subsiste donc que là où même cet élargissement ne trouve pas d'autre coque à prix égal ou inférieur.

## Nombre de fois où chaque souris est recommandée

- **Places remplies** : 0 place(s) : 420 · 1 place(s) : 588 · 2 place(s) : 2100 · 3 place(s) : 15414 — dont **15414 profils à trois places** (83.22 % de la grille). Troisième place : « 💸 L'économie » 8875 fois · « ➕ L'autre option » 5813 fois · « 🔎 Autre piste » 726 fois. Le libellé suit le prix réel (décision du propriétaire du 2026-10-12) : la place reste remplie même quand plus rien n'est moins cher, et elle ne ment pas sur son rôle. Deuxième place : « 🥈 L'alternative » 15570 fois, « 🔎 Autre piste » 1944 fois (dernier palier : la zone du mode ne contenait rien de comparable, la ligne le dit).

| Souris | Idéal | Alternative | 3e place | Total | % des profils | Au même % (bloc) | % avec le bloc |
|---|---:|---:|---:|---:|---:|---:|---:|
| VXE Dragonfly V3 / V3 Pro | 2202 | 2108 | 2932 | 7242 | 39.1 % | 51 | 39.4 % |
| ATK A9 Plus | 1365 | 1830 | 3156 | 6351 | 34.3 % | 30 | 34.5 % |
| ATK X1 V2 Ultra Max 2.0 | 3528 | 1455 | 993 | 5976 | 32.3 % | 246 | 33.6 % |
| VXE Dragonfly R1 / R1 Pro | 996 | 1407 | 2244 | 4647 | 25.1 % | 0 | 25.1 % |
| ATK ZERO | 645 | 1360 | 1132 | 3137 | 16.9 % | 541 | 19.9 % |
| ATK F1 V3 Ultimate+ | 1420 | 1430 | 78 | 2928 | 15.8 % | 0 | 15.8 % |
| ATK Blazing Sky F1 V2 | 1679 | 328 | 443 | 2450 | 13.2 % | 0 | 13.2 % |
| ATK A9 Mini | 972 | 513 | 354 | 1839 | 9.9 % | 414 | 12.2 % |
| MCHOSE L7 Ultra | 306 | 523 | 996 | 1825 | 9.9 % | 85 | 10.3 % |
| Pulsar X2 v3 Mini | 1173 | 534 | 3 | 1710 | 9.2 % | 752 | 13.3 % |
| ATK Phantom Ultimate | 483 | 834 | 69 | 1386 | 7.5 % | 72 | 7.9 % |
| Attack Shark X11 Ultra | 135 | 1167 | 36 | 1338 | 7.2 % | 663 | 10.8 % |
| ATK A9 Ultimate | 933 | 393 | 6 | 1332 | 7.2 % | 336 | 9.0 % |
| Scyrox V6S | 366 | 351 | 404 | 1121 | 6.1 % | 573 | 9.1 % |
| Attack Shark X8 Ultra | 390 | 579 | 39 | 1008 | 5.4 % | 1857 | 15.5 % |
| MCHOSE K7 Ultra | 75 | 258 | 645 | 978 | 5.3 % | 879 | 10.0 % |
| Scyrox V12L | 0 | 0 | 888 | 888 | 4.8 % | 201 | 5.9 % |
| Pulsar STA-X Medium | 354 | 474 | 0 | 828 | 4.5 % | 1704 | 13.7 % |
| ATK GHOST Extreme | 399 | 351 | 45 | 795 | 4.3 % | 459 | 6.8 % |
| Pulsar Xlite v4 Mini | 219 | 210 | 72 | 501 | 2.7 % | 297 | 4.3 % |
| G-Wolves VUK Medium 8K | 105 | 174 | 69 | 348 | 1.9 % | 456 | 4.3 % |
| Pulsar JV-X | 48 | 249 | 15 | 312 | 1.7 % | 918 | 6.6 % |
| Pulsar TenZ Signature Edition 2.0 Mini | 39 | 135 | 84 | 258 | 1.4 % | 54 | 1.7 % |
| Pulsar X2 CrazyLight Medium | 108 | 147 | 0 | 255 | 1.4 % | 926 | 6.4 % |
| MCHOSE L7 Ultra+ | 0 | 9 | 225 | 234 | 1.3 % | 30 | 1.4 % |
| Pulsar ZywOo The Chosen Mouse Gen.2 Mini | 96 | 93 | 0 | 189 | 1.0 % | 177 | 2.0 % |
| ATK Z1 V2 Ultimate | 15 | 159 | 9 | 183 | 1.0 % | 210 | 2.1 % |
| Scyrox V8S | 0 | 78 | 66 | 144 | 0.8 % | 943 | 5.9 % |
| Scyrox V12M | 9 | 12 | 114 | 135 | 0.7 % | 102 | 1.3 % |
| Pulsar ZywOo The Chosen Mouse Gen.3 Mini | 30 | 36 | 66 | 132 | 0.7 % | 42 | 0.9 % |
| G-Wolves HTS Plus Pro 8K | 0 | 114 | 0 | 114 | 0.6 % | 228 | 1.8 % |
| Pulsar X2H v3 Mini | 0 | 15 | 78 | 93 | 0.5 % | 126 | 1.2 % |
| VXE MAD R / MAD R Major | 0 | 12 | 63 | 75 | 0.4 % | 123 | 1.1 % |
| ATK U2 V2 Ultimate | 0 | 54 | 0 | 54 | 0.3 % | 267 | 1.7 % |
| ATK Y9 Ultimate | 0 | 54 | 0 | 54 | 0.3 % | 24 | 0.4 % |
| Pulsar Xlite CrazyLight Mini | 0 | 6 | 36 | 42 | 0.2 % | 0 | 0.2 % |
| LAMZU Paro Aurora | 0 | 27 | 9 | 36 | 0.2 % | 141 | 1.0 % |
| Pulsar X2 CrazyLight Mini | 0 | 30 | 0 | 30 | 0.2 % | 0 | 0.2 % |
| Pulsar X2F CrazyLight (Pulsar LAB) | 0 | 5 | 21 | 26 | 0.1 % | 3 | 0.2 % |
| ATK GHOST Ultimate | 12 | 0 | 6 | 18 | 0.1 % | 0 | 0.1 % |
| LAMZU Maya X V2 | 0 | 0 | 12 | 12 | 0.1 % | 369 | 2.1 % |
| ATK Duckbill | 0 | 0 | 3 | 3 | 0.0 % | 66 | 0.4 % |
| LAMZU Thorn V2 | 0 | 0 | 3 | 3 | 0.0 % | 21 | 0.1 % |
| ATK A9 Air | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |
| ATK Blazing Sky U2 Mini | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |
| ATK Dragonfly A9 NB Ultra | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |
| ATK U2 V2 Mini | 0 | 0 | 0 | 0 | 0.0 % | 81 | 0.4 % |
| Attack Shark R11 Ultra | 0 | 0 | 0 | 0 | 0.0 % | 48 | 0.3 % |
| MCHOSE A7 V2 Ultra | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |
| Pulsar BUZZ-X Medium | 0 | 0 | 0 | 0 | 0.0 % | 9 | 0.0 % |
| Pulsar CARPE-X Medium | 0 | 0 | 0 | 0 | 0.0 % | 489 | 2.6 % |
| Pulsar Feinmann F01 | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |
| Pulsar Jinggg-X Medium | 0 | 0 | 0 | 0 | 0.0 % | 78 | 0.4 % |
| Pulsar Susanto-X 2.0 Large | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |
| Pulsar Susanto-X 2.0 Medium | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |
| Pulsar TenZ Signature Edition 2.0 Medium | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |
| Pulsar X2A v3 | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |
| Pulsar X2H CrazyLight Medium | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |
| Pulsar X2H CrazyLight Mini | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |
| Pulsar X2N CrazyLight Medium | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |
| Pulsar X2N CrazyLight Mini | 0 | 0 | 0 | 0 | 0.0 % | 6 | 0.0 % |
| Pulsar X3 CrazyLight Medium | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |
| Pulsar X3 CrazyLight Mini | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |
| Pulsar Xlite CrazyLight Medium | 0 | 0 | 0 | 0 | 0.0 % | 21 | 0.1 % |
| Pulsar Xlite v4 Medium | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |
| Pulsar ZywOo The Chosen Mouse Gen.2 Medium | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |
| Pulsar ZywOo The Chosen Mouse Gen.3 Medium | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |
| Pulsar eS FS-1 | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |
| VXE Dragonfly X3 / X3 Pro / X3 Turbo | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |
| Waizowl Cloud 3950 | 0 | 0 | 0 | 0 | 0.0 % | 0 | 0.0 % |

## Souris jamais recommandées

**20 souris sur 70** ne sortent jamais sur cette grille :

- **ATK A9 Air** (`atk_a9_air`)
- **ATK Blazing Sky U2 Mini** (`atk_u2_mini`)
- **ATK Dragonfly A9 NB Ultra** (`atk_a9_nb`)
- **MCHOSE A7 V2 Ultra** (`mchose_a7_v2_ultra`)
- **Pulsar Feinmann F01** (`pulsar_feinmann_f01`)
- **Pulsar Susanto-X 2.0 Large** (`pulsar_susanto_x_2_large`)
- **Pulsar Susanto-X 2.0 Medium** (`pulsar_susanto_x_2_medium`)
- **Pulsar TenZ Signature Edition 2.0 Medium** (`pulsar_tenz_signature_2_medium`)
- **Pulsar X2A v3** (`pulsar_x2a_v3_medium`)
- **Pulsar X2H CrazyLight Medium** (`pulsar_x2h_crazylight_medium`)
- **Pulsar X2H CrazyLight Mini** (`pulsar_x2h_crazylight_mini`)
- **Pulsar X2N CrazyLight Medium** (`pulsar_x2n_crazylight_medium`)
- **Pulsar X3 CrazyLight Medium** (`pulsar_x3_crazylight_medium`)
- **Pulsar X3 CrazyLight Mini** (`pulsar_x3_crazylight_mini`)
- **Pulsar Xlite v4 Medium** (`pulsar_xlite_v4_medium`)
- **Pulsar ZywOo The Chosen Mouse Gen.2 Medium** (`pulsar_zywoo_chosen_gen2_medium`)
- **Pulsar ZywOo The Chosen Mouse Gen.3 Medium** (`pulsar_zywoo_chosen_gen3_medium`)
- **Pulsar eS FS-1** (`pulsar_es_fs1`)
- **VXE Dragonfly X3 / X3 Pro / X3 Turbo** (`vxe_x3`)
- **Waizowl Cloud 3950** (`waizowl_cloud_3950`)

### Pourquoi elles ne sortent pas

| Souris | Notée | En attente (donnée manquante) | Écartée | Motif principal |
|---|---:|---:|---:|---|
| ATK A9 Air | 9576 | 0 | 8946 | notée, jamais affichée : la 1re place revient à **ATK F1 V3 Ultimate+** sur 1292 des 9576 profils où elle reste éligible · **une variante de sa coque (ATK A9 Ultimate) est classée devant elle sur 9576 des 9576 profils où elle est notée**, dont 8412 avec ATK A9 Ultimate — coque identique, prix différent |
| ATK Blazing Sky U2 Mini | 0 | 0 | 18522 | donnée absente : hauteur des boutons, prise Palm · jamais notée : écartée par une règle éliminatoire, un budget ou un prix |
| ATK Dragonfly A9 NB Ultra | 7980 | 0 | 10542 | notée, jamais affichée : la 1re place revient à **ATK A9 Plus** sur 999 des 7980 profils où elle reste éligible · **une variante de sa coque (ATK A9 Ultimate) est classée devant elle sur 7980 des 7980 profils où elle est notée**, dont 6816 avec ATK A9 Ultimate — coque identique, prix différent |
| MCHOSE A7 V2 Ultra | 0 | 0 | 18522 | donnée absente : hauteur des boutons · jamais notée : écartée par une règle éliminatoire, un budget ou un prix |
| Pulsar Feinmann F01 | 0 | 5208 | 13314 | donnée absente : position de la bosse, hauteur des boutons, prise Claw, prise Fingertip · en attente sur toute la grille : aucune place tant qu'une donnée manque |
| Pulsar Susanto-X 2.0 Large | 0 | 7140 | 11382 | donnée absente : position de la bosse, hauteur des boutons, prise Palm, prise Fingertip · en attente sur toute la grille : aucune place tant qu'une donnée manque |
| Pulsar Susanto-X 2.0 Medium | 0 | 7770 | 10752 | donnée absente : position de la bosse, hauteur des boutons, prise Palm, prise Fingertip · en attente sur toute la grille : aucune place tant qu'une donnée manque |
| Pulsar TenZ Signature Edition 2.0 Medium | 0 | 7770 | 10752 | donnée absente : position de la bosse, hauteur des boutons, prise Palm, prise Fingertip · en attente sur toute la grille : aucune place tant qu'une donnée manque |
| Pulsar X2A v3 | 0 | 0 | 18522 | donnée absente : prise Palm · jamais notée : écartée par une règle éliminatoire, un budget ou un prix |
| Pulsar X2H CrazyLight Medium | 3360 | 4515 | 10647 | donnée absente : hauteur des boutons, prise Palm, prise Fingertip · notée, jamais affichée : la 1re place revient à **Pulsar X2 v3 Mini** sur 708 des 3360 profils où elle reste éligible |
| Pulsar X2H CrazyLight Mini | 3990 | 2520 | 12012 | donnée absente : hauteur des boutons, prise Palm · notée, jamais affichée : la 1re place revient à **Pulsar X2 v3 Mini** sur 1173 des 3990 profils où elle reste éligible · **une variante de sa coque (Pulsar X2H v3 Mini) est classée devant elle sur 3990 des 3990 profils où elle est notée** — coque identique, prix différent |
| Pulsar X2N CrazyLight Medium | 3120 | 4020 | 11382 | donnée absente : hauteur des boutons, prise Palm, prise Fingertip · notée, jamais affichée : la 1re place revient à **ATK F1 V3 Ultimate+** sur 513 des 3120 profils où elle reste éligible |
| Pulsar X3 CrazyLight Medium | 720 | 720 | 17082 | donnée absente : hauteur des boutons, prise Claw, prise Fingertip · notée, jamais affichée : la 1re place revient à **ATK A9 Ultimate** sur 162 des 720 profils où elle reste éligible |
| Pulsar X3 CrazyLight Mini | 2025 | 2655 | 13842 | donnée absente : hauteur des boutons, prise Claw, prise Fingertip · notée, jamais affichée : la 1re place revient à **ATK Phantom Ultimate** sur 363 des 2025 profils où elle reste éligible |
| Pulsar Xlite v4 Medium | 0 | 0 | 18522 | donnée absente : hauteur des boutons, prise Fingertip · jamais notée : écartée par une règle éliminatoire, un budget ou un prix |
| Pulsar ZywOo The Chosen Mouse Gen.2 Medium | 0 | 4125 | 14397 | donnée absente : position de la bosse, hauteur des boutons, prise Claw, prise Fingertip · en attente sur toute la grille : aucune place tant qu'une donnée manque |
| Pulsar ZywOo The Chosen Mouse Gen.3 Medium | 0 | 4125 | 14397 | donnée absente : position de la bosse, hauteur des boutons, prise Claw, prise Fingertip · en attente sur toute la grille : aucune place tant qu'une donnée manque |
| Pulsar eS FS-1 | 0 | 0 | 18522 | donnée absente : position de la bosse, hauteur des boutons, prise Fingertip · jamais notée : écartée par une règle éliminatoire, un budget ou un prix |
| VXE Dragonfly X3 / X3 Pro / X3 Turbo | 1792 | 10752 | 5978 | donnée absente : position de la bosse, hauteur des boutons · notée, jamais affichée : la 1re place revient à **ATK F1 V3 Ultimate+** sur 448 des 1792 profils où elle reste éligible |
| Waizowl Cloud 3950 | 4440 | 0 | 14082 | donnée absente : hauteur des boutons · notée, jamais affichée : la 1re place revient à **ATK X1 V2 Ultra Max 2.0** sur 843 des 4440 profils où elle reste éligible |

## Par mode (nombre de sorties)

| Souris | Économique | Qualité/Prix | Haut de gamme | Peu importe le prix | Budget personnalisé |
|---|---|---|---|---|---|
| VXE Dragonfly V3 / V3 Pro | 669 | 627 | 621 | 621 | 4704 |
| ATK A9 Plus | 822 | 747 | 609 | 609 | 3564 |
| ATK X1 V2 Ultra Max 2.0 | 573 | 711 | 699 | 699 | 3294 |
| VXE Dragonfly R1 / R1 Pro | 204 | 204 | 204 | 204 | 3831 |
| ATK ZERO | 321 | 246 | 363 | 363 | 1844 |
| ATK F1 V3 Ultimate+ | 489 | 318 | 486 | 486 | 1149 |
| ATK Blazing Sky F1 V2 | 205 | 259 | 64 | 48 | 1874 |
| ATK A9 Mini | 219 | 309 | 306 | 306 | 699 |
| MCHOSE L7 Ultra | 354 | 182 | 152 | 152 | 985 |
| Pulsar X2 v3 Mini | 45 | 418 | 405 | 421 | 421 |
| ATK Phantom Ultimate | 444 | 240 | 234 | 234 | 234 |
| Attack Shark X11 Ultra | 222 | 279 | 279 | 279 | 279 |
| ATK A9 Ultimate | 24 | 66 | 285 | 285 | 672 |
| Scyrox V6S | 137 | 173 | 186 | 186 | 439 |
| Attack Shark X8 Ultra | 99 | 177 | 177 | 177 | 378 |
| MCHOSE K7 Ultra | 144 | 138 | 135 | 135 | 426 |
| Scyrox V12L | 258 | 186 | 108 | 108 | 228 |
| Pulsar STA-X Medium | 0 | 207 | 207 | 207 | 207 |
| ATK GHOST Extreme | 120 | 108 | 111 | 111 | 345 |
| Pulsar Xlite v4 Mini | 33 | 114 | 114 | 114 | 126 |
| G-Wolves VUK Medium 8K | 132 | 54 | 54 | 54 | 54 |
| Pulsar JV-X | 24 | 72 | 72 | 72 | 72 |
| Pulsar TenZ Signature Edition 2.0 Mini | 30 | 57 | 57 | 57 | 57 |
| Pulsar X2 CrazyLight Medium | 3 | 63 | 63 | 63 | 63 |
| MCHOSE L7 Ultra+ | 99 | 15 | 15 | 15 | 90 |
| Pulsar ZywOo The Chosen Mouse Gen.2 Mini | 15 | 48 | 63 | 63 | 0 |
| ATK Z1 V2 Ultimate | 51 | 27 | 24 | 24 | 57 |
| Scyrox V8S | 43 | 10 | 10 | 10 | 71 |
| Scyrox V12M | 78 | 18 | 6 | 6 | 27 |
| Pulsar ZywOo The Chosen Mouse Gen.3 Mini | 15 | 27 | 15 | 12 | 63 |
| G-Wolves HTS Plus Pro 8K | 93 | 12 | 3 | 3 | 3 |
| Pulsar X2H v3 Mini | 33 | 15 | 15 | 15 | 15 |
| VXE MAD R / MAD R Major | 51 | 0 | 0 | 0 | 24 |
| ATK U2 V2 Ultimate | 54 | 0 | 0 | 0 | 0 |
| ATK Y9 Ultimate | 9 | 9 | 9 | 9 | 18 |
| Pulsar Xlite CrazyLight Mini | 9 | 9 | 6 | 9 | 9 |
| LAMZU Paro Aurora | 12 | 6 | 6 | 6 | 6 |
| Pulsar X2 CrazyLight Mini | 6 | 6 | 6 | 6 | 6 |
| Pulsar X2F CrazyLight (Pulsar LAB) | 11 | 5 | 5 | 5 | 0 |
| ATK GHOST Ultimate | 6 | 12 | 0 | 0 | 0 |
| LAMZU Maya X V2 | 12 | 0 | 0 | 0 | 0 |
| ATK Duckbill | 3 | 0 | 0 | 0 | 0 |
| LAMZU Thorn V2 | 3 | 0 | 0 | 0 | 0 |
| ATK A9 Air | 0 | 0 | 0 | 0 | 0 |
| ATK Blazing Sky U2 Mini | 0 | 0 | 0 | 0 | 0 |
| ATK Dragonfly A9 NB Ultra | 0 | 0 | 0 | 0 | 0 |
| ATK U2 V2 Mini | 0 | 0 | 0 | 0 | 0 |
| Attack Shark R11 Ultra | 0 | 0 | 0 | 0 | 0 |
| MCHOSE A7 V2 Ultra | 0 | 0 | 0 | 0 | 0 |
| Pulsar BUZZ-X Medium | 0 | 0 | 0 | 0 | 0 |
| Pulsar CARPE-X Medium | 0 | 0 | 0 | 0 | 0 |
| Pulsar Feinmann F01 | 0 | 0 | 0 | 0 | 0 |
| Pulsar Jinggg-X Medium | 0 | 0 | 0 | 0 | 0 |
| Pulsar Susanto-X 2.0 Large | 0 | 0 | 0 | 0 | 0 |
| Pulsar Susanto-X 2.0 Medium | 0 | 0 | 0 | 0 | 0 |
| Pulsar TenZ Signature Edition 2.0 Medium | 0 | 0 | 0 | 0 | 0 |
| Pulsar X2A v3 | 0 | 0 | 0 | 0 | 0 |
| Pulsar X2H CrazyLight Medium | 0 | 0 | 0 | 0 | 0 |
| Pulsar X2H CrazyLight Mini | 0 | 0 | 0 | 0 | 0 |
| Pulsar X2N CrazyLight Medium | 0 | 0 | 0 | 0 | 0 |
| Pulsar X2N CrazyLight Mini | 0 | 0 | 0 | 0 | 0 |
| Pulsar X3 CrazyLight Medium | 0 | 0 | 0 | 0 | 0 |
| Pulsar X3 CrazyLight Mini | 0 | 0 | 0 | 0 | 0 |
| Pulsar Xlite CrazyLight Medium | 0 | 0 | 0 | 0 | 0 |
| Pulsar Xlite v4 Medium | 0 | 0 | 0 | 0 | 0 |
| Pulsar ZywOo The Chosen Mouse Gen.2 Medium | 0 | 0 | 0 | 0 | 0 |
| Pulsar ZywOo The Chosen Mouse Gen.3 Medium | 0 | 0 | 0 | 0 | 0 |
| Pulsar eS FS-1 | 0 | 0 | 0 | 0 | 0 |
| VXE Dragonfly X3 / X3 Pro / X3 Turbo | 0 | 0 | 0 | 0 | 0 |
| Waizowl Cloud 3950 | 0 | 0 | 0 | 0 | 0 |

## Par prise (nombre de sorties)

| Souris | Palm | Claw | Fingertip |
|---|---:|---:|---:|
| VXE Dragonfly V3 / V3 Pro | 2451 | 2205 | 2586 |
| ATK A9 Plus | 3357 | 2598 | 396 |
| ATK X1 V2 Ultra Max 2.0 | 3417 | 2559 | 0 |
| VXE Dragonfly R1 / R1 Pro | 1899 | 2400 | 348 |
| ATK ZERO | 687 | 1665 | 785 |
| ATK F1 V3 Ultimate+ | 0 | 1815 | 1113 |
| ATK Blazing Sky F1 V2 | 0 | 1692 | 758 |
| ATK A9 Mini | 1791 | 48 | 0 |
| MCHOSE L7 Ultra | 513 | 1164 | 148 |
| Pulsar X2 v3 Mini | 0 | 987 | 723 |
| ATK Phantom Ultimate | 1218 | 168 | 0 |
| Attack Shark X11 Ultra | 417 | 921 | 0 |
| ATK A9 Ultimate | 909 | 423 | 0 |
| Scyrox V6S | 405 | 27 | 689 |
| Attack Shark X8 Ultra | 714 | 294 | 0 |
| MCHOSE K7 Ultra | 552 | 426 | 0 |
| Scyrox V12L | 549 | 339 | 0 |
| Pulsar STA-X Medium | 564 | 264 | 0 |
| ATK GHOST Extreme | 309 | 486 | 0 |
| Pulsar Xlite v4 Mini | 501 | 0 | 0 |
| G-Wolves VUK Medium 8K | 294 | 54 | 0 |
| Pulsar JV-X | 288 | 24 | 0 |
| Pulsar TenZ Signature Edition 2.0 Mini | 0 | 258 | 0 |
| Pulsar X2 CrazyLight Medium | 0 | 255 | 0 |
| MCHOSE L7 Ultra+ | 21 | 213 | 0 |
| Pulsar ZywOo The Chosen Mouse Gen.2 Mini | 189 | 0 | 0 |
| ATK Z1 V2 Ultimate | 183 | 0 | 0 |
| Scyrox V8S | 0 | 102 | 42 |
| Scyrox V12M | 78 | 57 | 0 |
| Pulsar ZywOo The Chosen Mouse Gen.3 Mini | 132 | 0 | 0 |
| G-Wolves HTS Plus Pro 8K | 9 | 105 | 0 |
| Pulsar X2H v3 Mini | 0 | 93 | 0 |
| VXE MAD R / MAD R Major | 27 | 48 | 0 |
| ATK U2 V2 Ultimate | 0 | 54 | 0 |
| ATK Y9 Ultimate | 54 | 0 | 0 |
| Pulsar Xlite CrazyLight Mini | 42 | 0 | 0 |
| LAMZU Paro Aurora | 36 | 0 | 0 |
| Pulsar X2 CrazyLight Mini | 0 | 0 | 30 |
| Pulsar X2F CrazyLight (Pulsar LAB) | 0 | 0 | 26 |
| ATK GHOST Ultimate | 6 | 12 | 0 |
| LAMZU Maya X V2 | 12 | 0 | 0 |
| ATK Duckbill | 3 | 0 | 0 |
| LAMZU Thorn V2 | 3 | 0 | 0 |
| ATK A9 Air | 0 | 0 | 0 |
| ATK Blazing Sky U2 Mini | 0 | 0 | 0 |
| ATK Dragonfly A9 NB Ultra | 0 | 0 | 0 |
| ATK U2 V2 Mini | 0 | 0 | 0 |
| Attack Shark R11 Ultra | 0 | 0 | 0 |
| MCHOSE A7 V2 Ultra | 0 | 0 | 0 |
| Pulsar BUZZ-X Medium | 0 | 0 | 0 |
| Pulsar CARPE-X Medium | 0 | 0 | 0 |
| Pulsar Feinmann F01 | 0 | 0 | 0 |
| Pulsar Jinggg-X Medium | 0 | 0 | 0 |
| Pulsar Susanto-X 2.0 Large | 0 | 0 | 0 |
| Pulsar Susanto-X 2.0 Medium | 0 | 0 | 0 |
| Pulsar TenZ Signature Edition 2.0 Medium | 0 | 0 | 0 |
| Pulsar X2A v3 | 0 | 0 | 0 |
| Pulsar X2H CrazyLight Medium | 0 | 0 | 0 |
| Pulsar X2H CrazyLight Mini | 0 | 0 | 0 |
| Pulsar X2N CrazyLight Medium | 0 | 0 | 0 |
| Pulsar X2N CrazyLight Mini | 0 | 0 | 0 |
| Pulsar X3 CrazyLight Medium | 0 | 0 | 0 |
| Pulsar X3 CrazyLight Mini | 0 | 0 | 0 |
| Pulsar Xlite CrazyLight Medium | 0 | 0 | 0 |
| Pulsar Xlite v4 Medium | 0 | 0 | 0 |
| Pulsar ZywOo The Chosen Mouse Gen.2 Medium | 0 | 0 | 0 |
| Pulsar ZywOo The Chosen Mouse Gen.3 Medium | 0 | 0 | 0 |
| Pulsar eS FS-1 | 0 | 0 | 0 |
| VXE Dragonfly X3 / X3 Pro / X3 Turbo | 0 | 0 | 0 |
| Waizowl Cloud 3950 | 0 | 0 | 0 |

## Par taille de thénar (nombre de sorties)

Le thénar n'est pas posé en Fingertip : la colonne « — » compte ces profils.

| Souris | Petite | Moyenne | Grande | — (Fingertip) |
|---|---|---|---|---|
| VXE Dragonfly V3 / V3 Pro | 1552 | 1552 | 1552 | 2586 |
| ATK A9 Plus | 1985 | 1985 | 1985 | 396 |
| ATK X1 V2 Ultra Max 2.0 | 1992 | 1992 | 1992 | 0 |
| VXE Dragonfly R1 / R1 Pro | 1433 | 1433 | 1433 | 348 |
| ATK ZERO | 784 | 784 | 784 | 785 |
| ATK F1 V3 Ultimate+ | 605 | 605 | 605 | 1113 |
| ATK Blazing Sky F1 V2 | 564 | 564 | 564 | 758 |
| ATK A9 Mini | 613 | 613 | 613 | 0 |
| MCHOSE L7 Ultra | 559 | 559 | 559 | 148 |
| Pulsar X2 v3 Mini | 329 | 329 | 329 | 723 |
| ATK Phantom Ultimate | 462 | 462 | 462 | 0 |
| Attack Shark X11 Ultra | 446 | 446 | 446 | 0 |
| ATK A9 Ultimate | 444 | 444 | 444 | 0 |
| Scyrox V6S | 144 | 144 | 144 | 689 |
| Attack Shark X8 Ultra | 336 | 336 | 336 | 0 |
| MCHOSE K7 Ultra | 326 | 326 | 326 | 0 |
| Scyrox V12L | 296 | 296 | 296 | 0 |
| Pulsar STA-X Medium | 276 | 276 | 276 | 0 |
| ATK GHOST Extreme | 265 | 265 | 265 | 0 |
| Pulsar Xlite v4 Mini | 167 | 167 | 167 | 0 |
| G-Wolves VUK Medium 8K | 116 | 116 | 116 | 0 |
| Pulsar JV-X | 104 | 104 | 104 | 0 |
| Pulsar TenZ Signature Edition 2.0 Mini | 86 | 86 | 86 | 0 |
| Pulsar X2 CrazyLight Medium | 85 | 85 | 85 | 0 |
| MCHOSE L7 Ultra+ | 78 | 78 | 78 | 0 |
| Pulsar ZywOo The Chosen Mouse Gen.2 Mini | 63 | 63 | 63 | 0 |
| ATK Z1 V2 Ultimate | 61 | 61 | 61 | 0 |
| Scyrox V8S | 34 | 34 | 34 | 42 |
| Scyrox V12M | 45 | 45 | 45 | 0 |
| Pulsar ZywOo The Chosen Mouse Gen.3 Mini | 44 | 44 | 44 | 0 |
| G-Wolves HTS Plus Pro 8K | 38 | 38 | 38 | 0 |
| Pulsar X2H v3 Mini | 31 | 31 | 31 | 0 |
| VXE MAD R / MAD R Major | 25 | 25 | 25 | 0 |
| ATK U2 V2 Ultimate | 18 | 18 | 18 | 0 |
| ATK Y9 Ultimate | 18 | 18 | 18 | 0 |
| Pulsar Xlite CrazyLight Mini | 14 | 14 | 14 | 0 |
| LAMZU Paro Aurora | 12 | 12 | 12 | 0 |
| Pulsar X2 CrazyLight Mini | 0 | 0 | 0 | 30 |
| Pulsar X2F CrazyLight (Pulsar LAB) | 0 | 0 | 0 | 26 |
| ATK GHOST Ultimate | 6 | 6 | 6 | 0 |
| LAMZU Maya X V2 | 4 | 4 | 4 | 0 |
| ATK Duckbill | 1 | 1 | 1 | 0 |
| LAMZU Thorn V2 | 1 | 1 | 1 | 0 |
| ATK A9 Air | 0 | 0 | 0 | 0 |
| ATK Blazing Sky U2 Mini | 0 | 0 | 0 | 0 |
| ATK Dragonfly A9 NB Ultra | 0 | 0 | 0 | 0 |
| ATK U2 V2 Mini | 0 | 0 | 0 | 0 |
| Attack Shark R11 Ultra | 0 | 0 | 0 | 0 |
| MCHOSE A7 V2 Ultra | 0 | 0 | 0 | 0 |
| Pulsar BUZZ-X Medium | 0 | 0 | 0 | 0 |
| Pulsar CARPE-X Medium | 0 | 0 | 0 | 0 |
| Pulsar Feinmann F01 | 0 | 0 | 0 | 0 |
| Pulsar Jinggg-X Medium | 0 | 0 | 0 | 0 |
| Pulsar Susanto-X 2.0 Large | 0 | 0 | 0 | 0 |
| Pulsar Susanto-X 2.0 Medium | 0 | 0 | 0 | 0 |
| Pulsar TenZ Signature Edition 2.0 Medium | 0 | 0 | 0 | 0 |
| Pulsar X2A v3 | 0 | 0 | 0 | 0 |
| Pulsar X2H CrazyLight Medium | 0 | 0 | 0 | 0 |
| Pulsar X2H CrazyLight Mini | 0 | 0 | 0 | 0 |
| Pulsar X2N CrazyLight Medium | 0 | 0 | 0 | 0 |
| Pulsar X2N CrazyLight Mini | 0 | 0 | 0 | 0 |
| Pulsar X3 CrazyLight Medium | 0 | 0 | 0 | 0 |
| Pulsar X3 CrazyLight Mini | 0 | 0 | 0 | 0 |
| Pulsar Xlite CrazyLight Medium | 0 | 0 | 0 | 0 |
| Pulsar Xlite v4 Medium | 0 | 0 | 0 | 0 |
| Pulsar ZywOo The Chosen Mouse Gen.2 Medium | 0 | 0 | 0 | 0 |
| Pulsar ZywOo The Chosen Mouse Gen.3 Medium | 0 | 0 | 0 | 0 |
| Pulsar eS FS-1 | 0 | 0 | 0 | 0 |
| VXE Dragonfly X3 / X3 Pro / X3 Turbo | 0 | 0 | 0 | 0 |
| Waizowl Cloud 3950 | 0 | 0 | 0 | 0 |

## Points obtenus quand la souris est classée

| Souris | Score moyen | Meilleur | Pire | Fois classée dans la zone |
|---|---:|---:|---:|---:|
| VXE Dragonfly V3 / V3 Pro | 27.0/40 | 40/40 | 10/40 | 12474 |
| ATK A9 Plus | 24.3/40 | 35/40 | 15/40 | 12768 |
| ATK X1 V2 Ultra Max 2.0 | 23.4/40 | 35/40 | 15/40 | 10752 |
| VXE Dragonfly R1 / R1 Pro | 20.8/40 | 35/40 | 10/40 | 14742 |
| ATK ZERO | 26.1/40 | 40/40 | 10/40 | 11466 |
| ATK F1 V3 Ultimate+ | 32.5/40 | 40/40 | 20/40 | 5292 |
| ATK Blazing Sky F1 V2 | 32.5/40 | 40/40 | 20/40 | 7056 |
| ATK A9 Mini | 27.5/40 | 35/40 | 10/40 | 8820 |
| MCHOSE L7 Ultra | 24.5/40 | 35/40 | 10/40 | 9114 |
| Pulsar X2 v3 Mini | 35.2/40 | 40/40 | 25/40 | 3990 |
| ATK Phantom Ultimate | 25.9/40 | 35/40 | 10/40 | 7770 |
| Attack Shark X11 Ultra | 20.2/40 | 35/40 | 5/40 | 7350 |
| ATK A9 Ultimate | 25.1/40 | 40/40 | 15/40 | 9576 |
| Scyrox V6S | 27.4/40 | 40/40 | 15/40 | 9324 |
| Attack Shark X8 Ultra | 23.8/40 | 35/40 | 5/40 | 9576 |
| MCHOSE K7 Ultra | 20.3/40 | 35/40 | 5/40 | 9408 |
| Scyrox V12L | 20.7/40 | 35/40 | 10/40 | 9492 |
| Pulsar STA-X Medium | 26.2/40 | 35/40 | 15/40 | 6720 |
| ATK GHOST Extreme | 24.9/40 | 35/40 | 10/40 | 9828 |
| Pulsar Xlite v4 Mini | 22.1/40 | 35/40 | 10/40 | 6510 |
| G-Wolves VUK Medium 8K | 26.2/40 | 35/40 | 10/40 | 6930 |
| Pulsar JV-X | 27.0/40 | 35/40 | 20/40 | 6720 |
| Pulsar TenZ Signature Edition 2.0 Mini | 28.9/40 | 35/40 | 20/40 | 2310 |
| Pulsar X2 CrazyLight Medium | 30.7/40 | 40/40 | 20/40 | 4830 |
| MCHOSE L7 Ultra+ | 21.2/40 | 35/40 | 5/40 | 10878 |
| Pulsar ZywOo The Chosen Mouse Gen.2 Mini | 23.7/40 | 35/40 | 15/40 | 1848 |
| ATK Z1 V2 Ultimate | 19.8/40 | 35/40 | 10/40 | 5760 |
| Scyrox V8S | 31.4/40 | 40/40 | 20/40 | 5292 |
| Scyrox V12M | 22.9/40 | 35/40 | 10/40 | 9744 |
| Pulsar ZywOo The Chosen Mouse Gen.3 Mini | 23.7/40 | 35/40 | 15/40 | 2310 |
| G-Wolves HTS Plus Pro 8K | 24.3/40 | 35/40 | 10/40 | 6930 |
| Pulsar X2H v3 Mini | 27.2/40 | 35/40 | 15/40 | 3990 |
| VXE MAD R / MAD R Major | 22.3/40 | 35/40 | 10/40 | 9408 |
| ATK U2 V2 Ultimate | 20.1/40 | 35/40 | 10/40 | 8064 |
| ATK Y9 Ultimate | 18.8/40 | 25/40 | 15/40 | 4608 |
| Pulsar Xlite CrazyLight Mini | 25.7/40 | 35/40 | 15/40 | 2520 |
| LAMZU Paro Aurora | 21.9/40 | 35/40 | 15/40 | 6300 |
| Pulsar X2 CrazyLight Mini | 35.2/40 | 40/40 | 25/40 | 3990 |
| Pulsar X2F CrazyLight (Pulsar LAB) | 27.5/40 | 30/40 | 20/40 | 1176 |
| ATK GHOST Ultimate | 24.9/40 | 35/40 | 10/40 | 9828 |
| LAMZU Maya X V2 | 22.9/40 | 35/40 | 10/40 | 7980 |
| ATK Duckbill | 18.5/40 | 30/40 | 10/40 | 5565 |
| LAMZU Thorn V2 | 20.1/40 | 30/40 | 10/40 | 6570 |
| ATK A9 Air | 25.1/40 | 40/40 | 15/40 | 9576 |
| ATK Blazing Sky U2 Mini | — | — | — | 0 |
| ATK Dragonfly A9 NB Ultra | 25.1/40 | 40/40 | 15/40 | 7980 |
| ATK U2 V2 Mini | 22.9/40 | 35/40 | 5/40 | 5544 |
| Attack Shark R11 Ultra | 17.6/40 | 30/40 | 5/40 | 7140 |
| MCHOSE A7 V2 Ultra | — | — | — | 0 |
| Pulsar BUZZ-X Medium | 18.6/40 | 35/40 | 10/40 | 6240 |
| Pulsar CARPE-X Medium | 19.1/40 | 35/40 | 10/40 | 6720 |
| Pulsar Feinmann F01 | — | — | — | 0 |
| Pulsar Jinggg-X Medium | 25.3/40 | 35/40 | 10/40 | 4830 |
| Pulsar Susanto-X 2.0 Large | — | — | — | 0 |
| Pulsar Susanto-X 2.0 Medium | — | — | — | 0 |
| Pulsar TenZ Signature Edition 2.0 Medium | — | — | — | 0 |
| Pulsar X2A v3 | — | — | — | 0 |
| Pulsar X2H CrazyLight Medium | 21.6/40 | 35/40 | 15/40 | 3360 |
| Pulsar X2H CrazyLight Mini | 27.2/40 | 35/40 | 15/40 | 3990 |
| Pulsar X2N CrazyLight Medium | 20.7/40 | 30/40 | 15/40 | 3120 |
| Pulsar X2N CrazyLight Mini | 26.8/40 | 35/40 | 15/40 | 2940 |
| Pulsar X3 CrazyLight Medium | 18.8/40 | 25/40 | 15/40 | 720 |
| Pulsar X3 CrazyLight Mini | 14.6/40 | 25/40 | 10/40 | 2025 |
| Pulsar Xlite CrazyLight Medium | 20.4/40 | 30/40 | 15/40 | 5760 |
| Pulsar Xlite v4 Medium | — | — | — | 0 |
| Pulsar ZywOo The Chosen Mouse Gen.2 Medium | — | — | — | 0 |
| Pulsar ZywOo The Chosen Mouse Gen.3 Medium | — | — | — | 0 |
| Pulsar eS FS-1 | — | — | — | 0 |
| VXE Dragonfly X3 / X3 Pro / X3 Turbo | 19.4/40 | 30/40 | 10/40 | 1792 |
| Waizowl Cloud 3950 | 18.1/40 | 25/40 | 5/40 | 4440 |

## Ce qui manque, souris par souris (à trouver, jamais à inventer)

- **Sans aucune compatibilité de prise publiée (0 souris)** : jamais classables, donc jamais proposées, quel que soit le profil. Seule une publication du fabricant (ou une source tierce explicitement autorisée) peut les faire entrer.
- **Sans position de bosse publiée (8 souris)** : « à vérifier » dès que la prise utilise la bosse (Palm et Claw) ; sortent seulement en Fingertip.
  - Pulsar Feinmann F01 (`pulsar_feinmann_f01`)
  - Pulsar Susanto-X 2.0 Large (`pulsar_susanto_x_2_large`)
  - Pulsar Susanto-X 2.0 Medium (`pulsar_susanto_x_2_medium`)
  - Pulsar TenZ Signature Edition 2.0 Medium (`pulsar_tenz_signature_2_medium`)
  - Pulsar ZywOo The Chosen Mouse Gen.2 Medium (`pulsar_zywoo_chosen_gen2_medium`)
  - Pulsar ZywOo The Chosen Mouse Gen.3 Medium (`pulsar_zywoo_chosen_gen3_medium`)
  - Pulsar eS FS-1 (`pulsar_es_fs1`)
  - VXE Dragonfly X3 / X3 Pro / X3 Turbo (`vxe_x3`)
- **Sans hauteur de boutons documentée (53 souris)** : classées partiellement, donc désavantagées au classement (le critère manquant ne peut pas leur rapporter les points que les autres gagnent).

Compléter ces trois familles est la seule façon de faire sortir les souris listées plus haut ; aucune valeur ne peut être devinée. Depuis le 2026-10-12, les sources tierces sont autorisées pour les données que le fabricant ne publie pas.

