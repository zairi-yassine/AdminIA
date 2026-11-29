import { useState } from "react";
import {
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Circle,
  Copy,
  ExternalLink,
  ShieldCheck,
  XCircle,
} from "lucide-react";

const STATUS_LABELS = {
  done: "terminée",
  in_progress: "en cours",
  blocked: "bloquée",
  pending: "à venir",
};

const FIELD_LABELS = {
  nom_complet: "Nom complet",
  cin: "CIN",
  adresse: "Adresse",
  montant_capital: "Capital social",
  capital_social: "Capital social",
  adresse_siege: "Siège social",
  objet_social: "Objet social",
  nom_societe: "Dénomination",
  notaire_ville: "Ville",
  ville_creation: "Ville",
  banque_choisie: "Banque",
  raison_sociale: "Raison sociale",
  forme_juridique: "Forme juridique",
  adresse_entreprise: "Adresse entreprise",
  secteur_activite: "Secteur",
  nombre_salaries_prevus: "Salariés prévus",
  date_debut_activite: "Début d'activité",
  date_constitution: "Date de constitution",
  rc_numero: "Numéro RC / ICE",
  activite_principale: "Activité",
  chiffre_affaires_prevu: "CA prévisionnel",
  regime_tva: "Régime TVA",
  direction_dgi_ville: "Direction DGI",
  ville_tribunal: "Tribunal",
  nom_deposant: "Déposant",
  type_deposant: "Type de déposant",
  adresse_deposant: "Adresse",
  nom_marque: "Marque",
  type_marque: "Type de marque",
  classes_nice: "Classes de Nice",
  categorie_activite: "Catégorie",
  ville_depot: "Ville de dépôt",
  nom_gerant: "Gérant(s)",
  nombre_associes: "Associés",
  repartition_parts: "Répartition",
};

