import { useState } from 'react';
import {
  Sparkles,
  UploadCloud,
  Camera,
  Lock,
  AlertCircle,
  BookOpenCheck,
  ShieldAlert,
  FileSearch,
  ArrowRight,
  MessageSquareText,
} from 'lucide-react';

export default function HeroLanding({
  onOpenFilePicker,
  onOpenCamera,
  onFileSelected,
  onLoadSample,
  isLoading,
  errorMessage,
}) {
  const [isDragging, setIsDragging] = useState(false);

  const handleFiles = (fileList) => {
    const file = fileList?.[0];
    if (file) {
      onFileSelected(file);
    }
  };

  const handleDrop = (event) => {
    event.preventDefault();
    setIsDragging(false);
    if (!isLoading) {
      handleFiles(event.dataTransfer?.files);
    }
  };

  return (
    <div id="top" className="space-y-24 pb-8">
      {/* Hero + Upload Workspace */}
      <section aria-labelledby="hero-heading" className="pt-8 lg:pt-12">
        <div className="grid grid-cols-1 items-center gap-10 lg:grid-cols-12 lg:gap-12">
          {/* Left Column: Red Noir Display Typography & Primary Actions */}
          <div className="space-y-7 lg:col-span-6">
            <div className="animate-fade-up inline-flex items-center gap-2.5 rounded-full border border-white/10 bg-white/5 px-4 py-1.5 backdrop-blur-md">
              <span className="relative flex h-2 w-2" aria-hidden="true">
                <span className="noir-ping absolute inline-flex h-full w-full rounded-full bg-red-400 opacity-75" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-[#ef233c]" />
              </span>
              <span className="font-manrope text-xs font-medium tracking-wide text-red-100/90">
                Offline Clinical Triage &bull; Ollama + EasyOCR
              </span>
              <ArrowRight className="h-3 w-3 text-[#ef233c]" aria-hidden="true" />
            </div>

            <h1
              id="hero-heading"
              className="animate-fade-up font-manrope text-4xl font-semibold leading-[1.08] tracking-tighter sm:text-5xl lg:text-6xl"
              style={{ animationDelay: '0.08s' }}
            >
              <span className="block bg-gradient-to-b from-white via-white to-white/45 bg-clip-text text-transparent">
                Prescription Clarity
              </span>
              <span className="block bg-gradient-to-b from-white via-white to-white/45 bg-clip-text text-transparent">
                Engineered for{' '}
                <span className="relative inline-block text-[#ef233c]">
                  Safety
                  <svg
                    aria-hidden="true"
                    className="absolute -bottom-2 left-0 h-3 w-full text-[#ef233c] opacity-75"
                    viewBox="0 0 100 10"
                    preserveAspectRatio="none"
                  >
                    <path d="M0 5 Q 50 10 100 5" stroke="currentColor" strokeWidth="2.2" fill="none" />
                  </svg>
                </span>
              </span>
            </h1>

            <p
              className="animate-fade-up max-w-xl text-base leading-relaxed text-zinc-400 sm:text-lg"
              style={{ animationDelay: '0.16s' }}
            >
              CAREBRIDGE AI decodes medical shorthand, screens confirmed medicines for drug-drug
              interactions, and quarantines unclear handwriting instead of guessing. Informational
              guidance only—never a diagnosis or prescription.
            </p>

            <div
              className="animate-fade-up flex flex-wrap items-center gap-4 pt-1"
              style={{ animationDelay: '0.24s' }}
            >
              <button
                type="button"
                onClick={onLoadSample}
                disabled={isLoading}
                className="shiny-cta group inline-flex min-h-[50px] items-center gap-2.5 px-7 py-3.5 text-sm font-semibold text-white transition active:scale-95 disabled:opacity-50"
              >
                <Sparkles className="relative z-10 h-4 w-4 text-[#ef233c]" aria-hidden="true" />
                <span className="relative z-10">Try Sample Prescription</span>
                <ArrowRight
                  className="relative z-10 h-4 w-4 transition-transform group-hover:translate-x-1"
                  aria-hidden="true"
                />
              </button>

              <a
                href="#how-it-works"
                className="inline-flex min-h-[50px] items-center gap-2 rounded-full border border-zinc-800 bg-zinc-900/80 px-6 py-3.5 text-sm font-medium text-zinc-300 transition hover:border-zinc-700 hover:bg-zinc-800 hover:text-white"
              >
                <span>See how it protects you</span>
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </a>
            </div>
          </div>

          {/* Right Column: Red Noir Glass Upload Station */}
          <div className="animate-fade-up lg:col-span-6" style={{ animationDelay: '0.2s' }}>
            <div
              id="upload-card"
              onDragOver={(e) => {
                e.preventDefault();
                setIsDragging(true);
              }}
              onDragLeave={() => setIsDragging(false)}
              onDrop={handleDrop}
              className={`group relative overflow-hidden rounded-2xl border-2 border-dashed p-7 text-center backdrop-blur-xl transition-all sm:p-9 ${
                isDragging
                  ? 'border-[#ef233c] bg-[#ef233c]/10 shadow-[0_0_40px_rgba(239,35,60,0.2)]'
                  : 'border-white/15 bg-gradient-to-b from-zinc-900/75 to-black/90 hover:border-white/25'
              }`}
            >
              <div
                aria-hidden="true"
                className="pointer-events-none absolute inset-0 opacity-40 transition-opacity group-hover:opacity-70"
                style={{
                  background:
                    'radial-gradient(circle at top right, rgba(239, 35, 60, 0.16), transparent 60%)',
                }}
              />

              <div className="relative z-10">
                <div className="mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-2xl border border-[#ef233c]/30 bg-[#ef233c]/10 text-[#ef233c] shadow-[0_0_24px_rgba(239,35,60,0.18)]">
                  <UploadCloud className="h-8 w-8" aria-hidden="true" />
                </div>

                <h2 className="font-manrope text-2xl font-bold tracking-tight text-white">
                  Upload Your Prescription
                </h2>
                <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-zinc-400 sm:text-base">
                  Drag and drop an image or PDF here, or choose from your device. Supports{' '}
                  <strong className="font-semibold text-white">JPG</strong>,{' '}
                  <strong className="font-semibold text-white">PNG</strong>, and{' '}
                  <strong className="font-semibold text-white">PDF</strong>.
                </p>

                <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
                  <button
                    type="button"
                    onClick={onOpenFilePicker}
                    disabled={isLoading}
                    className="inline-flex min-h-[48px] cursor-pointer items-center justify-center gap-2.5 rounded-full bg-[#ef233c] px-6 py-3 text-sm font-bold uppercase tracking-wider text-white shadow-[0_0_25px_rgba(239,35,60,0.35)] transition hover:bg-red-600 disabled:opacity-50"
                  >
                    <UploadCloud className="h-4 w-4" aria-hidden="true" />
                    <span>Choose File</span>
                  </button>

                  <button
                    type="button"
                    onClick={onOpenCamera}
                    disabled={isLoading}
                    className="inline-flex min-h-[48px] cursor-pointer items-center justify-center gap-2 rounded-full border border-white/15 bg-white/5 px-5 py-3 text-sm font-bold uppercase tracking-wider text-zinc-200 transition hover:border-white/30 hover:bg-white/10 hover:text-white disabled:opacity-50"
                  >
                    <Camera className="h-4 w-4 text-[#ef233c]" aria-hidden="true" />
                    <span>Use Camera</span>
                  </button>
                </div>

                <div className="mt-6 inline-flex items-center justify-center gap-2 rounded-full border border-white/10 bg-black/70 px-4 py-1.5 text-xs font-medium text-zinc-300">
                  <Lock className="h-3.5 w-3.5 text-[#ef233c]" aria-hidden="true" />
                  <span>Processed locally in memory &bull; Deleted immediately</span>
                </div>

                {errorMessage && (
                  <div
                    role="alert"
                    className="mt-5 flex items-start gap-2.5 rounded-xl border border-[#ef233c]/60 bg-[#ef233c]/15 p-4 text-left text-sm font-medium text-red-100"
                  >
                    <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-[#ef233c]" aria-hidden="true" />
                    <span>{errorMessage}</span>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* Local Technology Stack Strip */}
        <div className="mt-20 border-y border-white/10 bg-white/[0.02] py-7 backdrop-blur-sm">
          <div className="flex flex-col items-center gap-6 md:flex-row md:justify-between">
            <p className="shrink-0 font-manrope text-xs font-bold uppercase tracking-widest text-zinc-500">
              Powered locally by:
            </p>
            <div className="flex flex-wrap items-center justify-center gap-6 text-sm font-semibold text-zinc-300 sm:gap-10">
              <span className="inline-flex items-center gap-2 font-manrope">
                <span className="h-2 w-2 rounded-full bg-[#ef233c]" aria-hidden="true" />
                Ollama (qwen2.5:1.5b)
              </span>
              <span className="inline-flex items-center gap-2 font-manrope">
                <span className="h-2 w-2 rounded-full bg-zinc-500" aria-hidden="true" />
                EasyOCR + OpenCV
              </span>
              <span className="inline-flex items-center gap-2 font-manrope">
                <span className="h-2 w-2 rounded-full bg-zinc-500" aria-hidden="true" />
                SQLite 222+ Drugs
              </span>
              <span className="inline-flex items-center gap-2 font-manrope">
                <span className="h-2 w-2 rounded-full bg-zinc-500" aria-hidden="true" />
                nomic-embed-text RAG
              </span>
              <span className="inline-flex items-center gap-2 font-manrope">
                <span className="h-2 w-2 rounded-full bg-emerald-500" aria-hidden="true" />
                Zero PHI Retention
              </span>
            </div>
          </div>
        </div>
      </section>

      {/* Bento Grid: How CAREBRIDGE AI Protects You */}
      <section id="how-it-works" aria-labelledby="protects-heading" className="scroll-mt-28 space-y-12">
        <div className="mx-auto max-w-3xl text-center">
          <h2
            id="protects-heading"
            className="font-manrope text-3xl font-semibold tracking-tight text-white sm:text-5xl"
          >
            The Clinical Guardrail Architecture for <br className="hidden sm:inline" />
            <span className="text-[#ef233c]">Safer Prescriptions</span>
          </h2>
          <p className="mt-4 text-base font-light text-zinc-400 sm:text-lg">
            Deterministic safety checks run before AI summarization so clarity never relies on
            guesswork.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
          {/* Large Hero Bento Card */}
          <article className="group relative overflow-hidden rounded-xl border border-white/10 bg-gradient-to-b from-zinc-900/60 to-black p-7 transition-colors hover:border-white/20 lg:col-span-2 lg:row-span-2 lg:p-8">
            <div className="relative z-10 flex h-full flex-col">
              <div className="mb-6 inline-flex w-fit rounded-lg border border-white/10 bg-white/5 p-3 text-[#ef233c]">
                <ShieldAlert className="h-6 w-6" aria-hidden="true" />
              </div>
              <h3 className="mb-3 font-manrope text-2xl font-semibold tracking-tight text-white sm:text-3xl">
                1. Deterministic Interaction &amp; Duplicate Screening
              </h3>
              <p className="text-base leading-relaxed text-zinc-400">
                Runs rule-based SQLite checks across every confirmed medicine to surface{' '}
                <strong className="font-semibold text-white">Major</strong> and{' '}
                <strong className="font-semibold text-white">Moderate</strong> drug-drug interactions
                as well as duplicate active ingredients hidden across different brand names.
              </p>
              <div className="mt-8 flex items-center justify-between pt-4 text-xs font-mono uppercase tracking-widest text-[#ef233c]">
                <span>TIER 1 &bull; PRIORITY SAFETY GATE</span>
                <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" aria-hidden="true" />
              </div>
            </div>
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-0 opacity-0 transition-opacity group-hover:opacity-100"
              style={{
                background: 'radial-gradient(circle at top right, rgba(239,35,60,0.12), transparent 65%)',
              }}
            />
          </article>

          {/* Top-right Wide Bento Card */}
          <article className="group relative overflow-hidden rounded-xl border border-white/10 bg-zinc-950 p-7 transition-colors hover:border-white/20 lg:col-span-2">
            <div className="relative z-10">
              <div className="mb-4 inline-flex rounded-lg border border-white/10 bg-white/5 p-3 text-amber-400">
                <FileSearch className="h-6 w-6" aria-hidden="true" />
              </div>
              <h3 className="mb-2 font-manrope text-xl font-semibold text-white sm:text-2xl">
                2. Strict &lt; 0.70 Confidence &amp; LASA Quarantine
              </h3>
              <p className="text-sm leading-relaxed text-zinc-400 sm:text-base">
                Any blurry line below <strong className="font-semibold text-white">0.70</strong> OCR
                confidence, missing strength, or Look-Alike Sound-Alike ambiguity is isolated into
                a pharmacist checklist—never guessed by the LLM.
              </p>
            </div>
          </article>

          {/* Bottom-right Split Cards */}
          <article className="group relative overflow-hidden rounded-xl border border-white/10 bg-zinc-950 p-7 transition-colors hover:border-white/20">
            <div className="relative z-10">
              <div className="mb-4 inline-flex rounded-lg border border-white/10 bg-white/5 p-3 text-emerald-400">
                <BookOpenCheck className="h-6 w-6" aria-hidden="true" />
              </div>
              <h3 className="mb-2 font-manrope text-lg font-semibold text-white">
                3. Shorthand Decoder
              </h3>
              <p className="text-sm leading-relaxed text-zinc-400">
                Translates <code className="text-zinc-200">1-0-1</code>,{' '}
                <code className="text-zinc-200">OD</code>, <code className="text-zinc-200">BD</code>,{' '}
                <code className="text-zinc-200">AC</code>, and <code className="text-zinc-200">PC</code>{' '}
                into clear Morning/Afternoon/Night schedules.
              </p>
            </div>
          </article>

          <article className="group relative overflow-hidden rounded-xl border border-white/10 bg-zinc-950 p-7 transition-colors hover:border-white/20">
            <div className="relative z-10">
              <div className="mb-4 inline-flex rounded-lg border border-white/10 bg-white/5 p-3 text-red-400">
                <MessageSquareText className="h-6 w-6" aria-hidden="true" />
              </div>
              <h3 className="mb-2 font-manrope text-lg font-semibold text-white">
                4. Grounded Q&amp;A
              </h3>
              <p className="text-sm leading-relaxed text-zinc-400">
                Local Ollama chat answers follow-ups from verified monographs while refusing
                diagnostic or prescribing requests.
              </p>
            </div>
          </article>
        </div>
      </section>

      {/* Crimson Feature / Safety Banner (matching reference testimonial banner) */}
      <section
        id="safety-standards"
        aria-labelledby="promise-heading"
        className="scroll-mt-28 rounded-2xl bg-[#ef233c] px-6 py-12 text-black shadow-[0_0_50px_rgba(239,35,60,0.2)] sm:px-10 sm:py-16"
      >
        <div className="mx-auto flex max-w-5xl flex-col items-start justify-between gap-8 lg:flex-row lg:items-center">
          <div className="max-w-2xl space-y-3">
            <span className="inline-block rounded-full bg-black px-3 py-1 font-manrope text-[11px] font-extrabold uppercase tracking-widest text-white">
              Privacy &amp; Clinical Boundary
            </span>
            <h2
              id="promise-heading"
              className="font-manrope text-2xl font-extrabold leading-tight tracking-tight text-black sm:text-4xl"
            >
              “Educational clarity without storing patient files or fabricating unclear doses.”
            </h2>
            <p className="text-base font-medium leading-relaxed text-black/80">
              CAREBRIDGE AI operates strictly as an offline educational companion. Uploaded images
              and PDFs are purged from disk immediately in a <code className="font-bold">finally</code>{' '}
              block after OCR extraction.
            </p>
          </div>

          <div className="flex shrink-0 flex-wrap gap-2.5 lg:flex-col lg:items-end">
            <span className="rounded-full bg-black px-4 py-2 text-xs font-extrabold uppercase tracking-wider text-white">
              Non-Diagnostic Guardrails
            </span>
            <span className="rounded-full bg-black px-4 py-2 text-xs font-extrabold uppercase tracking-wider text-white">
              &lt; 0.70 Confidence Gating
            </span>
            <span className="rounded-full bg-black px-4 py-2 text-xs font-extrabold uppercase tracking-wider text-white">
              Zero PHI Storage
            </span>
          </div>
        </div>
      </section>
    </div>
  );
}
