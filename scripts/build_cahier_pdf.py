"""Generate the French project brief; run with the bundled PDF Python runtime."""
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdfcanvas
from types import SimpleNamespace
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak,
    KeepTogether, Flowable,
)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output/pdf/RetainIQ_Cahier_des_charges.pdf'
OUT.parent.mkdir(parents=True, exist_ok=True)
FONT = Path('C:/Windows/Fonts')
for name, file in [('Arial', 'arial.ttf'), ('Arial-Bold', 'arialbd.ttf'), ('Arial-Italic', 'ariali.ttf')]:
    pdfmetrics.registerFont(TTFont(name, str(FONT / file)))
pdfmetrics.registerFontFamily('Arial', normal='Arial', bold='Arial-Bold', italic='Arial-Italic', boldItalic='Arial-Bold')

NAVY = colors.HexColor('#172238')
PURPLE = colors.HexColor('#6B50A3')
GRAY = colors.HexColor('#596476')
PALE = colors.HexColor('#F3F1F8')
LINE = colors.HexColor('#DFE2E9')
WIDTH = A4[0] - 88
styles = {
    'body': ParagraphStyle('Body', fontName='Arial', fontSize=10.2, leading=15.1, textColor=NAVY, spaceAfter=8),
    'small': ParagraphStyle('Small', fontName='Arial', fontSize=8.3, leading=12.1, textColor=GRAY, spaceAfter=5),
    'cell': ParagraphStyle('Cell', fontName='Arial', fontSize=8.9, leading=12.4, textColor=NAVY),
    'thead': ParagraphStyle('TableHeader', fontName='Arial-Bold', fontSize=8.6, leading=11.8, textColor=colors.white),
    'h1': ParagraphStyle('PageTitle', fontName='Arial-Bold', fontSize=23, leading=29, textColor=NAVY, spaceAfter=13),
    'h2': ParagraphStyle('Section', fontName='Arial-Bold', fontSize=12, leading=17, textColor=PURPLE, spaceBefore=13, spaceAfter=8, keepWithNext=True),
    'eyebrow': ParagraphStyle('Eyebrow', fontName='Arial-Bold', fontSize=8, leading=12, textColor=PURPLE, spaceAfter=12),
    'cover': ParagraphStyle('Cover', fontName='Arial-Bold', fontSize=34, leading=40, textColor=NAVY, spaceAfter=15),
    'lead': ParagraphStyle('Lead', fontName='Arial', fontSize=14, leading=21, textColor=GRAY, spaceAfter=18),
}
story = []


def p(text, style='body'):
    return Paragraph(text, styles[style])


def para(text, style='body'):
    story.append(p(text, style))


def heading(text):
    para(text, 'h2')


def title(number, text, subtitle=None):
    para(f'RETAINIQ / CAHIER DES CHARGES / {number:02d}', 'eyebrow')
    para(text, 'h1')
    if subtitle:
        para(subtitle)


def bullets(items):
    for item in items:
        story.append(Table([[p('-', 'body'), p(item)]], colWidths=[12, WIDTH - 12], style=TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 0), ('TOPPADDING', (0, 0), (-1, -1), 0),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
        ])))


def table(headers, rows, widths):
    data = [[p(value, 'thead') for value in headers]] + [[p(str(value), 'cell') for value in row] for row in rows]
    result = Table(data, colWidths=[WIDTH * value for value in widths], repeatRows=1, hAlign='LEFT')
    result.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), NAVY),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, PALE]),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 9), ('RIGHTPADDING', (0, 0), (-1, -1), 9),
        ('TOPPADDING', (0, 0), (-1, -1), 6), ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LINEBELOW', (0, 0), (-1, 0), .5, NAVY), ('LINEBELOW', (0, 1), (-1, -1), .4, LINE),
    ]))
    story.append(result)
    story.append(Spacer(1, 7))


