import { percent } from "../api";
import { Empty } from "./Interface";

export default function Calibration({ model }) {
  if (!model?.reliability_test)
    return (
      <Empty>
        La courbe de calibration apparaîtra après le prochain entraînement.
      </Empty>
    );
  const raw = model.reliability_test_raw.filter((point) => point.count);
  const deployed = model.reliability_test.filter((point) => point.count);
  const x = (value) => 60 + value * 480,
    y = (value) => 300 - value * 260;
  const path = (points) =>
    points
      .map((point) => `${x(point.mean_probability)},${y(point.observed_rate)}`)
      .join(" ");
  return (
    <>
      <div className="block-heading">
        <div>
          <h2>Courbe de fiabilité</h2>
          <p>
            Probabilité moyenne prédite et fréquence réellement observée sur le
            test.
          </p>
        </div>
        <span className="tag">
          {{isotonic:"Isotonique retenue",sigmoid:"Sigmoïde (Platt) retenue",identity:"Probabilités brutes retenues"}[model.calibration.method]}
        </span>
      </div>
      <svg
        className="reliability-chart"
        viewBox="0 0 600 350"
        role="img"
        aria-label="Courbe de calibration sur les données de test"
      >
        {[0, 0.25, 0.5, 0.75, 1].map((value) => (
          <g key={value}>
            <line
              x1={60}
              x2={540}
              y1={y(value)}
              y2={y(value)}
              stroke="#283547"
              strokeDasharray="3 5"
            />
            <text
              x="47"
              y={y(value) + 4}
              textAnchor="end"
              fill="#8193ac"
              fontSize="11"
            >
              {percent(value)}
            </text>
            <text
              x={x(value)}
              y="320"
              textAnchor="middle"
              fill="#8193ac"
              fontSize="11"
            >
              {percent(value)}
            </text>
          </g>
        ))}
        <line
          x1="60"
          y1="300"
          x2="540"
          y2="40"
          stroke="#697486"
          strokeDasharray="6 5"
        />
        <polyline
          points={path(raw)}
          stroke="#7eadd3"
          strokeWidth="2"
          fill="none"
          opacity=".75"
        />
        <polyline
          points={path(deployed)}
          stroke="#ba9cf0"
          strokeWidth="2.5"
          fill="none"
        />
        {deployed.map((point) => (
          <circle
            key={point.bin}
            cx={x(point.mean_probability)}
            cy={y(point.observed_rate)}
            r={4}
            fill="#ba9cf0"
          >
            <title>
              {point.count} observations : {percent(point.mean_probability)}{" "}
              prédit, {percent(point.observed_rate)} observé
            </title>
          </circle>
        ))}
        <text x="300" y="347" textAnchor="middle" fill="#8e9ab1" fontSize="11">
          Probabilité prédite
        </text>
        <text
          x="14"
          y="170"
          transform="rotate(-90 14 170)"
          textAnchor="middle"
          fill="#8e9ab1"
          fontSize="11"
        >
          Résiliation observée
        </text>
      </svg>
      <div className="curve-legend">
        <span>
          <i className="raw" />
          Modèle brut
        </span>
        <span>
          <i />
          Score publié
        </span>
        <span>
          <i className="ideal" />
          Calibration parfaite
        </span>
      </div>
      <div className="detail-grid">
        <span>
          Brier brut (test)<b>{model.test_raw.brier.toFixed(4)}</b>
        </span>
        <span>
          Brier publié (test)<b>{model.test.brier.toFixed(4)}</b>
        </span>
        <span>
          ECE publié (test)<b>{model.test.ece.toFixed(4)}</b>
        </span>
        <span>
          Référence constante (Brier)<b>{model.baseline_brier.toFixed(4)}</b>
        </span>
      </div>
      <p className="fine-print">
        Comparaison sur validation indépendante — Brier brut : {model.calibration.raw_validation_brier?.toFixed(5)},
        sigmoïde : {model.calibration.sigmoid_validation_brier?.toFixed(5) ?? "non évaluée"},
        isotonique : {model.calibration.isotonic_validation_brier?.toFixed(5)}.
      </p>
      <p className="fine-print">
        La calibration est ajustée sur une moitié indépendante de validation et
        retenue seulement si le Brier s’améliore d’au moins 1 % sur l’autre
        moitié. Le test ne choisit ni calibration, ni modèle, ni seuil. Le Brier
        évalue aussi la discrimination ; la courbe reste nécessaire pour
        examiner la fiabilité.
      </p>
    </>
  );
}
