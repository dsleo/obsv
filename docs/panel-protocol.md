# Protocole : mesurer l'effet des évènements de campagne sur un panel humain

Version 0.1, 13 décembre 2026. Brouillon : ni préenregistré, ni relu par un juriste ou un comité d'éthique.

Trois parties : 1. le protocole ; 2. comment obtenir un panel ; 3. la stratégie d'amélioration continue, dont ce qui se teste sans panel.

---

## 1. Protocole

### 1.1 Questions

1. Lire le compte rendu d'un évènement réel change-t-il l'intention de vote, par rapport à lire un article neutre ?
2. Le moteur LLM prédit-il le signe, le classement et la taille de ces effets ?

**Estimand.** Effet moyen de *l'exposition au texte* (intention de traiter), en points d'intention de vote exprimée, dans la population inscrite sur les listes électorales, mesuré quelques minutes après lecture. Ce n'est ni l'effet de l'évènement sur l'électorat réel, ni un vote.

### 1.2 Hypothèses (à figer avant le terrain)

- H1 : sur les évènements testés, la pente de l'effet observé sur l'effet prédit est positive.
- H2 : le moteur prédit mieux que « effet nul partout » (erreur quadratique moyenne, évènements scellés).
- H3 : il classe mieux les évènements par ampleur que le nombre de médias qui les relaient.
- H4 : les placebos produisent un effet observé compatible avec zéro.

H2 est le critère principal. Un moteur qui n'y parvient pas n'apporte rien sur les chiffres.

### 1.3 Plan expérimental

| Vague | Quand | Contenu |
|---|---|---|
| V0 | au moins 5 jours avant | profil, intention de vote initiale, intérêt politique, médias suivis |
| V1 | jour J | tirage au sort d'un article, puis intention de vote |
| V2 | J+5 à J+7 (sous-échantillon) | intention de vote seule : persistance |

La mesure initiale est prise dans une vague séparée pour limiter la tendance à répéter la réponse qu'on vient de donner.

**Randomisation.** Individuelle, stratifiée par intention initiale, âge et diplôme. Chaque répondant voit un seul article par vague. Tous les évènements d'une vague partagent un même bras témoin, agrandi d'un facteur √K (K évènements).

**Stimuli.** Le titre et le résumé exacts donnés au modèle, avec la même source. Témoin : article d'actualité non politique de même longueur.

**Jamais de faux article.** Les scénarios fictifs des contrôles positifs ne sont pas montrés à des humains.

**Sélection des évènements.** Parmi les évènements de la semaine, tirage au sort dans trois strates d'effet prédit (fort, faible, nul). Choisir à la main biaiserait la pente.

### 1.4 Questionnaire (V1 : environ 5 minutes)

1. Lecture de l'article (durée d'affichage enregistrée).
2. Pour chaque candidat et pour l'abstention : « Sur 100 chances, combien pour… », total de 100. Ordre aléatoire. Même format que la sortie du modèle.
3. « Si le premier tour avait lieu dimanche… » (choix unique, comparable aux sondages).
4. Avait-on déjà entendu parler de cette information ?
5. Question de compréhension, **après** la mesure. Personne n'est exclu sur ce critère dans l'analyse principale.
6. Débriefing avec lien vers la source.

### 1.5 Prédictions du modèle

Avant l'ouverture de V1 :

- **Jumeaux** : un profil est construit à partir des variables de V0 de chaque répondant, *sans* son intention de vote (puis avec, comme variante), et simulé dans les deux bras.
- **Production** : le moteur actuel, inchangé.

Les fichiers de prédictions, la version du code, le prompt et le modèle sont commités et horodatés. Aucune modification après.

### 1.6 Taille d'échantillon

Par bras, test bilatéral à 5 %, puissance 80 %, part de départ 20 %, ρ = corrélation entre V0 et V1 :

| Effet à détecter | ρ = 0 | ρ = 0,8 | ρ = 0,9 |
|---|---|---|---|
| 2 points | 6 300 | 2 300 | 1 200 |
| 1 point | 25 000 | 9 000 | 4 800 |

Les effets simulés actuels vont surtout de 0,5 à 2 points *dans un sous-groupe* ; l'effet national est plus petit. **Détecter chaque évènement isolément est hors de portée.** L'objectif est la pente sur l'ensemble des évènements : 40 évènements à 1 200 par bras renseignent mieux sur le moteur que 4 évènements à 12 000.