def callout(label, text):
    item = Table([[p(label, 'h2')], [p(text)]], colWidths=[WIDTH])
    item.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), PALE), ('BOX', (0, 0), (-1, -1), .6, LINE),
        ('LEFTPADDING', (0, 0), (-1, -1), 14), ('RIGHTPADDING', (0, 0), (-1, -1), 14),
        ('TOPPADDING', (0, 0), (-1, 0), 9), ('BOTTOMPADDING', (0, 0), (-1, 0), 0),
        ('TOPPADDING', (0, 1), (-1, 1), 2), ('BOTTOMPADDING', (0, 1), (-1, 1), 10),
    ]))
    story.append(KeepTogether([item, Spacer(1, 12)]))


class Architecture(Flowable):
    def __init__(self):
        super().__init__()
        self.width, self.height = WIDTH, 232

    def draw(self):
        c = self.canv
        def box(x, y, w, h, label, detail, fill=PALE):
            c.setFillColor(fill); c.setStrokeColor(LINE)
            c.roundRect(x, y, w, h, 6, fill=1, stroke=1)
            c.setFillColor(NAVY); c.setFont('Arial-Bold', 9)
            c.drawCentredString(x + w / 2, y + h - 17, label)
            c.setFillColor(GRAY); c.setFont('Arial', 7.7)
            c.drawCentredString(x + w / 2, y + 11, detail)
        def arrow(points):
            c.setStrokeColor(PURPLE); c.setFillColor(PURPLE); c.setLineWidth(1.1)
            path = c.beginPath(); path.moveTo(*points[0])
            for point in points[1:]: path.lineTo(*point)
            c.drawPath(path)
            x, y = points[-1]; px, py = points[-2]
            tri = c.beginPath()
            if y < py: tri.moveTo(x, y); tri.lineTo(x - 3, y + 5); tri.lineTo(x + 3, y + 5)
            elif y > py: tri.moveTo(x, y); tri.lineTo(x - 3, y - 5); tri.lineTo(x + 3, y - 5)
            elif x > px: tri.moveTo(x, y); tri.lineTo(x - 5, y - 3); tri.lineTo(x - 5, y + 3)
            else: tri.moveTo(x, y); tri.lineTo(x + 5, y - 3); tri.lineTo(x + 5, y + 3)
            tri.close(); c.drawPath(tri, fill=1, stroke=0)
        box(0, 184, 205, 42, 'HISTORIQUE BATCH', 'Fichier CSV de cohortes étiquetées')
        box(WIDTH - 245, 184, 245, 42, 'FLUX CDC', 'PostgreSQL / Debezium / Kafka')
        arrow([(102, 184), (102, 158), (77, 158), (77, 134)])
        arrow([(WIDTH - 122, 184), (WIDTH - 122, 151), (77, 151), (77, 134)])
        c.setFillColor(GRAY); c.setFont('Arial', 7.4)
        c.drawString(119, 166, 'Spark batch')
        c.drawString(305, 157, 'Spark Structured Streaming')
        positions = [0, 176, WIDTH - 154]
        for x, label, detail in [(positions[0], 'BRONZE', 'Brut + provenance'), (positions[1], 'SILVER', 'Nettoyage + qualité'), (positions[2], 'GOLD', 'Cube + features + scores')]:
            box(x, 90, 154, 44, label, detail)
        arrow([(154, 112), (176, 112)])
        arrow([(330, 112), (WIDTH - 154, 112)])
        box(0, 12, 239, 43, 'SPARK MLLIB + MLFLOW', 'Entraînement, évaluation et suivi')
        box(WIDTH - 239, 12, 239, 43, 'API PYTHON + REACT / VITE', 'Données publiées via PostgreSQL')
        gold_center = WIDTH - 77
        arrow([(gold_center, 90), (gold_center, 72), (119, 72), (119, 55)])
        arrow([(gold_center, 90), (gold_center, 72), (WIDTH - 119, 72), (WIDTH - 119, 55)])


