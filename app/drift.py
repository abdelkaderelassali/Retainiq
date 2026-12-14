import json
import os
from datetime import datetime, timezone
from pathlib import Path
from pyspark.ml import PipelineModel
from pyspark.sql import functions as F
from app.config import LAKE, FEATURES
from app.ml_diagnostics import psi
from app.model import probabilities


def run(spark):
    report_path = Path(f"{LAKE}/reports/drift.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    champion = Path(f"{LAKE}/models/champion.json")
    if not champion.exists():
        result = {"status": "no_reference", "retrain_recommended": True, "metrics": []}
    else:
        model = json.loads(champion.read_text())
        reference = model.get("drift_reference")
        if not reference:
            result = {"status": "no_reference", "retrain_recommended": True, "metrics": []}
        else:
            features = spark.read.format("delta").load(f"{LAKE}/gold/features")
            labeled_count = features.filter("label_mature AND churn_30d IS NOT NULL").count()
            live = features.filter("churn_30d IS NULL")
            scored = probabilities(PipelineModel.load(model["path"]).transform(live), model.get("calibration")).withColumn("score", F.col("p")).cache()
            count = scored.count()
            expressions = []
            for name in FEATURES + ["score"]:
                cuts = reference[name]["cuts"]
                bucket = sum((F.when(F.col(name) >= value, 1).otherwise(0) for value in cuts), F.lit(0))
                for index in range(len(cuts) + 1):
                    expressions.append(F.sum((bucket == index).cast("long")).alias(f"{name}_{index}"))
            counts = scored.agg(*expressions).first().asDict() if count else {}
            metrics = []
            for name in FEATURES + ["score"]:
                current = [counts.get(f"{name}_{i}", 0) or 0 for i in range(len(reference[name]["counts"]))]
                metrics.append({"feature": name, "psi": psi(reference[name]["counts"], current) if count else 0,
                                "reference_count": reference[name]["n"], "current_count": count,
                                "reference_bins": reference[name]["counts"], "current_bins": current})
            threshold = float(os.getenv("DRIFT_PSI_THRESHOLD", ".2"))
            created = datetime.fromisoformat(model["created_at"])
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
            elapsed = (datetime.now(timezone.utc) - created).total_seconds()
            drifted = count >= 200 and max(item["psi"] for item in metrics) >= threshold
            new_labels = labeled_count > model.get("eligible_labeled_count", labeled_count)
            cooldown = elapsed >= float(os.getenv("DRIFT_RETRAIN_COOLDOWN_HOURS", "6")) * 3600
            result = {"status": "ok", "model_version": model["version"], "sample_count": count,
                      "threshold": threshold, "maximum_psi": max(item["psi"] for item in metrics),
                      "drift_detected": drifted, "new_mature_labels": new_labels, "cooldown_elapsed": cooldown,
                      "retrain_recommended": drifted and new_labels and cooldown, "metrics": metrics,
                      "policy": "PSI >= threshold, at least 200 live observations, new mature labels and 6-hour cooldown"}
            scored.unpersist()
    result["created_at"] = datetime.now(timezone.utc).isoformat()
    temporary = report_path.with_suffix(".tmp")
    temporary.write_text(json.dumps(result, indent=2)); temporary.replace(report_path)
    return result

