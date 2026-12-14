import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { request, units } from "../api";
export default function NextAction({ customer }) {
  const [data, setData] = useState(null),
    [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    request(
      `/decisions/client?snapshot_id=${encodeURIComponent(customer.snapshot_id)}`,
    )
      .then((value) => {
        if (active) setData(value);
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [customer.snapshot_id]);
  if (!data?.recommended)
    return error ? (
      <p className="fine-print">Action estimée indisponible : {error}</p>
    ) : null;
  return (
    <section className="drawer-section next-action">
      <span className="section-label">Uplift · simulation</span>
      <h3>Prochaine meilleure action</h3>
      <strong>{data.recommended.label}</strong>
      <div className="detail-grid">
        <span>
          Coût réservé<b>{units(data.recommended.cost, 2)}</b>
        </span>
        <span>
          Gain net estimé<b>{units(data.recommended.net_value, 2)}</b>
        </span>
        <span>
          Uplift estimé<b>{(data.recommended.uplift * 100).toFixed(1)} pp</b>
        </span>
      </div>
      <p className="fine-print">
        Marge 70 %, horizon 6 mois. Effet appris sur données synthétiques ; ce
        n’est pas une garantie individuelle. La recommandation peut changer sous
        contrainte budgétaire.
      </p>
      <details>
        <summary>Comparer les quatre options</summary>
        {data.options.map((item) => (
          <p className="fine-print" key={item.action}>
            {item.label} · coût {units(item.cost, 2)} · gain net{" "}
            {units(item.net_value, 2)}
          </p>
        ))}
      </details>
      <Link className="text-button" to="/decisions">
        Composer un plan de contact
      </Link>
    </section>
  );
}