def page(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(LINE); canvas.setLineWidth(.6)
    canvas.line(44, A4[1] - 38, A4[0] - 44, A4[1] - 38)
    canvas.setFillColor(PURPLE); canvas.setFont('Arial-Bold', 8)
    canvas.drawString(44, A4[1] - 28, 'RETAINIQ')
    canvas.setFillColor(GRAY); canvas.setFont('Arial', 7.5)
    canvas.drawRightString(A4[0] - 44, A4[1] - 28, '12 décembre 2026 / Version 1.0')
    canvas.line(44, 40, A4[0] - 44, 40)
    canvas.drawString(44, 27, 'Projet Processus décisionnel BigData')
    canvas.drawRightString(A4[0] - 44, 27, f'Cahier des charges / {doc.page}')
    canvas.restoreState()


class BrandedCanvas(pdfcanvas.Canvas):
    def showPage(self):
        page(self, SimpleNamespace(page=self._pageNumber))
        super().showPage()


# PAGE 1 - The idea, without assuming the reader knows churn or the codebase.
para('PROPOSITION DE PROJET / DOCUMENT DE CADRAGE', 'eyebrow')
para('RetainIQ', 'cover')
para('Cahier des charges<br/>fonctionnel et technique', 'h1')
para('Prédire les résiliations d’abonnement et aider une équipe à prioriser ses actions de fidélisation.', 'lead')
callout('L’idée en une phrase', 'Construire une plateforme qui estime, pour chaque client, le risque de résilier dans les <b>30 prochains jours</b>, présente les signaux à examiner et classe les comptes à contacter selon une valeur de rétention simulée.')
heading('1. Contexte et problème métier')
para('Une entreprise par abonnement observe des départs de clients, appelés <b>churn</b>. Elle dispose d’un historique d’usage, de paiement et de support, mais ne peut pas contacter tous les abonnés. Elle a besoin d’un outil pour anticiper les départs et organiser une revue ciblée des comptes.')
heading('2. Objectifs du projet')
bullets([
    '<b>Prédire :</b> estimer la probabilité de résiliation à 30 jours.',
    '<b>Comprendre :</b> rendre visibles des signaux observables, comme une baisse d’usage ou un échec de paiement.',
    '<b>Décider :</b> proposer une liste de clients à examiner selon le risque et des hypothèses économiques explicites.',
    '<b>Démontrer :</b> relier une ingestion batch et un flux CDC à un lakehouse, au ML et à une application métier.',
])
heading('3. Utilisateurs et scénario de référence')
para('Le responsable fidélisation consulte la vue d’ensemble, ouvre la liste des clients, filtre une offre ou une région, puis examine la fiche d’un compte. Il exporte les observations utiles pour préparer une action. Un membre technique vérifie séparément la qualité des données, les résultats du modèle et l’état du pipeline.')
para('<b>Périmètre :</b> application locale de démonstration, données synthétiques réalistes et décision humaine. Aucun message, remise ou autre action commerciale n’est envoyé automatiquement.', 'small')

story.append(PageBreak())
# PAGE 2
title(2, 'Fonctionnalités et parcours', 'L’interface doit distinguer le pilotage métier, la gestion des clients et les outils techniques. Chaque écran possède sa propre adresse.')
table(['Écran', 'Fonction attendue'], [
    ('Vue d’ensemble', 'Afficher les clients analysés, les comptes à haut risque, les frais mensuels pondérés par le risque et les priorités de revue.'),
    ('Clients', 'Rechercher dans le portefeuille complet ; filtrer, trier, paginer et exporter les observations. Ouvrir la fiche d’un client.'),
    ('Analyses du churn', 'Comparer le risque par offre ou région et consulter les cohortes historiques, sans mélanger ces vues au tableau clients.'),
    ('Sources de données', 'Afficher la connexion, les métadonnées, la propriété des jeux de données, les schémas et la traçabilité.'),
    ('Fichiers CSV', 'Prévisualiser localement un CSV. Cet aperçu ne vaut ni ingestion dans le lakehouse ni calcul de prédictions.'),
    ('Modèle prédictif', 'Présenter le modèle publié, son seuil, le protocole de séparation temporelle et les métriques de test.'),
    ('Infrastructure', 'Vérifier les services et la dernière publication ; accéder à Airflow, MLflow et Grafana.'),
    ('Assistant analytique', 'Proposer des analyses guidées en français sur les clients, les segments, l’historique ou le modèle.'),
], [.25, .75])
heading('Exigences d’usage')
bullets([
    'Navigation latérale persistante ; pages distinctes ; prise en charge du retour navigateur et du rechargement.',
    'Recherche et pagination des clients côté serveur ; filtres cohérents avec les données exportées.',
    'Interface utilisable sur ordinateur et mobile ; états de chargement, erreurs et listes vides compréhensibles.',
    'Filtres avancés, schémas et détails techniques ouverts à la demande pour éviter une surcharge visuelle.',
])
para('<b>Limite de l’assistant :</b> il oriente vers des analyses prédéfinies en lecture seule. Il ne constitue pas un agent conversationnel généraliste et ne génère pas de SQL libre.', 'small')

story.append(PageBreak())
# PAGE 3
title(3, 'Données et prédiction', 'Question cible : « Le client va-t-il résilier dans les 30 jours suivant l’observation ? »')
heading('Sources et volumétrie')
para('Un CSV contient l’historique étiqueté. Une table PostgreSQL reçoit de nouvelles observations ; Debezium capte ces insertions et les publie dans Kafka. Le générateur produit <b>12 000 observations historiques</b> par défaut et un nouvel événement toutes les cinq secondes. Ces paramètres sont ajustables.')
para('Le volume de démonstration facilite l’exécution locale. Un essai à plus grande échelle, par exemple un million de lignes, devra être mesuré pour justifier l’usage du traitement distribué.', 'small')
table(['Variable disponible à l’observation', 'Utilité'], [
    ('Ancienneté du client', 'Durée de la relation avec le service.'),
    ('Frais mensuels', 'Montant de l’abonnement et hypothèse de valeur économique.'),
    ('Sessions sur les 30 derniers jours', 'Niveau d’engagement récent.'),
    ('Évolution de l’usage', 'Variation de l’activité par rapport à la période précédente.'),
    ('Demandes de support sur 30 jours', 'Difficultés ou interactions récentes.'),
    ('Échecs de paiement sur 30 jours', 'Incidents de facturation connus.'),
    ('Jours depuis la dernière connexion', 'Inactivité observée.'),
    ('Durée du contrat', 'Type d’engagement de l’abonnement.'),
    ('Renouvellement automatique', 'Activation ou non de cette option.'),
], [.54, .46])
heading('Apprentissage et évaluation')
para('Comparer au minimum une régression logistique et une forêt aléatoire <b>Spark MLlib</b>. Les informations futures et les identifiants ne doivent pas entrer dans le vecteur de features. Les labels ne sont utilisables qu’après leur maturation de 30 jours. Les observations récentes à scorer ont une cible inconnue.')
para('Séparer chronologiquement entraînement, validation et test, avec un embargo de 30 jours entre les fenêtres éligibles. Choisir le modèle par PR AUC de validation et son seuil sur la validation ; évaluer ensuite le modèle retenu sur le test. Rapporter ROC AUC, PR AUC, précision, rappel, F1, score de Brier et matrice de confusion, avec une référence simple.')
para('<b>Priorisation :</b> valeur simulée = probabilité de churn × succès supposé de rétention × frais mensuels × marge × durée retenue − coût du contact. Les signaux sont des règles de revue ; ils ne prouvent pas une cause ni l’efficacité d’une offre.', 'small')

story.append(PageBreak())
# PAGE 4
title(4, 'Architecture Big Data', 'Choix : architecture Lambda organisée en médaillon, avec un historique batch et un chemin d’ingestion temps réel réconciliés.')
story.append(Architecture())
para('Les deux chemins rejoignent Bronze, puis la même logique Silver/Gold. MLlib écrit les scores dans Gold ; les indicateurs et prédictions sont publiés dans PostgreSQL pour l’API. Airflow orchestre les traitements, tandis que Prometheus et Grafana suivent l’activité.', 'small')
table(['Bloc', 'Technologies et rôle'], [
    ('Ingestion', 'PostgreSQL, Debezium / Kafka Connect, Kafka et Spark Structured Streaming ; CSV pour l’historique.'),
    ('Bronze', 'Delta Lake : données brutes, source, horodatage d’ingestion et métadonnées Kafka.'),
    ('Silver', 'Spark et Great Expectations : typage, contrôles, déduplication et quarantaine des lignes invalides.'),
    ('Gold et analytique', 'Features ML, prédictions et cube par date, offre et région ; agrégations Spark.'),
    ('ML et orchestration', 'Spark MLlib, MLflow et DAG Airflow : entraînement, métriques, artefacts et publication.'),
    ('Restitution et catalogue', 'API Python en lecture seule, React / Vite et catalogue de métadonnées versionné.'),
    ('Monitoring', 'Exporteur de métriques, Prometheus et Grafana : volumes, fraîcheur, rejets et disponibilité.'),
], [.25, .75])
heading('Cadences et ressources de démonstration')
para('Ingestion streaming visée : un micro-batch toutes les 10 secondes. Publication métier : déclenchement toutes les cinq minutes, auquel s’ajoute le temps de traitement. Monitoring : actualisation toutes les cinq secondes. Ces cadences ne garantissent pas un score instantané pour chaque événement.')
para('Déploiement local Docker Compose ; ressources recommandées : 4 cœurs, 12 à 16 Go de RAM et environ 30 Go libres. Le prototype utilise Spark en mode local : une exécution multi-machines et un benchmark restent à démontrer.', 'small')

story.append(PageBreak())
# PAGE 5
title(5, 'Qualité, gouvernance et validation')
heading('Contrôles de qualité et fiabilité')
bullets([
    'Vérifier les identifiants, les dates, les valeurs numériques et les domaines autorisés ; exclure les observations invalides du jeu exploitable.',
    'Dédupliquer les snapshots identiques. Un même identifiant avec des contenus incompatibles doit faire échouer le contrôle.',
    'Conserver les rejets en quarantaine et produire un rapport Great Expectations avant publication Silver.',
    'Conserver les checkpoints et la provenance ; permettre le retraitement et éviter la duplication des données publiées.',
])
heading('Gouvernance et protection des données')
para('La démonstration utilise des identifiants et comportements fictifs, sans noms ni coordonnées personnelles. Le catalogue doit renseigner propriétaire, schéma, couche, traçabilité et objectifs de conservation. L’API de restitution utilise un rôle SQL en lecture seule et des requêtes paramétrées ; les interfaces locales sont limitées à localhost.')
para('Avant tout usage de données réelles, une revue de la sécurité et de la protection des données est nécessaire avec les responsables concernés. L’authentification, l’audit des accès et l’effacement couvrant les versions historiques, modèles et sauvegardes restent des travaux de production. Les politiques documentées ne valent pas une conformité RGPD démontrée.', 'small')
heading('Critères de recette')
table(['ID', 'Résultat vérifiable attendu'], [
    ('R1', 'Un événement inséré dans PostgreSQL apparaît dans Kafka puis dans Delta Bronze, avec sa provenance.'),
    ('R2', 'Une ligne volontairement invalide est mise en quarantaine et n’apparaît pas dans les prédictions publiées.'),
    ('R3', 'Le retraitement d’un même snapshot ne duplique pas l’observation dans les données de restitution.'),
    ('R4', 'Le DAG Airflow termine la chaîne ; les expériences, métriques et artefacts du modèle sont consultables dans MLflow.'),
    ('R5', 'Le rapport ML démontre la séparation temporelle, la maturation des labels, la comparaison des modèles et du baseline.'),
    ('R6', 'Les pages sont distinctes ; recherche globale, tri, pagination, filtres, export et fiches clients fonctionnent sur données publiées.'),
    ('R7', 'Grafana expose la fraîcheur et les volumes ; le catalogue montre les métadonnées et la traçabilité.'),
    ('R8', 'La démonstration documente ressources, durées, limites et comportement à plus grande échelle.'),
], [.09, .91])

story.append(PageBreak())
# PAGE 6
title(6, 'Organisation et livrables')
heading('Répartition proposée pour un trinôme')
table(['Rôle', 'Responsabilités principales'], [
    ('Membre A', 'Génération / sources, CDC, Kafka, Bronze / Silver, contrôles de qualité et quarantaine.'),
    ('Membre B', 'Cube analytique, features, modèles MLlib, validation temporelle et interprétation des résultats.'),
    ('Membre C', 'Airflow, MLflow, API et React, monitoring, catalogue et gouvernance.'),
], [.2, .8])
para('La répartition doit être adaptée aux compétences du groupe. Les tests d’intégration, la documentation et la soutenance sont préparés ensemble ; chaque contribution effective est consignée.', 'small')
heading('Planning indicatif, à ajuster au prototype existant')
table(['Étape', 'Travail de groupe'], [
    ('1. Cadrage', 'Valider le sujet, définir le churn, préciser les sources et répartir les rôles.'),
    ('2. Chaîne de données', 'Reprendre les flux, vérifier les couches Delta et démontrer les règles de qualité.'),
    ('3. ML et produit', 'Rejouer les expériences, vérifier l’évaluation et valider les parcours de l’application.'),
    ('4. Recette', 'Mesurer le passage à l’échelle, compléter les preuves, finaliser les livrables et répéter la démonstration.'),
], [.23, .77])
heading('Livrables attendus')
bullets([
    'Dépôt Git : code, README, Docker Compose, configuration, tests et script de génération des données.',
    'Rapport technique de 15 à 20 pages : problématique, architecture, résultats réels des essais, gouvernance et limites.',
    'Support de soutenance de 10 à 15 diapositives et démonstration de bout en bout.',
    'Fiche de contribution individuelle et fiche de proposition du sujet pour validation pédagogique.',
])
heading('État de départ et évolutions')
para('Un prototype local existe déjà : pipeline batch / CDC, couches Delta, contrôles de qualité, entraînement MLlib, suivi MLflow, Airflow, application React avec navigation latérale, API et monitoring. Il utilise des données synthétiques et doit être repris et validé par le groupe.')
para('Restent notamment à compléter : benchmark de volume, livrables académiques finaux, contributions nominatives et validation du sujet. Les évolutions possibles sont la distinction churn volontaire / incidents de paiement, le suivi de dérive, les traitements incrémentaux et l’évaluation de campagnes. L’uplift ou la recommandation d’offres exigeraient des résultats d’intervention adaptés.', 'small')
para('<b>Décision de lancement :</b> confirmer le périmètre, les ressources et les rôles avec le groupe ; faire valider le sujet et son originalité par l’enseignant. Référentiel : consignes du projet « Processus décisionnel BigData » fournies et cadrage du prototype RetainIQ.', 'small')

document = SimpleDocTemplate(str(OUT), pagesize=A4, rightMargin=44, leftMargin=44,
    topMargin=59, bottomMargin=55, title='RetainIQ - Cahier des charges fonctionnel et technique',
    author='Projet RetainIQ', subject='Prédiction du churn et aide à la fidélisation',
    pageCompression=1)
document.build(story, canvasmaker=BrandedCanvas)
print(OUT)
