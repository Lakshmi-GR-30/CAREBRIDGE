import { useEffect, useRef, useState } from 'react';
import { AlertTriangle, Copy, Check, CheckCircle2 } from 'lucide-react';

function buildQuestions(uncertainItems) {
  return uncertainItems.map((item) => {
    const raw = item.raw_text || 'this prescription line';
    const matches = (item.possible_matches || []).map((m) => m.name).filter(Boolean);
    const reasonsText = (item.reasons || []).join(' ').toLowerCase();

    if (matches.length > 0) {
      return `For "${raw}": Is the prescribed medicine ${matches.slice(0, 3).join(' or ')}? Please confirm the exact name and strength.`;
    }
    if (reasonsText.includes('missing dosage') || reasonsText.includes('ambiguous dosage')) {
      return `For "${raw}": What is the exact strength/dosage (e.g., mg per tablet)?`;
    }
    if (reasonsText.includes('missing frequency') || reasonsText.includes('ambiguous frequency')) {
      return `For "${raw}": How many times daily and at what meal timing should it be taken?`;
    }
    return `For "${raw}": Please verify the exact medicine name, strength, and schedule.`;
  });
}

function fallbackCopy(text) {
  const prevFocus = document.activeElement;
  const textarea = document.createElement('textarea');
  textarea.value = text;
  textarea.setAttribute('readonly', '');
  textarea.style.cssText = 'position:fixed;inset-block-start:0;opacity:0';
  document.body.append(textarea);
  textarea.select();
  try {
    return document.execCommand('copy');
  } finally {
    textarea.remove();
    prevFocus?.focus?.({ preventScroll: true });
  }
}

