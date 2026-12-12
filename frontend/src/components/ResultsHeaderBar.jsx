import { Info, UploadCloud, Camera, Sparkles, AlertCircle } from 'lucide-react';

export default function ResultsHeaderBar({
  fileName,
  processingTimeSeconds,
  onOpenFilePicker,
  onOpenCamera,
  onLoadSample,
  errorMessage,
}) {
  return (
    <div className="mb-6 space-y-3">
      <div
        role="note"
        aria-label="Permanent medical safety disclaimer"
        className="flex flex-col gap-4 rounded-2xl border border-white/10 bg-gradient-to-b from-zinc-900/80 to-black p-4 shadow-xl backdrop-blur-xl lg:flex-row lg:items-center lg:justify-between"
      >
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-[#ef233c]/30 bg-[#ef233c]/10 text-[#ef233c]">
            <Info className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <p className="text-sm font-medium text-zinc-200 sm:text-base">
              Informational support only — CAREBRIDGE AI explains existing prescriptions and does{' '}
              <strong className="font-bold text-white">not</strong> diagnose, prescribe, or replace
              your doctor or pharmacist.
            </p>
            <p className="mt-1 text-sm font-medium text-zinc-400">
              Active document: <span className="font-bold text-white">{fileName}</span>
              {processingTimeSeconds !== undefined && processingTimeSeconds !== null && (
                <span className="ml-2 inline-flex items-center rounded-full border border-[#ef233c]/40 bg-[#ef233c]/15 px-2.5 py-0.5 text-xs font-bold text-red-200">
                  Analyzed in {Number(processingTimeSeconds).toFixed(2)}s
                </span>
              )}
            </p>
          </div>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={onOpenFilePicker}
            className="inline-flex min-h-[44px] cursor-pointer items-center gap-2 rounded-full bg-[#ef233c] px-4 py-2 text-sm font-bold text-white shadow-[0_0_20px_rgba(239,35,60,0.3)] transition hover:bg-red-600"
          >
            <UploadCloud className="h-4 w-4" aria-hidden="true" />
            <span>Upload Another</span>
          </button>

          <button
            type="button"
            onClick={onOpenCamera}
            className="inline-flex min-h-[44px] cursor-pointer items-center gap-2 rounded-full border border-white/15 bg-white/5 px-4 py-2 text-sm font-bold text-zinc-200 transition hover:border-white/30 hover:bg-white/10 hover:text-white"
          >
            <Camera className="h-4 w-4 text-[#ef233c]" aria-hidden="true" />
            <span>Scan Camera</span>
          </button>

          <button
            type="button"
            onClick={onLoadSample}
            className="inline-flex min-h-[44px] items-center gap-2 rounded-full border border-white/15 bg-zinc-900 px-4 py-2 text-sm font-bold text-zinc-300 transition hover:bg-zinc-800 hover:text-white"
          >
            <Sparkles className="h-4 w-4 text-[#ef233c]" aria-hidden="true" />
            <span>Try Sample</span>
          </button>
        </div>
      </div>

      {errorMessage && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-xl border border-[#ef233c]/60 bg-[#ef233c]/15 p-3.5 text-sm font-medium text-red-100 sm:text-base"
        >
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-[#ef233c]" aria-hidden="true" />
          <span>{errorMessage}</span>
        </div>
      )}
    </div>
  );
}
