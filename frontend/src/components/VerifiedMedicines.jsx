import { useId, useRef, useState } from 'react';
import {
  CheckCircle2,
  Sun,
  Sunset,
  Moon,
  Clock,
  BookOpen,
  Calendar,
  Pill,
} from 'lucide-react';

function deriveScheduleSlots(med) {
  const raw = String(med.frequency || '').toUpperCase();
  const plain = String(med.frequency_plain_english || '').toLowerCase();

  let morning = false;
  let afternoon = false;
  let night = false;
  let asNeeded = false;

  const numMatch = raw.match(/\b(\d+(?:\/\d+)?)-(\d+(?:\/\d+)?)-(\d+(?:\/\d+)?)\b/);
  if (numMatch) {
    morning = numMatch[1] !== '0';
    afternoon = numMatch[2] !== '0';
    night = numMatch[3] !== '0';
  } else if (raw.includes('SOS') || raw.includes('PRN') || plain.includes('as needed')) {
    asNeeded = true;
  } else if (raw.includes('TDS') || raw.includes('TID') || plain.includes('three times')) {
    morning = afternoon = night = true;
  } else if (raw.includes('BD') || raw.includes('BID') || plain.includes('twice')) {
    morning = night = true;
  } else if (raw.includes('HS') || raw.includes('QHS') || plain.includes('bedtime') || plain.includes('at night')) {
    night = true;
  } else if (raw.includes('OD') || raw.includes('Q24H') || plain.includes('once daily')) {
    morning = true;
  }

  let mealTiming = 'With or Without Food';
  if (asNeeded) {
    mealTiming = 'SOS (As Needed)';
  } else if (/\bAC\b/.test(raw) || plain.includes('before breakfast')) {
    mealTiming = 'Before Breakfast';
  } else if (plain.includes('before meal')) {
    mealTiming = 'Before Meals';
  } else if (/\bPC\b/.test(raw) || plain.includes('after meal')) {
    mealTiming = 'After Food';
  } else if (plain.includes('bedtime')) {
    mealTiming = 'At Bedtime';
  } else if (plain.includes('at night')) {
    mealTiming = 'At Night';
  }

  return { morning, afternoon, night, asNeeded, mealTiming };
}

