import { ShieldCheck } from 'lucide-react';

export default function Footer() {
  return (
    <footer className="relative mt-20 overflow-hidden border-t border-zinc-900 bg-black pb-10 pt-16">
      <div className="relative z-10 mx-auto max-w-6xl px-4 sm:px-6">
        <div className="grid grid-cols-1 gap-10 md:grid-cols-4">
          <div className="md:col-span-2">
            <div className="mb-4 flex items-center gap-2.5">
              <div className="h-4 w-4 rotate-45 rounded-sm bg-[#ef233c]" aria-hidden="true" />
              <span className="font-manrope text-xl font-extrabold tracking-tight text-white">
                CAREBRIDGE<span className="text-[#ef233c]">.AI</span>
              </span>
            </div>
            <p className="max-w-md text-sm leading-relaxed text-zinc-400">
              Smart Prescription Explainer &amp; Medicine Safety Assistant running locally with
              OpenCV, EasyOCR, deterministic SQLite checks, and local Ollama grounding.
            </p>
          </div>

          <div>
            <h3 className="mb-4 text-xs font-bold uppercase tracking-widest text-[#ef233c]">
              Safety Layers
            </h3>
            <ul className="space-y-2.5 text-sm text-zinc-400">
              <li>Tier 1: DDI &amp; Duplicate Screen</li>
              <li>Tier 2: &lt; 0.70 OCR &amp; LASA Gate</li>
              <li>Tier 3: Verified Monographs</li>
              <li>Tier 4: Grounded Local Q&amp;A</li>
            </ul>
          </div>

          <div>
            <h3 className="mb-4 text-xs font-bold uppercase tracking-widest text-[#ef233c]">
              Privacy Model
            </h3>
            <ul className="space-y-2.5 text-sm text-zinc-400">
              <li className="flex items-center gap-2 text-zinc-300">
                <ShieldCheck className="h-4 w-4 text-[#ef233c]" aria-hidden="true" />
                Zero PHI Stored on Disk
              </li>
              <li>100% Local Ollama Inference</li>
              <li>Strict Non-Diagnostic Guardrails</li>
            </ul>
          </div>
        </div>

        <p className="mt-10 rounded-xl border border-white/10 bg-zinc-950/70 p-4 text-xs leading-relaxed text-zinc-400 sm:text-sm">
          <strong className="text-zinc-200">Medical Disclaimer:</strong> CAREBRIDGE AI provides
          plain-language explanations of already-prescribed medicines and deterministic interaction
          screening for informational purposes only. It never diagnoses medical conditions, prescribes
          medicines, or substitutes for professional clinical judgment. Always confirm unclear
          handwriting, low-confidence items, and safety alerts with your doctor or licensed
          pharmacist.
        </p>

        {/* Reference-style oversized watermark wordmark */}
        <div
          aria-hidden="true"
          className="pointer-events-none flex select-none items-center justify-center py-6 opacity-25"
        >
          <span className="text-stroke font-manrope text-[11vw] font-extrabold leading-none tracking-tighter">
            CAREBRIDGE
          </span>
        </div>

        <div className="flex flex-col items-center justify-between gap-3 border-t border-zinc-900 pt-6 text-[11px] uppercase tracking-widest text-zinc-500 sm:flex-row">
          <p>CAREBRIDGE AI &bull; Local Offline Clinical Triage</p>
          <p>Zero-Retention Ephemeral Processing</p>
        </div>
      </div>
    </footer>
  );
}
