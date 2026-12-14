export async function request(path, options = {}) {
  const response = await fetch(`/api${path}`, {
    ...options,
    signal: AbortSignal.timeout(
      path.startsWith("/analyze")
        ? 180000
        : path.startsWith("/explanations")
          ? 60000
          : 20000,
    ),
    headers: { "Content-Type": "application/json", ...options.headers },
  });
  const body = await response.json();
  if (!response.ok)
    throw new Error(
      body.error ||
        "Les données ne sont pas disponibles. Réessayez dans un instant.",
    );
  return body;
}

export const number = (value) =>
  new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 }).format(
    value ?? 0,
  );
export const percent = (value) =>
  new Intl.NumberFormat("fr-FR", {
    style: "percent",
    maximumFractionDigits: 1,
  }).format(value ?? 0);

export const units = (value, decimals = 0) =>
  `${new Intl.NumberFormat("fr-FR", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }).format(value ?? 0)} u.`;
export const when = (value) =>
  value
    ? new Date(value).toLocaleString("fr-FR", {
        day: "2-digit",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "En attente";
export function signals(value) {
  return (value || "Contexte du compte à examiner")
    .replaceAll(
      "Failed payment: billing assistance",
      "Échec de paiement : proposer une aide à la facturation",
    )
    .replaceAll(
      "Declining usage: onboarding support",
      "Usage en baisse : proposer un accompagnement",
    )
    .replaceAll("Inactive: check in", "Inactivité : reprendre contact")
    .replaceAll(
      "Repeated support: review issues",
      "Demandes répétées : vérifier les problèmes de service",
    )
    .split(";")
    .map((item) => item.trim())
    .filter(Boolean);
}