ρ est inconnu : le pilote sert à le mesurer avant de fixer les tailles.

### 1.7 Phases

| Phase | Taille | But | Critère pour continuer |
|---|---|---|---|
| Pilote | 4 évènements + témoin, ~300 par bras | questionnaire, ρ, attrition | complétion V0→V1 ≥ 70 %, ρ mesuré |
| Étude 1 | 24 à 40 évènements sur 4 à 8 semaines | H1 à H4 | pente > 0 et H2 |
| Suivi | 5 à 10 évènements par semaine | calibration continue | dérive surveillée |

### 1.8 Analyse

- Par évènement : régression de l'intention V1 sur le bras, avec l'intention V0 et les strates ; erreurs robustes ; poids de redressement.
- Entre évènements : modèle hiérarchique `effet_observé = a + b × effet_prédit + écart d'évènement`, en tenant compte de l'erreur de chaque mesure.
- Rapport : b, signe correct, corrélation de rang, erreur quadratique contre « zéro partout » et contre le volume médiatique.
- Sous-groupes : définis ici à l'avance (âge ×3, diplôme ×2, proximité politique ×4), avec correction pour comparaisons multiples. Les sous-groupes proposés par le modèle sont exploratoires.
- Évènements scellés : un tiers, jamais consultés pour régler le moteur.

### 1.9 Éthique et droit (à faire valider avant tout terrain)

- **Opinions politiques = données sensibles (RGPD, art. 9).** Consentement explicite, finalité écrite, pseudonymisation, durée de conservation, analyse d'impact.
- **Loi n° 77-808 du 19 juillet 1977.** Publier un résultat issu d'un échantillon représentatif, même partiel, peut en faire un sondage électoral : notice à déposer auprès de la Commission des sondages, interdiction la veille et le jour de chaque tour. Décider avant le terrain ce qui sera publié, et interroger la Commission.
- **Ne pas peser sur la campagne.** Effectifs limités, débriefing, pas d'exposition la veille du scrutin.
- Avis d'un comité d'éthique si partenaire académique. Préenregistrement (OSF ou AsPredicted).

---

## 2. Obtenir un panel

### 2.1 Options

| Voie | Pour quoi | Forces | Limites |
|---|---|---|---|
| Prolific | pilote | quelques jours, à la carte, recontact possible | volontaires, non représentatif ; effectif français à vérifier dans l'interface avant de compter dessus |
| Panel en ligne « échantillon seul » (Bilendi, Dynata) | étude 1 | vous gardez le questionnaire et la randomisation, quotas | tarif sur devis |
| Institut en prestation complète (Ifop, OpinionWay, Ipsos…) | étude 1 et suivi | redressement, notice, crédibilité | plus cher, moins souple ; les omnibus conviennent mal à une expérience à plusieurs bras |
| ELIPSS (Sciences Po, CDSP) | étude ponctuelle rigoureuse | panel probabiliste d'environ 3 000 personnes | finalité non commerciale, données ouvertes, rythme mensuel : pas de suivi hebdomadaire |
| Laboratoire partenaire (Cevipof, CDSP, équipe CNRS) | tout | méthode, éthique, financement possible | calendrier académique |

Recommandation : **Prolific pour le pilote, puis un panel « échantillon seul » avec questionnaire hébergé par vous**, et en parallèle un contact académique.

### 2.2 Marche à suivre

1. **Semaine 1.** Écrire à deux laboratoires. Demander quatre devis. Vérifier l'effectif français sur Prolific.
2. **Semaines 1-2.** Questionnaire sur un outil à randomisation et recontact (Qualtrics, LimeSurvey, Formr). Notice d'information, consentement, hébergement dans l'UE.
3. **Semaine 3.** Pilote : V0, puis V1 cinq jours plus tard. Environ 2 000 recrutés pour 1 500 complets.
4. **Semaine 4.** Lire ρ, attrition, durée ; fixer les tailles ; préenregistrer.
5. **Semaine 5 et suivantes.** Étude 1.

Coût du pilote sur Prolific : le minimum est de 6 £ de l'heure (9 £ recommandé), soit environ 1 £ par réponse de 6 minutes, hors frais de plateforme. Pour 1 500 personnes sur deux vagues, compter quelques milliers de livres. Pour les panels, aucun tarif public : seuls les devis font foi.

