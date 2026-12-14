"""Draw the Lambda + medallion architecture figure used in the report and slides."""
import sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/figures/architecture.png")
fig, ax = plt.subplots(figsize=(16, 9), dpi=150)
ax.set_xlim(0, 160); ax.set_ylim(0, 90); ax.axis("off")
C = dict(src="#E8EEF7", ing="#FDEBD3", bronze="#E9C9A5", silver="#DADDE3", gold="#F6E3A1",
         ml="#DCEFD9", serve="#E4DDF4", ops="#F3D9DE", edge="#3A3F4B")

def box(x, y, w, h, text, color, size=10, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2", fc=color, ec=C["edge"], lw=1.1))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=size, fontweight="bold" if bold else "normal", wrap=True)

def arrow(a, b, color="#3A3F4B", style="-|>", ls="-", rad=0.0):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle=style, mutation_scale=14, color=color, lw=1.4, linestyle=ls,
                                 connectionstyle=f"arc3,rad={rad}"))

def band(x, w, label, color):
    ax.add_patch(FancyBboxPatch((x, 6), w, 74, boxstyle="round,pad=0.2,rounding_size=2", fc=color, ec="none", alpha=0.35))
    ax.text(x + w / 2, 77, label, ha="center", fontsize=12, fontweight="bold")

ax.text(80, 86, "RetainIQ — architecture Lambda organisée en médaillon (Delta Lake)", ha="center", fontsize=16, fontweight="bold")
band(1, 30, "Sources", C["src"]); band(33, 22, "Ingestion", C["ing"])
band(57, 18, "Bronze", C["bronze"]); band(77, 20, "Silver", C["silver"]); band(99, 22, "Gold", C["gold"])
band(123, 36, "Service & restitution", C["serve"])

# batch path (top) and speed path (bottom)
ax.text(2, 66, "Chemin BATCH", fontsize=10, fontweight="bold", color="#8A4B00")
ax.text(2, 40, "Chemin SPEED (temps réel)", fontsize=10, fontweight="bold", color="#0B5394")
box(3, 54, 26, 10, "Historique CSV\n12 000 clients étiquetés\n(générateur seed 42)", "white", 9)
box(3, 16, 26, 12, "PostgreSQL\ncustomer_snapshots\n(1 insertion / 5 s)", "white", 9)
box(35, 54, 18, 10, "Spark batch\nmerge Delta\n(hash SHA-256)", "white", 9)
box(35, 30, 18, 9, "Debezium\nKafka Connect\n(pgoutput)", "white", 9)
box(35, 16, 18, 9, "Kafka\nrétention 7 j", "white", 9)
box(35, 4.5, 18, 7, "Spark Structured\nStreaming (10 s)", "white", 8.5)
box(59, 54, 14, 10, "bronze/history\nbrut + source\n+ ingested_at", "white", 8.5)
box(59, 16, 14, 10, "bronze/cdc\nenveloppe +\noffset Kafka", "white", 8.5)
box(79, 40, 16, 14, "Contrôles de type\n+ quarantaine\n+ Great\nExpectations", "white", 8.5)
box(79, 22, 16, 9, "silver/snapshots\ndédupliqué, typé", "white", 8.5)
box(101, 60, 18, 8, "gold/features\n(features ML)", "white", 8.5)
box(101, 47, 18, 9, "gold/cube +\ncube_olap\n(Spark SQL CUBE)", "white", 8.5)
box(101, 34, 18, 9, "gold/lambda_\nreconciliation\n(batch ↔ speed)", "white", 8.5)
box(101, 18, 18, 9, "gold/predictions\n(scores calibrés)", "white", 8.5)
box(125, 60, 15, 9, "Spark MLlib\nLR · RF · GBT", C["ml"], 9)
box(142, 60, 15, 9, "MLflow\nsuivi + modèles", C["ml"], 9)
box(125, 44, 15, 9, "PostgreSQL\nserving", "white", 9)
box(142, 44, 15, 9, "API Python\n+ React\n(dashboard)", "white", 9)
box(125, 28, 15, 9, "Exporter\nPrometheus", C["ops"], 9)
box(142, 28, 15, 9, "Grafana\n(temps réel, 5 s)", C["ops"], 9)
box(125, 8, 32, 13, "Airflow (DAG toutes les 5 min)\ngenerate → ingest → quality → gold\n→ drift → train? → score → publish", C["ops"], 8.5)

arrow((29, 59), (35, 59), "#8A4B00"); arrow((53, 59), (59, 59), "#8A4B00")
arrow((16, 28), (35, 34.5), "#0B5394"); arrow((44, 30), (44, 25), "#0B5394"); arrow((44, 16), (44, 11.5), "#0B5394")
arrow((53, 8), (66, 16), "#0B5394", rad=0.2)
arrow((73, 59), (82, 54), "#8A4B00"); arrow((73, 21), (82, 40), "#0B5394")
arrow((87, 40), (87, 31))
arrow((95, 27), (101, 64), rad=-0.15); arrow((95, 27), (101, 51)); arrow((95, 27), (101, 38))
arrow((119, 64), (125, 64)); arrow((140, 64.5), (142, 64.5))
arrow((132, 60), (110, 27), rad=-0.1)
arrow((119, 22), (125, 46)); arrow((119, 51), (125, 49)); arrow((140, 48.5), (142, 48.5))
arrow((132, 44), (132, 37)); arrow((140, 32.5), (142, 32.5))
ax.text(80, 1.5, "Les deux chemins partagent une seule implémentation Silver/Gold : la réconciliation est mesurée dans gold/lambda_reconciliation et exposée à Grafana.",
        ha="center", fontsize=9.5, style="italic")
OUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT, bbox_inches="tight", facecolor="white")
print(OUT)
