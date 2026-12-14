"""Pure calibration/drift calculations; fitting and decisions use disjoint data."""
import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from scipy.special import expit, logit


def calibrate(probabilities, specification):
    values = np.asarray(probabilities, dtype=float)
    if specification.get("method") == "isotonic":
        return np.interp(values, specification["x"], specification["y"])
    if specification.get("method") == "sigmoid":
        return expit(specification['slope'] * logit(np.clip(values, 1e-12, 1-1e-12)) + specification['intercept'])
    return values


def fit_calibration(fit_p, fit_y, check_p, check_y):
    fit_p, fit_y, check_p, check_y = [np.asarray(value, dtype=float) for value in (fit_p, fit_y, check_p, check_y)]
    result = {"method": "identity", "fit_count": len(fit_y), "check_count": len(check_y),
              "selection_rule": "lowest disjoint validation Brier among raw, sigmoid and isotonic; calibration requires at least 1% improvement over raw"}
    if len(fit_y) < 100 or len(check_y) < 100 or len(np.unique(fit_y)) < 2:
        result["reason"] = "insufficient independent calibration data"
        return result
    fitted = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(fit_p, fit_y)
    sigmoid = LogisticRegression(C=1e6, solver='lbfgs', max_iter=1000).fit(logit(np.clip(fit_p,1e-12,1-1e-12)).reshape(-1,1),fit_y)
    sigmoid_spec = {'method':'sigmoid','slope':float(sigmoid.coef_[0,0]),'intercept':float(sigmoid.intercept_[0])}
    raw = float(np.mean((check_p - check_y) ** 2))
    candidate = float(np.mean((fitted.predict(check_p) - check_y) ** 2))
    sigmoid_brier = float(np.mean((calibrate(check_p,sigmoid_spec)-check_y)**2))
    result.update(raw_validation_brier=raw, isotonic_validation_brier=candidate, sigmoid_validation_brier=sigmoid_brier)
    # A negative slope would reverse ranking; it is not an eligible calibrator.
    if sigmoid_spec['slope'] > 0 and sigmoid_brier <= candidate and sigmoid_brier < raw*.99:
        result.update(**sigmoid_spec, reason='sigmoid has lowest independent validation Brier and improves raw by at least 1%')
    elif candidate < raw * .99:
        result.update(method="isotonic", x=fitted.X_thresholds_.tolist(), y=fitted.y_thresholds_.tolist(),
                      reason="independent validation Brier improved by at least 1%")
    else:
        result["reason"] = "no sufficient improvement; raw probabilities retained"
    return result


def reference_distribution(values):
    values = np.asarray(values, dtype=float)
    cuts = np.unique(np.quantile(values, np.arange(.1, 1, .1))).tolist()
    counts = np.bincount(np.searchsorted(cuts, values, side="right"), minlength=len(cuts) + 1)
    return {"cuts": cuts, "counts": counts.tolist(), "n": len(values)}


def psi(reference_counts, current_counts):
    reference = np.asarray(reference_counts, dtype=float) + .5
    current = np.asarray(current_counts, dtype=float) + .5
    if len(reference) != len(current):
        raise ValueError("PSI distributions must have the same bins")
    reference /= reference.sum()
    current /= current.sum()
    return float(np.sum((current - reference) * np.log(current / reference)))