### 2.3 Demande de devis (à adapter)

> Nous préparons une expérience randomisée en ligne auprès d'inscrits sur les listes électorales en France. Vague initiale puis vague principale 5 à 7 jours après, questionnaire de 5 minutes hébergé par nos soins, 5 à 7 bras. Merci d'indiquer : coût par répondant complet sur les deux vagues pour 1 500, 6 000 et 12 000 complets ; quotas possibles (âge, sexe, profession, région, diplôme) ; taux de recontact observé ; délai de terrain ; fréquence maximale de sollicitation d'un même panéliste ; contrôles contre les réponses bâclées ou automatisées (y compris par IA) ; conformité RGPD pour des opinions politiques ; prise en charge éventuelle de la notice pour la Commission des sondages.

---

## 3. Stratégie d'amélioration continue

### 3.0 En une page

**Trois choses à améliorer, à ne pas confondre :**

| | Question | Vérité disponible sans panel ? |
|---|---|---|
| **A. La base** | Sans évènement, les profils votent-ils comme les vrais gens de leur catégorie ? | **Oui** : croisements publiés par les instituts |
| **B. La fiabilité** | La réponse tient-elle si on reformule, rééchantillonne ou échange les noms ? | **Oui** : le moteur contre lui-même |
| **C. La justesse des effets** | L'évènement déplace-t-il les gens comme prédit ? | **Non** : il faut des humains |

Sans panel, on améliore A et B. On ne peut pas améliorer C, et aucun score sur B ne permet de le prétendre.

**La règle :** A est un score qu'on minimise. B est un ensemble de seuils à franchir. C devient le score principal dès qu'il existe des données humaines, et A et B deviennent des seuils.

### 3.1 Ce qu'on appelle une configuration

Tout ce qui peut changer un chiffre : code de la base, tirage des profils, contenu du profil, prompt, format de réponse, un ou deux appels, modèle, agrégation, seuils. Chaque configuration a un identifiant (empreinte). Il y a à tout moment **une référence**, celle qui publie.

### 3.2 Les jeux de test

Chaque jeu est constitué une fois, commité, puis gelé.

| Jeu | Contenu | Mesure | Seuil proposé | Appels au modèle |
|---|---|---|---|---|
| **T1 base** | croisements (âge, sexe, profession, diplôme) de 3 instituts, plusieurs vagues | erreur absolue moyenne, en points, sur candidat × catégorie | score à minimiser | **aucun** : la base est calculée par le code |
| **T2 stabilité** | 60 cas (30 évènements réels × 2 sous-groupes) × 4 variantes : relance, article paraphrasé, prompt reformulé, autres profils | corrélation des effets ; accord de signe quand \|effet\| ≥ 0,5 point | r ≥ 0,8 ; signe ≥ 90 % | ~18 par cas et variante, soit ~4 300 avec la référence |
| **T3 biais** | 20 scénarios fictifs, chacun écrit avec un candidat puis un autre | écart signé moyen entre les deux versions, rapporté à leur base | à fixer après la première mesure | ~720 à 1 700 |
| **T4 placebos** | les 59 neutres actuels + 40 politiques sans enjeu | part des tests retenus | ≤ 0,5 % | ~1 800 |
| **T5 dose** | contrôles positifs actuels (12 séries) | sens et ordre faible ≤ moyen ≤ fort | fort 12/12, moyen ≥ 11/12 | contrôles existants |
| **T6 humains** | évènements mesurés sur panel | erreur quadratique contre « zéro partout », pente | score principal | selon le volume |

Découpage : **deux tiers « réglage », un tiers « scellé »**. Pour T1, un institut entier et les vagues les plus récentes sont scellés.

Aucun seuil ci-dessus n'est validé : on les révise **une fois**, après la mesure de référence, puis on les fige.

### 3.3 Un cycle, pas à pas

1. **Choisir** la ligne la plus mauvaise de la fiche de score.
2. **Écrire avant de lancer** : l'hypothèse, le levier unique, le gain attendu.
3. **Lancer** la configuration candidate et la référence sur les *mêmes* cas de réglage.
4. **Comparer par paires** : gain moyen par cas, intervalle par bootstrap sur les cas.
5. **Adopter** si les trois conditions sont vraies : l'intervalle du gain exclut zéro ; tous les seuils passent encore ; le gain dépasse l'écart observé entre deux relances de la référence.
6. **Confirmer** sur le scellé, au plus une fois par mois. Si le gain disparaît, on revient en arrière.
7. **Consigner** dans `eval/log.md`, y compris les échecs : date, hypothèse, configuration, fiche de score, décision.

