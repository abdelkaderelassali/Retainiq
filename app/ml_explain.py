"""Portable Spark predictors and probability-space permutation SHAP explanations."""
import json
from functools import lru_cache
from pathlib import Path
import numpy as np
from app.config import LAKE
from app.ml_diagnostics import calibrate

LABELS = {"tenure_months": "Ancienneté", "monthly_fee": "Frais mensuels", "sessions_30d": "Sessions sur 30 jours",
          "usage_change": "Évolution de l’usage", "support_tickets_30d": "Demandes de support",
          "payment_failures_30d": "Échecs de paiement", "days_since_login": "Jours sans connexion",
          "contract_months": "Durée du contrat", "auto_renew": "Renouvellement automatique"}


def tree_values(tree, values):
    output = np.empty(len(values), dtype=float)
    pending = [(tree, np.arange(len(values)))]
    while pending:
        node, rows = pending.pop()
        if not len(rows):
            continue
        if "leaf" in node:
            output[rows] = node["leaf"]
        else:
            feature = values[rows, node["feature"]]
            mask = np.isin(feature, node["categories"]) if "categories" in node else feature <= node["threshold"]
            pending.extend([(node["left"], rows[mask]), (node["right"], rows[~mask])])
    return output


def predict(artifact, values, calibrated=True):
    values = np.asarray(values, dtype=float)
    mean, std = np.array(artifact["mean"]), np.array(artifact["std"])
    scaled = np.divide(values - mean, std, out=np.zeros_like(values), where=std != 0)
    if artifact["kind"] == "logistic_regression":
        margin = scaled @ np.array(artifact["coefficients"]) + artifact["intercept"]
        probability = 1 / (1 + np.exp(-np.clip(margin, -700, 700)))
    elif artifact["kind"] == "random_forest":
        probability = sum(weight * tree_values(tree, scaled) for tree, weight in zip(artifact["trees"], artifact["weights"])) / sum(artifact["weights"])
    else:
        margin = sum(weight * tree_values(tree, scaled) for tree, weight in zip(artifact["trees"], artifact["weights"]))
        probability = 1 / (1 + np.exp(-np.clip(2 * margin, -700, 700)))
    calibration = artifact.get("calibration", {})
    if calibrated:
        probability = calibrate(probability, calibration)
    return probability


def export_tree(node, classification):
    if node.getClass().getSimpleName() == "LeafNode":
        if classification:
            counts = list(node.impurityStats().stats())
            return {"leaf": float(counts[1] / sum(counts))}
        return {"leaf": float(node.prediction())}
    split = node.split()
    result = {"feature": int(split.featureIndex()), "left": export_tree(node.leftChild(), classification),
              "right": export_tree(node.rightChild(), classification)}
    if split.getClass().getSimpleName() == "CategoricalSplit":
        result["categories"] = list(split.leftCategories())
    else:
        result["threshold"] = float(split.threshold())
    return result


def export_pipeline(pipeline, name, calibration, features, background):
    scaler, fitted = pipeline.stages[1:]
    artifact = {"kind": name, "features": features, "mean": scaler.mean.toArray().tolist(),
                "std": scaler.std.toArray().tolist(), "calibration": calibration, "background": background.tolist()}
    if name == "logistic_regression":
        artifact.update(coefficients=fitted.coefficients.toArray().tolist(), intercept=float(fitted.intercept))
    else:
        artifact.update(trees=[export_tree(tree._java_obj.rootNode(), name == "random_forest") for tree in fitted.trees],
                        weights=[float(weight) for weight in fitted.treeWeights])
    return artifact


@lru_cache(maxsize=3)
def load_artifact(version):
    if len(version) != 32 or any(char not in "0123456789abcdef" for char in version):
        raise ValueError("Invalid model version")
    return json.loads(Path(f"{LAKE}/models/{version}/portable.json").read_text())


def explain(version, features):
    import shap
    artifact = load_artifact(version)
    row = np.array([[float(features[name]) for name in artifact["features"]]])
    background = np.array(artifact["background"], dtype=float)
    explainer = shap.PermutationExplainer(lambda data: predict(artifact, data), shap.maskers.Independent(background), seed=42)
    result = explainer(row, max_evals=(2 * row.shape[1] + 1) * 8, silent=True)
    base = float(result.base_values[0]); contributions = result.values[0]
    probability = float(predict(artifact, row)[0])
    if not np.isclose(base + contributions.sum(), probability, atol=1e-6):
        raise ValueError("SHAP additivity check failed")
    items = [{"feature": name, "label": LABELS.get(name, name), "value": float(row[0, index]),
              "contribution": float(contributions[index])} for index, name in enumerate(artifact["features"])]
    return {"method": "SHAP permutation", "space": "probability", "base_value": base, "prediction": probability,
            "background_rows": len(background), "model_version": version,
            "contributions": sorted(items, key=lambda item: abs(item["contribution"]), reverse=True),
            "note": "Contributions au score, pas des causes. Référence : échantillon d’entraînement ; variables masquées indépendamment."}