export default function VerifiedMedicines({
  confirmedMedicines = [],
  ragReferences = [],
}) {
  const [activeTab, setActiveTab] = useState('breakdown');
  const baseId = useId();
  const breakdownTabRef = useRef(null);
  const scheduleTabRef = useRef(null);

  const refByName = Object.fromEntries(
    ragReferences.map((ref) => [String(ref.medicine_name || '').toLowerCase(), ref])
  );

  const handleTabKeyDown = (event) => {
    if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
      event.preventDefault();
      const nextTab = activeTab === 'breakdown' ? 'schedule' : 'breakdown';
      setActiveTab(nextTab);
      if (nextTab === 'breakdown') {
        breakdownTabRef.current?.focus();
      } else {
        scheduleTabRef.current?.focus();
      }
    }
  };

  const scheduleGroups = {
    Morning: [],
    Afternoon: [],
    Night: [],
    'As Needed (SOS)': [],
  };

  confirmedMedicines.forEach((med) => {
    const slots = deriveScheduleSlots(med);
    const entry = { ...med, ...slots };
    if (slots.asNeeded) {
      scheduleGroups['As Needed (SOS)'].push(entry);
    } else {
      if (slots.morning) scheduleGroups.Morning.push(entry);
      if (slots.afternoon) scheduleGroups.Afternoon.push(entry);
      if (slots.night) scheduleGroups.Night.push(entry);
    }
  });

  const breakdownTabId = `${baseId}-tab-breakdown`;
  const scheduleTabId = `${baseId}-tab-schedule`;

  return (
    <section aria-labelledby="tier3-heading" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-emerald-500 text-sm font-extrabold text-black">
            3
          </span>
          <h2 id="tier3-heading" className="font-manrope text-lg font-extrabold text-white">
            Verified Medicines
          </h2>
        </div>

        {/* Accessible View Switcher Tabs */}
        <div
          role="tablist"
          aria-label="Verified medicines view"
          className="flex overflow-hidden rounded-lg border border-white/10 bg-zinc-950"
        >
          <button
            ref={breakdownTabRef}
            id={breakdownTabId}
            type="button"
            role="tab"
            aria-selected={activeTab === 'breakdown'}
            tabIndex={activeTab === 'breakdown' ? 0 : -1}
            onClick={() => setActiveTab('breakdown')}
            onKeyDown={handleTabKeyDown}
            className={`min-h-[42px] px-4 py-2 text-sm font-bold transition ${
              activeTab === 'breakdown'
                ? 'bg-white/5 text-white'
                : 'text-zinc-400 hover:text-white'
            }`}
          >
            Medicine Cards
          </button>
          <button
            ref={scheduleTabRef}
            id={scheduleTabId}
            type="button"
            role="tab"
            aria-selected={activeTab === 'schedule'}
            tabIndex={activeTab === 'schedule' ? 0 : -1}
            onClick={() => setActiveTab('schedule')}
            onKeyDown={handleTabKeyDown}
            className={`min-h-[42px] px-4 py-2 text-sm font-bold transition ${
              activeTab === 'schedule'
                ? 'bg-white/5 text-white'
                : 'text-zinc-400 hover:text-white'
            }`}
          >
            Daily Schedule
          </button>
        </div>
      </div>

      {confirmedMedicines.length === 0 ? (
        <div className="rounded-xl border border-white/10 bg-zinc-950 p-4 text-base text-zinc-300">
          No medicines passed automatic verification yet. Review Tier 2 items above with your
          doctor or pharmacist.
        </div>
      ) : (
        <div>
          {/* Panel 1: Medicine Breakdown */}
          <div
            role="tabpanel"
            aria-labelledby={breakdownTabId}
            hidden={activeTab !== 'breakdown'}
            tabIndex={activeTab === 'breakdown' ? 0 : undefined}
          >
            <div className="space-y-3.5">
              {confirmedMedicines.map((med, idx) => {
                const name = med.medicine_name || 'Unknown';
                const ref = refByName[name.toLowerCase()] || {};
                const genericName = med.generic_name || ref.generic_name || name;
                const brandNames = ref.brand_names || [];
                const purpose =
                  med.documented_uses ||
                  ref.documented_uses ||
                  'Verified prescription medicine; consult your pharmacist for full monograph guidance.';
                const source = med.source_name || ref.source_name || 'Trusted Clinical Reference';
                const slots = deriveScheduleSlots(med);

                return (
                  <article
                    key={`med-${name}-${idx}`}
                    className="safety-card-green rounded-xl border border-emerald-500/40 bg-gradient-to-b from-emerald-950/30 via-zinc-950 to-black p-4 shadow-lg sm:p-5"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <CheckCircle2
                            className="h-5 w-5 shrink-0 text-emerald-400"
                            aria-hidden="true"
                          />
                          <h3 className="font-manrope text-lg font-extrabold text-white">
                            {name} {med.dosage ? `— ${med.dosage}` : ''}
                          </h3>
                        </div>
                        <p className="mt-0.5 text-sm font-semibold text-emerald-300">
                          Generic: {genericName}
                          {brandNames.length > 0 && ` • Common Brands: ${brandNames.join(', ')}`}
                        </p>
                      </div>

                      <span className="inline-flex items-center rounded-full border border-emerald-500/45 bg-emerald-500/15 px-3 py-0.5 text-xs font-extrabold uppercase text-emerald-200">
                        Verified
                      </span>
                    </div>

                    <p className="mt-3 text-base leading-relaxed text-zinc-200">
                      <strong className="font-bold text-white">Plain-Language Purpose:</strong>{' '}
                      {purpose}
                    </p>

                    {med.lasa_warning && (
                      <p className="mt-2 rounded-lg border border-amber-500/45 bg-amber-950/35 px-3 py-1.5 text-sm font-semibold text-amber-200">
                        Note: {med.lasa_warning}
                      </p>
                    )}

                    {/* Time-of-Day + Meal Timing Pills */}
                    <div className="mt-3.5 flex flex-wrap items-center gap-2">
                      <span
                        className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-bold uppercase tracking-wide ${
                          slots.morning
                            ? 'bg-[#ef233c] text-white'
                            : 'border border-white/10 bg-white/[0.03] text-zinc-500'
                        }`}
                      >
                        <Sun className="h-3.5 w-3.5" aria-hidden="true" />
                        Morning
                      </span>
                      <span
                        className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-bold uppercase tracking-wide ${
                          slots.afternoon
                            ? 'bg-[#ef233c] text-white'
                            : 'border border-white/10 bg-white/[0.03] text-zinc-500'
                        }`}
                      >
                        <Sunset className="h-3.5 w-3.5" aria-hidden="true" />
                        Afternoon
                      </span>
                      <span
                        className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-bold uppercase tracking-wide ${
                          slots.night
                            ? 'bg-[#ef233c] text-white'
                            : 'border border-white/10 bg-white/[0.03] text-zinc-500'
                        }`}
                      >
                        <Moon className="h-3.5 w-3.5" aria-hidden="true" />
                        Night
                      </span>

                      <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-3 py-1 text-xs font-bold text-emerald-200">
                        <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                        {slots.mealTiming}
                      </span>

                      {med.duration && (
                        <span className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/5 px-3 py-1 text-xs font-bold text-zinc-200">
                          <Calendar className="h-3.5 w-3.5 text-[#ef233c]" aria-hidden="true" />
                          {med.duration}
                        </span>
                      )}
                    </div>

                    <div className="mt-3 flex items-center gap-2 border-t border-white/10 pt-2.5 text-sm font-medium text-zinc-400">
                      <BookOpen className="h-4 w-4 shrink-0 text-emerald-400" aria-hidden="true" />
                      <span>RAG Source: {source}</span>
                    </div>
                  </article>
                );
              })}
            </div>
          </div>

          {/* Panel 2: Daily Schedule */}
          <div
            role="tabpanel"
            aria-labelledby={scheduleTabId}
            hidden={activeTab !== 'schedule'}
            tabIndex={activeTab === 'schedule' ? 0 : undefined}
          >
            <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
              {Object.entries(scheduleGroups).map(([bucket, list]) => (
                <div
                  key={bucket}
                  className="rounded-xl border border-emerald-500/35 bg-zinc-950 p-4 shadow-lg"
                >
                  <div className="mb-2.5 flex items-center gap-2 border-b border-white/10 pb-2">
                    <Pill className="h-5 w-5 text-[#ef233c]" aria-hidden="true" />
                    <h3 className="font-manrope text-base font-extrabold text-white">{bucket}</h3>
                  </div>

                  {list.length === 0 ? (
                    <p className="text-sm text-zinc-500">No verified medicines scheduled.</p>
                  ) : (
                    <ul className="space-y-2">
                      {list.map((item, i) => (
                        <li
                          key={`${bucket}-${item.medicine_name}-${i}`}
                          className="rounded-lg border border-emerald-500/25 bg-emerald-950/35 px-3 py-2 text-base text-white"
                        >
                          <div className="font-bold">
                            {item.medicine_name} {item.dosage ? `(${item.dosage})` : ''}
                          </div>
                          <div className="text-sm font-medium text-emerald-300">
                            {item.mealTiming}
                            {item.duration ? ` • ${item.duration}` : ''}
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
