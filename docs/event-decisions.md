# Journal des décisions d’événements

`data/event-decisions.json` est le journal versionné des décisions prises à l’ingestion et à la publication. Chaque entrée représente un événement brut de l’API observé après le watermark précédent et conserve son identifiant source, sa date, son titre, sa catégorie, son tier, son nombre d’éditeurs, la décision d’ingestion (`kept` ou `discarded`), l’importance retenue le cas échéant et le motif. Après le calcul v3, `publicationDecision` indique `published`, `withheld`, `pending` ou `not_evaluated` séparément de la décision d’ingestion.

Le watermark `through` est la date et l’heure du dernier événement source observé. `since` marque le début de la période couverte par le journal. Le collecteur met à jour les décisions des identifiants déjà consignés et ajoute les nouveaux identifiants. `scripts/analyze-point-shift.py` enregistre ensuite si un effet v3 a été publié ou retenu. Le flux normalisé `data/incoming/events.json` reste un export ignoré par Git ; le journal permet de revoir les décisions y compris pour les événements éliminés avant ce flux.

Pour une collecte légère sans résolution des liens Google News :

```sh
EVENTS_SKIP_ENRICHMENT=true npm run data:collect
```
