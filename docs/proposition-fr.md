# Fiche de proposition — RetainIQ

**Titre :** Plateforme décisionnelle de prédiction du churn et de priorisation des actions de fidélisation.

**Problème métier.** Un service par abonnement souhaite repérer les clients susceptibles de résilier dans les 30 prochains jours. L'équipe de fidélisation dispose d'une capacité de contact limitée : le projet classe les comptes selon leur risque et une valeur économique simulée, puis présente les signaux observables à examiner.

**Sources et volumétrie.** Historique CSV synthétique reproductible : 12 000 observations par défaut, paramétrable à un million ou davantage pour l'étude de passage à l'échelle. Flux PostgreSQL de nouvelles observations, capturé par Debezium/Kafka Connect vers Kafka ; cadence de démonstration : une observation toutes les cinq secondes. Les identifiants et comportements sont fictifs. Un benchmark doit justifier l'usage du traitement distribué au volume retenu.

**Architecture Lambda en médaillon.** Le chemin batch charge l'historique étiqueté ; le chemin temps réel capte les événements CDC. Les données brutes arrivent dans Delta Bronze, passent les contrôles et la déduplication en Silver, puis alimentent les features et le cube Gold. Une logique Silver/Gold commune réconcilie les chemins. La limite principale est le retraitement complet de Silver/Gold à chaque cycle local ; une évolution incrémentale est prévue pour de grands volumes.

**Question prédictive et indicateurs.** Estimer P(résiliation dans les 30 jours | informations disponibles à la date d'observation). Comparer régression logistique et forêt aléatoire Spark MLlib avec validation temporelle et embargo de 30 jours. Mesurer PR AUC, ROC AUC, précision, rappel, F1, Brier et matrice de confusion. Restituer le risque par formule/région, les frais mensuels pondérés par le risque, la file de contact et la fraîcheur du pipeline. Le bénéfice de rétention est un scénario explicite, pas un effet causal mesuré.

**Stack.** Docker Compose, PostgreSQL, Debezium/Kafka Connect, Kafka, Spark, Delta Lake, Great Expectations, Airflow, MLflow, React/Vite, API Python en lecture seule, Prometheus, Grafana ; catalogue de métadonnées versionné et consultable dans le dashboard.

**Gouvernance.** Données exclusivement synthétiques, absence de noms/emails/téléphones, rôles SQL de lecture pour la restitution, interfaces limitées à localhost, politiques de conservation documentées. Toute utilisation réelle nécessite une revue des accès, de la base légale, de la conservation, des droits des personnes et des risques du profilage.

**Répartition proposée.** Membre A : ingestion, lakehouse, qualité. Membre B : analytics, features, ML et évaluation. Membre C : orchestration, visualisation, monitoring et gouvernance. Remplacer par les noms et contributions effectives.

**Validation pédagogique :** à obtenir auprès de l'enseignant ; vérifier également l'absence de doublon avec les autres trinômes.

