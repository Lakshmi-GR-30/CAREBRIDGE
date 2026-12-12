import { useEffect, useState } from 'react';
import { CheckCircle2, Loader2, Circle, Lock } from 'lucide-react';

const SCAN_STEPS = [
  {
    title: 'Enhancing Image',
    detail: 'Applying OpenCV red-channel extraction, CLAHE contrast, and deskewing',
  },
  {
    title: 'Running EasyOCR',
    detail: 'Extracting prescription lines and measuring per-word confidence (>= 0.70 gate)',
  },
  {
    title: 'Checking Drug Interactions',
    detail: 'Screening confirmed medicines for drug interactions, duplicates, and LASA conflicts',
  },
  {
    title: 'Generating Plain-Language Guide',
    detail: 'Retrieving verified clinical references and formatting patient-friendly guidance',
  },
];

export default function ScanningLoader({ fileName }) {
  const [activeStep, setActiveStep] = useState(0);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  useEffect(() => {
    const timers = [
      setTimeout(() => setActiveStep(1), 350),
      setTimeout(() => setActiveStep(2), 1000),
      setTimeout(() => setActiveStep(3), 1800),
    ];
    const interval = setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
    }, 1000);
    return () => {
      timers.forEach(clearTimeout);
      clearInterval(interval);
    };
  }, []);

  return (
    <section
      aria-label="Analyzing prescription"
      className="mx-auto my-8 max-w-2xl rounded-2xl border border-white/15 bg-gradient-to-b from-zinc-900/90 to-black p-6 shadow-2xl backdrop-blur-xl sm:p-8"
    >
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-manrope text-xl font-bold tracking-tight text-white sm:text-2xl">
            Analyzing Your Prescription
          </h2>
          <p className="mt-1 text-sm text-zinc-400 sm:text-base">
            Scanning <strong className="font-semibold text-[#ef233c]">{fileName}</strong>
          </p>
        </div>
        <span className="rounded-full border border-[#ef233c]/40 bg-[#ef233c]/15 px-3.5 py-1 text-xs font-bold uppercase tracking-wider text-red-200">
          Step {activeStep + 1} of {SCAN_STEPS.length} &bull; {elapsedSeconds}s
        </span>
      </div>

      <progress
        value={activeStep + 1}
        max={SCAN_STEPS.length}
        aria-label="Prescription scanning progress"
        className="mb-6 h-2 w-full overflow-hidden rounded-full accent-[#ef233c]"
      />

      <div role="status" aria-live="polite" className="sr-only">
        {SCAN_STEPS[activeStep].title}: {SCAN_STEPS[activeStep].detail}
      </div>

      <ol className="space-y-3">
        {SCAN_STEPS.map((step, index) => {
          const isDone = index < activeStep;
          const isCurrent = index === activeStep;
          return (
            <li
              key={step.title}
              className={`flex items-start gap-3.5 rounded-xl border p-3.5 transition ${
                isCurrent
                  ? 'border-[#ef233c]/60 bg-[#ef233c]/10 shadow-[0_0_24px_rgba(239,35,60,0.12)]'
                  : isDone
                  ? 'border-emerald-500/40 bg-emerald-950/30'
                  : 'border-white/10 bg-white/[0.02] opacity-70'
              }`}
            >
              <div className="mt-0.5 shrink-0">
                {isDone ? (
                  <CheckCircle2 className="h-5 w-5 text-emerald-400" aria-hidden="true" />
                ) : isCurrent ? (
                  <Loader2 className="cb-spin h-5 w-5 text-[#ef233c]" aria-hidden="true" />
                ) : (
                  <Circle className="h-5 w-5 text-zinc-500" aria-hidden="true" />
                )}
              </div>
              <div>
                <p className="font-manrope text-base font-bold text-white">{step.title}</p>
                <p className="text-sm text-zinc-400">{step.detail}</p>
              </div>
            </li>
          );
        })}
      </ol>

      <div className="mt-6 flex items-center gap-2.5 rounded-xl border border-white/10 bg-black/70 px-4 py-3 text-sm font-medium text-zinc-300">
        <Lock className="h-4 w-4 shrink-0 text-[#ef233c]" aria-hidden="true" />
        <span>
          Zero-Retention Privacy: temporary file is purged immediately after OCR extraction. Local
          CPU inference typically completes in 3–8 seconds.
        </span>
      </div>
    </section>
  );
}
