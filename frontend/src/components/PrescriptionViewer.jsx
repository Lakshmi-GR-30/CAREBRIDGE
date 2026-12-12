import { useState } from 'react';
import {
  ZoomIn,
  ZoomOut,
  RotateCcw,
  Eye,
  Lock,
  FileText,
  CheckCircle2,
  AlertTriangle,
} from 'lucide-react';

export default function PrescriptionViewer({
  previewUrl,
  fileName,
  isPdf,
  overlayBoxes = [],
  confirmedCount = 0,
  uncertainCount = 0,
}) {
  const [zoom, setZoom] = useState(1);
  const [showHighlights, setShowHighlights] = useState(true);

  const zoomIn = () => setZoom((z) => Math.min(2.2, Number((z + 0.2).toFixed(2))));
  const zoomOut = () => setZoom((z) => Math.max(0.6, Number((z - 0.2).toFixed(2))));
  const resetZoom = () => setZoom(1);

  return (
    <section
      aria-label="Uploaded prescription visual proof"
      className="flex flex-col gap-4 lg:sticky lg:top-24"
    >
      <div className="rounded-2xl border border-white/10 bg-gradient-to-b from-zinc-900/75 to-black p-4 shadow-2xl backdrop-blur-xl sm:p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
          <div>
            <h2 className="font-manrope text-lg font-bold text-white">Visual Proof Viewer</h2>
            <p className="text-sm text-zinc-400">Cross-check extracted medicines against the original</p>
          </div>

          <div className="flex items-center gap-1.5" role="group" aria-label="Zoom controls">
            <button
              type="button"
              onClick={zoomOut}
              aria-label="Zoom out prescription image"
              className="inline-flex min-h-[40px] min-w-[40px] items-center justify-center rounded-lg border border-white/15 bg-white/5 text-zinc-200 transition hover:bg-white/10 hover:text-white"
            >
              <ZoomOut className="h-4 w-4" aria-hidden="true" />
            </button>
            <span className="min-w-[54px] text-center text-sm font-bold text-white">
              {Math.round(zoom * 100)}%
            </span>
            <button
              type="button"
              onClick={zoomIn}
              aria-label="Zoom in prescription image"
              className="inline-flex min-h-[40px] min-w-[40px] items-center justify-center rounded-lg border border-white/15 bg-white/5 text-zinc-200 transition hover:bg-white/10 hover:text-white"
            >
              <ZoomIn className="h-4 w-4" aria-hidden="true" />
            </button>
            <button
              type="button"
              onClick={resetZoom}
              aria-label="Reset zoom to 100%"
              className="inline-flex min-h-[40px] items-center gap-1 rounded-lg border border-white/15 bg-white/5 px-2.5 text-sm font-semibold text-zinc-200 transition hover:bg-white/10 hover:text-white"
            >
              <RotateCcw className="h-4 w-4" aria-hidden="true" />
              <span>Reset</span>
            </button>
          </div>
        </div>

        {/* Toggleable OCR Confidence Highlights */}
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/10 bg-black/70 px-3.5 py-2.5">
          <button
            type="button"
            aria-pressed={showHighlights}
            onClick={() => setShowHighlights((prev) => !prev)}
            className={`inline-flex min-h-[40px] items-center gap-2 rounded-full px-3.5 py-1.5 text-xs font-bold uppercase tracking-wider transition ${
              showHighlights
                ? 'bg-[#ef233c] text-white shadow-[0_0_16px_rgba(239,35,60,0.35)]'
                : 'border border-white/15 bg-white/5 text-zinc-300 hover:bg-white/10 hover:text-white'
            }`}
          >
            <Eye className="h-4 w-4" aria-hidden="true" />
            <span>OCR Highlights: {showHighlights ? 'ON' : 'OFF'}</span>
          </button>

          {showHighlights && (
            <div className="flex flex-wrap items-center gap-3 text-sm font-semibold">
              <span className="inline-flex items-center gap-1 text-emerald-300">
                <CheckCircle2 className="h-4 w-4 text-emerald-400" aria-hidden="true" />
                Verified ({confirmedCount})
              </span>
              <span className="inline-flex items-center gap-1 text-amber-300">
                <AlertTriangle className="h-4 w-4 text-amber-400" aria-hidden="true" />
                Uncertain ({uncertainCount})
              </span>
            </div>
          )}
        </div>

        {/* Scrollable Zoom Viewport */}
        <div className="max-h-[540px] overflow-auto rounded-xl border border-white/10 bg-zinc-950 p-3">
          {isPdf ? (
            <div
              style={{ transform: `scale(${zoom})`, transformOrigin: 'top left' }}
              className="rounded-xl border border-white/10 bg-zinc-900/90 p-5 transition-transform duration-150"
            >
              <div className="flex items-center gap-3 border-b border-white/10 pb-3">
                <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-[#ef233c]/15 text-[#ef233c]">
                  <FileText className="h-6 w-6" aria-hidden="true" />
                </div>
                <div>
                  <p className="font-manrope text-base font-bold text-white">PDF Prescription Uploaded</p>
                  <p className="text-sm text-zinc-400">{fileName}</p>
                </div>
              </div>
              {previewUrl && (
                <>
                  <iframe
                    title={`PDF preview of ${fileName}`}
                    src={previewUrl}
                    className="mt-4 h-[400px] w-full rounded-lg border border-white/10 bg-white"
                  />
                  <div className="mt-2 text-right">
                    <a
                      href={previewUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="text-sm font-semibold text-[#ef233c] underline hover:text-red-400"
                    >
                      Open PDF in new tab
                    </a>
                  </div>
                </>
              )}
            </div>
          ) : (
            <div
              style={{ width: `${Math.round(zoom * 100)}%` }}
              className="relative mx-auto min-w-[260px] transition-all duration-150"
            >
              <img
                src={previewUrl}
                alt={`Uploaded prescription ${fileName}`}
                className="block h-auto w-full rounded-lg border border-white/15 bg-white shadow-lg"
              />

              {/* Highlight overlays on sample prescription */}
              {showHighlights && overlayBoxes.length > 0 && (
                <div className="pointer-events-none absolute inset-0">
                  {overlayBoxes.map((box) => {
                    const isVerified = box.status === 'verified';
                    return (
                      <div
                        key={box.id}
                        style={{
                          top: `${box.topPct}%`,
                          left: `${box.leftPct}%`,
                          width: `${box.widthPct}%`,
                          height: `${box.heightPct}%`,
                        }}
                        className={`absolute rounded-md ${
                          isVerified
                            ? 'border-2 border-emerald-500 bg-emerald-500/20'
                            : 'border-2 border-dashed border-amber-500 bg-amber-500/25'
                        }`}
                      >
                        <span
                          className={`absolute -top-5 right-0 rounded px-1.5 py-0.5 text-[11px] font-bold shadow-sm ${
                            isVerified
                              ? 'bg-emerald-600 text-white'
                              : 'bg-amber-600 text-black'
                          }`}
                        >
                          {box.label}
                        </span>
                      </div>
                    );
                  })}
                </div>
              )}

              {/* Summary confidence badge strip for custom uploaded images */}
              {showHighlights && overlayBoxes.length === 0 && (
                <div className="mt-3 flex flex-wrap gap-2 rounded-lg border border-white/10 bg-black/80 p-2.5 text-sm font-semibold">
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-950/50 px-3 py-1 text-emerald-200">
                    <CheckCircle2 className="h-4 w-4 text-emerald-400" aria-hidden="true" />
                    {confirmedCount} Verified Line{confirmedCount === 1 ? '' : 's'} (&ge; 0.70)
                  </span>
                  {uncertainCount > 0 && (
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-dashed border-amber-500/50 bg-amber-950/50 px-3 py-1 text-amber-200">
                      <AlertTriangle className="h-4 w-4 text-amber-400" aria-hidden="true" />
                      {uncertainCount} Flagged Line{uncertainCount === 1 ? '' : 's'}
                    </span>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Zero-Retention Privacy Trust Card */}
      <div className="flex items-start gap-3 rounded-xl border border-white/10 bg-zinc-950/90 p-4 shadow-lg">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-[#ef233c]/30 bg-[#ef233c]/10 text-[#ef233c]">
          <Lock className="h-5 w-5" aria-hidden="true" />
        </div>
        <p className="text-sm font-medium text-zinc-300 sm:text-base">
          <strong className="font-bold text-white">Zero-Retention Privacy:</strong> Uploaded files
          are purged from memory immediately after extraction.
        </p>
      </div>
    </section>
  );
}