export default function UncertaintyChecklist({ uncertainItems = [] }) {
  const [checkedMap, setCheckedMap] = useState({});
  const [copyStatus, setCopyStatus] = useState('');
  const timerRef = useRef(null);

  useEffect(() => {
    setCheckedMap({});
    setCopyStatus('');
  }, [uncertainItems]);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, []);

  const questions = buildQuestions(uncertainItems);

  const handleCopyChecklist = async () => {
    if (questions.length === 0) return;
    const text = [
      'CAREBRIDGE AI — Questions to Ask Your Doctor or Pharmacist:',
      ...questions.map((q, idx) => `[${checkedMap[idx] ? 'x' : ' '}] ${q}`),
    ].join('\n');

    if (timerRef.current) clearTimeout(timerRef.current);
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
      } else if (!fallbackCopy(text)) {
        throw new Error('Copy unavailable');
      }
      setCopyStatus('Checklist copied');
    } catch {
      if (fallbackCopy(text)) {
        setCopyStatus('Checklist copied');
      } else {
        setCopyStatus('Copy failed');
      }
    }

    timerRef.current = setTimeout(() => {
      setCopyStatus('');
    }, 2200);
  };

  return (
    <section aria-labelledby="tier2-heading" className="space-y-3">
      <div className="flex items-center gap-2.5">
        <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-amber-500 text-sm font-extrabold text-black">
          2
        </span>
        <h2 id="tier2-heading" className="font-manrope text-lg font-extrabold text-white">
          Verify with Doctor or Pharmacist
        </h2>
      </div>

      {uncertainItems.length === 0 ? (
        <div className="flex items-start gap-3 rounded-xl border border-emerald-500/40 bg-emerald-950/30 p-4 text-emerald-100">
          <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-400" aria-hidden="true" />
          <p className="text-base font-medium">
            All detected lines passed the &ge; 0.70 OCR confidence gate and LASA conflict checks.
          </p>
        </div>
      ) : (
        <div className="safety-card-amber space-y-4 rounded-xl border-2 border-amber-500/80 bg-gradient-to-b from-amber-950/35 to-black p-4 text-amber-100 shadow-lg sm:p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-5 w-5 shrink-0 text-amber-400" aria-hidden="true" />
              <h3 className="font-manrope text-base font-extrabold text-white">
                Unclear or High-Risk Items Flagged — Never Guessed
              </h3>
            </div>
            <span className="rounded-full border border-amber-500/50 bg-amber-500/15 px-3 py-0.5 text-xs font-extrabold uppercase text-amber-200">
              {uncertainItems.some((item) => item.status === 'unlisted')
                ? 'Unlisted / Needs Confirmation'
                : 'Needs Confirmation'}
            </span>
          </div>

          <ul className="space-y-2.5">
            {uncertainItems.map((item, idx) => {
              const conf =
                item.confidence !== undefined && item.confidence !== null
                  ? Number(item.confidence).toFixed(2)
                  : 'N/A';
              const matches = item.possible_matches || [];
              return (
                <li
                  key={`uncertain-${idx}`}
                  className="rounded-xl border border-amber-500/35 bg-black/75 p-3.5 text-base text-amber-100"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <code className="rounded bg-amber-500/15 px-2.5 py-0.5 font-mono text-sm font-bold text-amber-200">
                      {item.raw_text}
                    </code>
                    <span className="text-sm font-bold text-amber-300">
                      OCR Confidence: {conf}
                    </span>
                  </div>
                  {(item.candidate_medicine || item.dosage) && (
                    <p className="mt-1.5 text-sm font-semibold text-white">
                      Extracted: {item.candidate_medicine || 'Unrecognized name'}
                      {item.dosage ? ` — ${item.dosage}` : ''}
                    </p>
                  )}
                  <p className="mt-1.5 text-base font-medium text-amber-100/95">
                    <strong className="font-bold text-white">Why flagged:</strong>{' '}
                    {(item.reasons || []).join('; ') || 'Requires manual confirmation'}
                  </p>
                  {matches.length > 0 && (
                    <p className="mt-1 text-sm font-semibold text-amber-200">
                      Close LASA / fuzzy possibilities (not auto-selected):{' '}
                      {matches.map((m) => `${m.name} (${m.score}%)`).join(', ')}
                    </p>
                  )}
                </li>
              );
            })}
          </ul>

          {/* Interactive Questions Checklist */}
          <div className="border-t border-amber-500/30 pt-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h4 className="font-manrope text-base font-extrabold text-white">
                Questions to Ask Your Doctor or Pharmacist
              </h4>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleCopyChecklist}
                  aria-label="Copy pharmacist questions checklist"
                  className="inline-flex min-h-[40px] items-center gap-1.5 rounded-full border border-amber-400/50 bg-amber-500/15 px-3.5 py-1.5 text-xs font-bold uppercase tracking-wider text-amber-200 transition hover:bg-amber-500/25"
                >
                  {copyStatus === 'Checklist copied' ? (
                    <Check className="h-4 w-4 text-emerald-400" aria-hidden="true" />
                  ) : (
                    <Copy className="h-4 w-4" aria-hidden="true" />
                  )}
                  <span>{copyStatus === 'Checklist copied' ? 'Copied' : 'Copy Questions'}</span>
                </button>
                <span role="status" aria-live="polite" className="text-sm font-semibold text-emerald-300">
                  {copyStatus}
                </span>
              </div>
            </div>

            <div className="space-y-2.5">
              {questions.map((question, idx) => {
                const checkboxId = `pharmacist-check-${idx}`;
                return (
                  <label
                    key={checkboxId}
                    htmlFor={checkboxId}
                    className="flex min-h-[44px] cursor-pointer items-start gap-3 rounded-xl border border-white/10 bg-zinc-950/90 p-3 text-base font-medium text-zinc-100 transition hover:border-amber-500/40"
                  >
                    <input
                      id={checkboxId}
                      type="checkbox"
                      checked={Boolean(checkedMap[idx])}
                      onChange={(e) =>
                        setCheckedMap((prev) => ({ ...prev, [idx]: e.target.checked }))
                      }
                      className="mt-1 h-5 w-5 shrink-0 cursor-pointer accent-[#ef233c]"
                    />
                    <span className={checkedMap[idx] ? 'line-through opacity-60' : ''}>
                      {question}
                    </span>
                  </label>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
