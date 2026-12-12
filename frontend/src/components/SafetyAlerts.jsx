import { ShieldAlert, AlertOctagon, CheckCircle2 } from 'lucide-react';

function SeverityBadge({ severity }) {
  const normalized = String(severity || 'Moderate').toUpperCase();
  const badgeClasses =
    normalized === 'MAJOR'
      ? 'bg-[#ef233c] text-white'
      : normalized === 'MODERATE'
      ? 'bg-amber-500 text-black'
      : 'bg-zinc-700 text-white';

  return (
    <span
      className={`inline-flex items-center rounded-full px-3 py-0.5 text-xs font-extrabold uppercase tracking-wider ${badgeClasses}`}
    >
      {normalized}
    </span>
  );
}

export default function SafetyAlerts({ safetyAlerts = {} }) {
  const interactions = safetyAlerts.interactions || [];
  const duplicates = safetyAlerts.duplicate_ingredients || [];
  const hasAlerts = interactions.length > 0 || duplicates.length > 0;

  return (
    <section aria-labelledby="tier1-heading" className="space-y-3">
      <div className="flex items-center gap-2.5">
        <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-[#ef233c] text-sm font-extrabold text-white shadow-[0_0_12px_rgba(239,35,60,0.45)]">
          1
        </span>
        <h2 id="tier1-heading" className="font-manrope text-lg font-extrabold text-white">
          Safety &amp; Drug Interaction Alerts
        </h2>
      </div>

      {!hasAlerts ? (
        <div className="flex items-start gap-3 rounded-xl border border-emerald-500/40 bg-emerald-950/30 p-4 text-emerald-100">
          <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-400" aria-hidden="true" />
          <p className="text-base font-medium">
            No known drug-drug interactions or duplicate active ingredients were detected among
            confirmed medicines.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {duplicates.map((dup, index) => (
            <article
              key={`dup-${dup.generic_name}-${index}`}
              className="safety-card-red rounded-xl border-2 border-[#ef233c] bg-gradient-to-b from-[#ef233c]/20 to-black p-4 text-red-100 shadow-[0_0_30px_rgba(239,35,60,0.12)]"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <AlertOctagon className="h-5 w-5 shrink-0 text-[#ef233c]" aria-hidden="true" />
                  <h3 className="font-manrope text-base font-extrabold text-white">
                    Duplicate Active Ingredient: {dup.generic_name}
                  </h3>
                </div>
                <SeverityBadge severity={dup.severity || 'MAJOR'} />
              </div>
              <p className="mt-2 text-base font-medium leading-relaxed text-red-100/95">
                {dup.warning}
              </p>
            </article>
          ))}

          {interactions.map((alert, index) => (
            <article
              key={`ddi-${alert.medicine_1}-${alert.medicine_2}-${index}`}
              className="safety-card-red rounded-xl border-2 border-[#ef233c] bg-gradient-to-b from-[#ef233c]/20 to-black p-4 text-red-100 shadow-[0_0_30px_rgba(239,35,60,0.12)]"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <ShieldAlert className="h-5 w-5 shrink-0 text-[#ef233c]" aria-hidden="true" />
                  <h3 className="font-manrope text-base font-extrabold text-white">
                    {alert.medicine_1} + {alert.medicine_2}
                  </h3>
                </div>
                <SeverityBadge severity={alert.severity} />
              </div>
              <p className="mt-2 text-base font-medium leading-relaxed text-red-100/95">
                {alert.explanation}
              </p>
              {alert.source_name && (
                <p className="mt-2 text-sm font-semibold text-red-200/80">
                  Reference: {alert.source_name}
                </p>
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