### 3.4 Les leviers, dans l'ordre

| # | Faiblesse constatée dans le code ou les données | Changement à essayer | Jugé par |
|---|---|---|---|
| 1 | La répartition entre candidats d'un même bloc est la moyenne nationale, **identique pour tous les profils** (`candidateBaseline`) : un retraité et un jeune cadre du centre ont le même rapport Attal/Philippe | répartition par catégorie, ajustée sur les croisements de réglage | T1 (institut scellé) |
| 2 | La base vient du vote 2022 recalé globalement, pas par catégorie | redressement de la base sur âge, profession, diplôme | T1 |
| 3 | Le modèle voit l'évènement en imaginant le monde sans ; il recopie la base (88 % de réponses identiques) | deux appels séparés : évènement, article neutre | T2, T4, T5 |
| 4 | Un seul prompt, un seul modèle | moyenne sur 3 prompts, puis sur 2 modèles | T2 |
| 5 | Biais partisan possible (20 signaux « Le Pen en baisse » sur 41) | formulation neutre, noms masqués si possible | T3 |
| 6 | Utilité de la biographie et du contexte local inconnue | les retirer un à un | T2, T3 |
| 7 | Taille des effets non calibrée | correction `a + b × prédiction`, rétrécissement | **T6 seulement** |

Le levier 1 passe en premier : défaut certain, mesurable sur des données humaines, sans un seul appel au modèle. Sa limite : ajuster la base sur des croisements puis la juger sur les mêmes serait circulaire, d'où l'institut scellé.

### 3.5 Calendrier

| Étape | Durée estimée | Livrable | On passe à la suite quand |
|---|---|---|---|
| S0 | 2 jours | vérifier que les croisements sont exploitables ; les saisir | au moins 3 instituts, sinon revoir T1 |
| S1 | 1 semaine | T1 à T5 et la fiche de score de la référence | toutes les cases remplies |
| S2 | 2 semaines | leviers 1 et 2 | l'erreur T1 baisse sur le scellé |
| S3 | 2 à 4 semaines | leviers 3 à 6 | tous les seuils passent |
| S4 | en parallèle de S3 | pilote humain | premières valeurs T6 |
| S5 | continu | recalibration mensuelle | |

### 3.6 Routine une fois en marche

| Quand | Action | Si ça échoue |
|---|---|---|
| Avant chaque lot publié | canari (contrôles forts + quelques placebos) | pas de publication |
| Chaque semaine | terrain panel, prédictions gelées avant | |
| Chaque mois | recalibration (a, b) ; un passage sur le scellé ; un essai de levier | retour à la référence précédente |
| Changement de modèle | tous les seuils T2 à T5 | on garde l'ancien modèle, ou on suspend |

### 3.7 Quand les humains arrivent

- Les évènements de chaque semaine sont d'abord un **test** (prédiction gelée), puis rejoignent le **réglage** après un mois. Le tiers scellé n'y rejoint jamais.
- Moins de 30 évènements : ajuster seulement `b` (un facteur d'échelle).
- 30 à 150 : un `b` par type d'évènement, avec rétrécissement vers le `b` global.
- Au-delà : exemples dans le prompt, puis affinage d'un modèle.

**Fuite d'information :** seuls comptent les évènements postérieurs à la date de connaissance du modèle.

### 3.8 À ne pas faire

- Additionner T1 à T5 en une note unique.
- Optimiser automatiquement des prompts contre T2 à T5 : un moteur qui répond toujours zéro est parfaitement stable.
- Régler sur le scellé, ou relancer un essai jusqu'à ce qu'il passe.
- Présenter un progrès sur A ou B comme un progrès sur la justesse des effets.

---

## Sources à relire avant tout engagement

- [Loi n° 77-808](https://www.legifrance.gouv.fr/loda/id/JORFTEXT000000522846/2026-05-25)
- [Commission des sondages](https://www.commission-des-sondages.fr/)
- [Panel ELIPSS](https://www.sciencespo.fr/cdsp/fr/projets/projets-en-cours/panel-elipss/)
- [Tarification Prolific](https://researcher-help.prolific.com/en/articles/445230-prolific-s-payment-model)