export default function ProcedureTracker() {
  const data = props || {};
  const {
    procedureTitle = "Procédure",
    steps = [],
    currentStep,
    collectedInfo = {},
    checkedDocs = [],
    doneCount = 0,
    totalCount = 0,
    progress = 0,
    isComplete = false,
    duration = "",
    estimatedFees = {},
    sources = [],
    lastVerified = "",
    resumeCode = "",
  } = data;

  const [showDetails, setShowDetails] = useState(false);
  const [copied, setCopied] = useState(false);

  const handleCopyResume = () => {
    if (!resumeCode) return;
    navigator.clipboard?.writeText(resumeCode);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const feeLabel = (fees) => {
    if (fees?.min == null || fees?.max == null || (fees.min === 0 && fees.max === 0)) {
      return "Gratuit / Non précisé";
    }
    if (fees.min === fees.max) return `${fees.min} ${fees.devise || "MAD"}`;
    return `${fees.min}–${fees.max} ${fees.devise || "MAD"}`;
  };

  const collectedEntries = Object.entries(collectedInfo || {});
  const currentStepNumber = currentStep?.id || Math.min(doneCount + 1, totalCount || 1);

  const renderStepDot = (statut) => {
    switch (statut) {
      case "done":
        return <CheckCircle2 aria-hidden="true" className="h-4 w-4 shrink-0" style={{ color: "#16a34a" }} />;
      case "in_progress":
        return (
          <span
            aria-hidden="true"
            className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full"
            style={{ backgroundColor: "rgba(5, 150, 105, 0.18)" }}
          >
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: "#059669" }} />
          </span>
        );
      case "blocked":
        return <XCircle aria-hidden="true" className="h-4 w-4 shrink-0" style={{ color: "#dc2626" }} />;
      default:
        return <Circle aria-hidden="true" className="h-4 w-4 shrink-0 text-muted-foreground" style={{ opacity: 0.55 }} />;
    }
  };

  const renderDocCheckbox = (doc) => {
    const isChecked = checkedDocs.includes(doc);
    return (
      <li key={doc}>
        <button
          type="button"
          onClick={() => callAction({ name: "toggle_doc", payload: { doc } })}
          aria-pressed={isChecked}
          className="flex w-full items-start gap-2.5 rounded-md py-1 text-left text-xs"
          style={{ background: "transparent", border: "none", cursor: "pointer" }}
        >
          <span
            aria-hidden="true"
            className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded border"
            style={
              isChecked
                ? { backgroundColor: "#059669", borderColor: "#059669", color: "#ffffff" }
                : { borderColor: "rgba(156, 163, 175, 0.55)" }
            }
          >
            {isChecked && <Check className="h-3 w-3" />}
          </span>
          <span
            className={isChecked ? "text-muted-foreground line-through" : "text-foreground"}
            style={{ lineHeight: "1.4" }}
          >
            {doc}
          </span>
        </button>
      </li>
    );
  };

  return (
    <div className="flex flex-col gap-3.5 p-2 text-sm">
      {/* 1. Minimal Reassuring Header */}
      <div className="rounded-lg border bg-card p-3.5">
        <div className="font-semibold leading-snug text-foreground">
          {procedureTitle}
        </div>
        <div className="mt-2 flex items-center justify-between text-xs text-muted-foreground">
          <span>
            {isComplete
              ? "Démarche terminée"
              : `Étape ${currentStepNumber} sur ${totalCount}`}
          </span>
          <span className="font-medium text-foreground">{progress} %</span>
        </div>
        <div
          role="progressbar"
          aria-label="Avancement de la démarche"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={progress}
          className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-secondary"
        >
          <div
            className="h-full rounded-full transition-all duration-300"
            style={{
              width: `${progress}%`,
              backgroundColor: isComplete ? "#16a34a" : "#059669",
            }}
          />
        </div>
      </div>

      {/* 2. Single Action Card: "En ce moment" */}
      {isComplete ? (
        <div
          className="rounded-lg border p-3.5"
          style={{
            borderColor: "rgba(22, 163, 74, 0.35)",
            backgroundColor: "rgba(22, 163, 74, 0.08)",
          }}
        >
          <div className="flex items-center gap-2 font-semibold text-foreground">
            <ShieldCheck className="h-4 w-4 shrink-0" style={{ color: "#16a34a" }} />
            <span>Votre plan d’action est prêt</span>
          </div>
          <p className="mt-1.5 text-xs text-muted-foreground" style={{ lineHeight: "1.5" }}>
            Le résumé PDF a été ajouté dans la conversation. Vous pouvez encore poser vos questions ci-contre.
          </p>
        </div>
      ) : (
        currentStep && (
          <section
            className="rounded-lg border bg-card p-3.5"
            style={{ borderColor: "rgba(5, 150, 105, 0.35)" }}
            aria-labelledby="current-step-title"
          >
            <div
              className="text-xs font-semibold uppercase"
              style={{ color: "#059669", fontSize: "11px", letterSpacing: "0.04em" }}
            >
              En ce moment
            </div>
            <h2 id="current-step-title" className="mt-1 font-semibold text-foreground">
              {currentStep.title}
            </h2>

            {currentStep.documents?.length > 0 ? (
              <div className="mt-2.5 border-t pt-2.5" style={{ borderColor: "rgba(156, 163, 175, 0.2)" }}>
                <div className="mb-1.5 text-xs font-medium text-muted-foreground">
                  À préparer pour cette étape :
                </div>
                <ul className="flex flex-col gap-1" aria-label="Documents requis pour l’étape actuelle">
                  {currentStep.documents.map(renderDocCheckbox)}
                </ul>
              </div>
            ) : (
              <p className="mt-1.5 text-xs text-muted-foreground" style={{ lineHeight: "1.45" }}>
                Aucun document à fournir ici — répondez simplement à la question dans le chat.
              </p>
            )}
          </section>
        )
      )}

      {/* 3. Calm Stepper */}
      <section className="rounded-lg border bg-card p-3.5" aria-label="Votre parcours">
        <div
          className="mb-2 text-xs font-semibold uppercase text-muted-foreground"
          style={{ fontSize: "11px", letterSpacing: "0.04em" }}
        >
          Votre parcours
        </div>
        <ol className="flex flex-col gap-1.5">
          {steps.map((step) => {
            const isCurrent = step.statut === "in_progress";
            const isDone = step.statut === "done";
            return (
              <li
                key={step.id}
                aria-current={isCurrent ? "step" : undefined}
                className="flex items-center gap-2.5 rounded-md px-2 py-1.5"
                style={
                  isCurrent
                    ? { backgroundColor: "rgba(5, 150, 105, 0.1)" }
                    : undefined
                }
              >
                {renderStepDot(step.statut)}
                <span
                  className={`text-xs leading-snug ${
                    isCurrent
                      ? "font-semibold text-foreground"
                      : isDone
                      ? "text-muted-foreground"
                      : "text-muted-foreground"
                  }`}
                  style={isDone ? { opacity: 0.75 } : undefined}
                >
                  {step.id}. {step.titre}
                  <span className="sr-only"> — {STATUS_LABELS[step.statut] || step.statut}</span>
                </span>
              </li>
            );
          })}
        </ol>
      </section>

      {/* 4. Collapsed Drawer by Default ("Plus d'infos & mes réponses") */}
      <div className="rounded-lg border bg-card">
        <button
          type="button"
          onClick={() => setShowDetails(!showDetails)}
          aria-expanded={showDetails}
          className="flex w-full items-center justify-between px-3.5 py-2.5 text-left text-xs font-medium text-muted-foreground hover:text-foreground"
          style={{ background: "transparent", border: "none", cursor: "pointer" }}
        >
          <span>Infos pratiques, réponses &amp; liens</span>
          {showDetails ? (
            <ChevronDown className="h-3.5 w-3.5 shrink-0" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5 shrink-0" />
          )}
        </button>

        {showDetails && (
          <div
            className="flex flex-col gap-3 border-t px-3.5 py-3 text-xs text-muted-foreground"
            style={{ borderColor: "rgba(156, 163, 175, 0.2)" }}
          >
            {/* Duration & Fees */}
            <div className="flex flex-col gap-1">
              {duration && (
                <div className="flex justify-between gap-2">
                  <span>Durée estimée</span>
                  <span className="font-medium text-foreground">{duration}</span>
                </div>
              )}
              <div className="flex justify-between gap-2">
                <span>Frais estimés</span>
                <span className="font-medium text-foreground">{feeLabel(estimatedFees)}</span>
              </div>
            </div>

            {/* Collected Answers */}
            {collectedEntries.length > 0 && (
              <div className="border-t pt-2.5" style={{ borderColor: "rgba(156, 163, 175, 0.2)" }}>
                <div className="mb-1.5 font-semibold text-foreground">Mes réponses</div>
                <div className="flex flex-col gap-1">
                  {collectedEntries.map(([key, value]) => (
                    <div key={key} className="flex items-start justify-between gap-2">
                      <span>{FIELD_LABELS[key] || key.replace(/_/g, " ")}</span>
                      <span
                        className="text-right font-medium text-foreground"
                        style={value === "À compléter" ? { color: "#d97706" } : undefined}
                      >
                        {value}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Official Links */}
            {sources.length > 0 && (
              <div className="border-t pt-2.5" style={{ borderColor: "rgba(156, 163, 175, 0.2)" }}>
                <div className="mb-1 font-semibold text-foreground">Portails officiels</div>
                <ul className="flex flex-col gap-1">
                  {sources.map((source) => (
                    <li key={source.url}>
                      <a
                        href={source.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 underline"
                        style={{ color: "#059669" }}
                      >
                        {source.label}
                        <ExternalLink aria-hidden="true" className="h-3 w-3" />
                      </a>
                    </li>
                  ))}
                </ul>
                {lastVerified && (
                  <div className="mt-1.5" style={{ fontSize: "11px" }}>
                    Vérifié : {lastVerified} · Guide indicatif
                  </div>
                )}
              </div>
            )}

            {/* Resume Code */}
            {resumeCode && (
              <div className="border-t pt-2.5" style={{ borderColor: "rgba(156, 163, 175, 0.2)" }}>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-foreground">Code de reprise</span>
                  <button
                    type="button"
                    onClick={handleCopyResume}
                    className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-foreground"
                    style={{ fontSize: "11px", cursor: "pointer" }}
                  >
                    {copied ? <Check className="h-3 w-3" style={{ color: "#16a34a" }} /> : <Copy className="h-3 w-3" />}
                    {copied ? "Copié" : "Copier"}
                  </button>
                </div>
                <code className="mt-1 block break-all" style={{ fontSize: "11px" }}>
                  {resumeCode}
                </code>
              </div>
            )}
          </div>
        )}
      </div>

      {/* 5. Quiet Footer Actions */}
      <div className="flex items-center justify-center gap-3 pt-1 text-xs text-muted-foreground">
        <button
          type="button"
          onClick={() => callAction({ name: "reset_session", payload: {} })}
          className="hover:text-foreground hover:underline"
          style={{ background: "transparent", border: "none", cursor: "pointer" }}
        >
          {isComplete ? "Nouvelle démarche" : "Recommencer"}
        </button>
        <span aria-hidden="true">·</span>
        <button
          type="button"
          onClick={() => callAction({ name: "delete_data", payload: {} })}
          className="hover:text-foreground hover:underline"
          style={{ background: "transparent", border: "none", cursor: "pointer" }}
        >
          Supprimer mes données
        </button>
      </div>
    </div>
  );
}
