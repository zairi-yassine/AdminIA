import { useState } from "react";
import {
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Circle,
  Copy,
  ExternalLink,
  FileDown,
  FileText,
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

  const renderStepIndicator = (statut) => {
    switch (statut) {
      case "done":
        return <CheckCircle2 aria-hidden="true" className="h-4 w-4 shrink-0 text-emerald-500" style={{ color: "#16a34a" }} />;
      case "in_progress":
        return (
          <span
            aria-hidden="true"
            className="h-2.5 w-2.5 shrink-0 rounded-full ring-2 ring-[#007236] ring-offset-2 ring-offset-[#18181b]"
            style={{ backgroundColor: "#007236", margin: "0 3px" }}
          />
        );
      case "blocked":
        return <XCircle aria-hidden="true" className="h-4 w-4 shrink-0" style={{ color: "#dc2626" }} />;
      default:
        return <Circle aria-hidden="true" className="h-4 w-4 shrink-0 text-zinc-500" />;
    }
  };

  const renderDocBadge = (doc) => {
    const isChecked = checkedDocs.includes(doc);
    return (
      <button
        key={doc}
        type="button"
        onClick={() => callAction({ name: "toggle_doc", payload: { doc } })}
        aria-pressed={isChecked}
        className="flex items-center gap-1.5 bg-zinc-800/80 text-zinc-300 px-3 py-1 rounded-full text-xs border border-zinc-700/50 transition-all hover:border-[#007236]/40"
        style={
          isChecked
            ? { borderColor: "rgba(0, 114, 54, 0.5)", opacity: 0.65, cursor: "pointer" }
            : { cursor: "pointer" }
        }
      >
        {isChecked ? (
          <Check size={12} aria-hidden="true" style={{ color: "#16a34a" }} />
        ) : (
          <FileText size={12} aria-hidden="true" />
        )}
        <span className={isChecked ? "line-through" : ""}>{doc}</span>
      </button>
    );
  };

  return (
    <div className="flex flex-col gap-6 p-2 text-sm">
      {/* 1. En-tête de progression */}
      <section className="bg-[#18181b] rounded-2xl p-5 border border-white/5">
        <div className="font-semibold leading-snug text-white">
          {procedureTitle}
        </div>
        <div className="mt-3 flex items-center justify-between text-xs text-zinc-400">
          <span>
            {isComplete
              ? "Démarche terminée"
              : `Étape ${currentStepNumber} sur ${totalCount}`}
          </span>
          <span className="font-medium text-zinc-300">{progress} %</span>
        </div>
        <div
          role="progressbar"
          aria-label="Avancement de la démarche"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={progress}
          className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-zinc-800"
        >
          <div
            className="h-full rounded-full transition-all duration-300"
            style={{
              width: `${progress}%`,
              backgroundColor: isComplete ? "#16a34a" : "#007236",
            }}
          />
        </div>
      </section>

      {/* 2. Bloc clé : EN CE MOMENT */}
      {isComplete ? (
        <section className="rounded-2xl p-5 border border-[#007236]/40 bg-[#007236]/10 shadow-[0_0_15px_rgba(0,114,54,0.1)]">
          <div className="flex items-center gap-2 font-semibold text-white">
            <ShieldCheck className="h-4 w-4 shrink-0" style={{ color: "#16a34a" }} />
            <span>Votre plan d’action est prêt</span>
          </div>
          <p className="mt-2 text-xs text-zinc-300 leading-relaxed">
            Le résumé PDF a été ajouté dans la conversation. Vous pouvez continuer à poser vos questions à tout moment.
          </p>
        </section>
      ) : (
        currentStep && (
          <section
            className="rounded-2xl p-5 border border-[#007236]/40 bg-[#007236]/10 shadow-[0_0_15px_rgba(0,114,54,0.1)]"
            aria-labelledby="current-step-title"
          >
            <div
              className="text-xs font-semibold uppercase tracking-wider"
              style={{ color: "#34d399", fontSize: "11px" }}
            >
              En ce moment
            </div>
            <h2 id="current-step-title" className="mt-1.5 font-semibold text-white">
              {currentStep.title}
            </h2>

            {currentStep.documents?.length > 0 ? (
              <div className="mt-4">
                <div className="mb-2.5 text-xs font-medium text-zinc-400">
                  Documents requis pour cette étape :
                </div>
                <div className="flex flex-wrap gap-2" aria-label="Documents requis pour l’étape actuelle">
                  {currentStep.documents.map(renderDocBadge)}
                </div>
              </div>
            ) : (
              <p className="mt-2 text-xs text-zinc-400 leading-relaxed">
                Aucun document à fournir ici — répondez simplement dans le chat.
              </p>
            )}
          </section>
        )
      )}

      {/* 3. Timeline : VOTRE PARCOURS */}
      <section className="bg-[#18181b] rounded-2xl p-5 border border-white/5" aria-label="Votre parcours">
        <div
          className="mb-3.5 text-xs font-semibold uppercase tracking-wider text-zinc-400"
          style={{ fontSize: "11px" }}
        >
          Votre parcours
        </div>
        <ol className="flex flex-col gap-3">
          {steps.map((step) => {
            const isCurrent = step.statut === "in_progress";
            const isDone = step.statut === "done";
            return (
              <li
                key={step.id}
                aria-current={isCurrent ? "step" : undefined}
                className="flex items-center gap-3"
              >
                {renderStepIndicator(step.statut)}
                <span
                  className={`text-xs leading-snug ${
                    isCurrent
                      ? "font-semibold text-white"
                      : isDone
                      ? "text-zinc-400"
                      : "text-zinc-500"
                  }`}
                >
                  {step.id}. {step.titre}
                  <span className="sr-only"> — {STATUS_LABELS[step.statut] || step.statut}</span>
                </span>
              </li>
            );
          })}
        </ol>
      </section>

      {/* 4. Tiroir discret : Infos pratiques, réponses & liens */}
      <section className="bg-[#18181b] rounded-2xl p-5 border border-white/5">
        <button
          type="button"
          onClick={() => setShowDetails(!showDetails)}
          aria-expanded={showDetails}
          className="flex w-full items-center justify-between text-left text-xs font-medium text-zinc-300"
          style={{ background: "transparent", border: "none", cursor: "pointer" }}
        >
          <span>Infos pratiques, réponses &amp; liens</span>
          {showDetails ? (
            <ChevronDown className="h-4 w-4 shrink-0 text-zinc-400" />
          ) : (
            <ChevronRight className="h-4 w-4 shrink-0 text-zinc-400" />
          )}
        </button>

        {showDetails && (
          <div className="mt-4 flex flex-col gap-4 border-t border-white/5 pt-4 text-xs text-zinc-400">
            <div className="flex flex-col gap-1.5">
              {duration && (
                <div className="flex justify-between gap-2">
                  <span>Durée estimée</span>
                  <span className="font-medium text-zinc-200">{duration}</span>
                </div>
              )}
              <div className="flex justify-between gap-2">
                <span>Frais estimés</span>
                <span className="font-medium text-zinc-200">{feeLabel(estimatedFees)}</span>
              </div>
            </div>

            {collectedEntries.length > 0 && (
              <div className="border-t border-white/5 pt-3">
                <div className="mb-2 font-semibold text-zinc-200">Mes réponses</div>
                <div className="flex flex-col gap-1.5">
                  {collectedEntries.map(([key, value]) => (
                    <div key={key} className="flex items-start justify-between gap-2">
                      <span>{FIELD_LABELS[key] || key.replace(/_/g, " ")}</span>
                      <span
                        className="text-right font-medium text-zinc-200"
                        style={value === "À compléter" ? { color: "#f59e0b" } : undefined}
                      >
                        {value}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {sources.length > 0 && (
              <div className="border-t border-white/5 pt-3">
                <div className="mb-2 font-semibold text-zinc-200">Portails officiels</div>
                <ul className="flex flex-col gap-1.5">
                  {sources.map((source) => (
                    <li key={source.url}>
                      <a
                        href={source.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 underline"
                        style={{ color: "#34d399" }}
                      >
                        {source.label}
                        <ExternalLink aria-hidden="true" className="h-3 w-3" />
                      </a>
                    </li>
                  ))}
                </ul>
                {lastVerified && (
                  <div className="mt-2 text-zinc-500" style={{ fontSize: "11px" }}>
                    Vérifié : {lastVerified} · Guide indicatif
                  </div>
                )}
              </div>
            )}

            {resumeCode && (
              <div className="border-t border-white/5 pt-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-zinc-200">Code de reprise</span>
                  <button
                    type="button"
                    onClick={handleCopyResume}
                    className="inline-flex items-center gap-1 rounded-md border border-zinc-700/50 bg-zinc-800/80 px-2 py-0.5 text-zinc-300"
                    style={{ fontSize: "11px", cursor: "pointer" }}
                  >
                    {copied ? <Check className="h-3 w-3" style={{ color: "#16a34a" }} /> : <Copy className="h-3 w-3" />}
                    {copied ? "Copié" : "Copier"}
                  </button>
                </div>
                <code className="mt-1.5 block break-all text-zinc-400" style={{ fontSize: "11px" }}>
                  {resumeCode}
                </code>
              </div>
            )}
          </div>
        )}
      </section>

      {/* 5. Bouton principal PDF + actions secondaires */}
      <div>
        <button
          type="button"
          onClick={() => callAction({ name: "export_pdf", payload: {} })}
          className="w-full bg-[#007236] hover:bg-[#005a2b] text-white font-medium rounded-xl py-3 flex justify-center items-center gap-2 transition-all"
          style={{ border: "none", cursor: "pointer" }}
        >
          <FileDown size={16} aria-hidden="true" />
          <span>{isComplete ? "Télécharger le plan (PDF)" : "Aperçu du plan (PDF)"}</span>
        </button>

        <div className="flex justify-center gap-6 text-xs text-zinc-500 mt-4">
          <button
            type="button"
            onClick={() => callAction({ name: "reset_session", payload: {} })}
            className="hover:text-zinc-300 transition-colors"
            style={{ background: "transparent", border: "none", cursor: "pointer" }}
          >
            {isComplete ? "Nouvelle démarche" : "Recommencer"}
          </button>
          <button
            type="button"
            onClick={() => callAction({ name: "delete_data", payload: {} })}
            className="hover:text-zinc-300 transition-colors"
            style={{ background: "transparent", border: "none", cursor: "pointer" }}
          >
            Supprimer
          </button>
        </div>
      </div>
    </div>
  );
}
