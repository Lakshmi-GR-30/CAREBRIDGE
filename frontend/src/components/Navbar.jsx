import { ArrowRight, ScanLine } from 'lucide-react';

export default function Navbar({ onScanNew, onNavigateSection, hasResults, isAnalyzing }) {
  return (
    <>
      <div className="gradient-blur" aria-hidden="true" />
      <header className="fixed top-0 left-0 z-50 w-full px-4 pt-4 sm:pt-5">
        <nav
          aria-label="Primary"
          className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 rounded-full border border-white/10 bg-black/75 px-5 py-2.5 shadow-2xl backdrop-blur-xl sm:px-6"
        >
          <a
            href="#top"
            onClick={(e) => {
              if (hasResults) {
                e.preventDefault();
                onNavigateSection('top');
              }
            }}
            className="flex items-center gap-3 rounded-full px-1 py-1 text-left no-underline"
          >
            <div className="flex h-7 w-7 items-center justify-center rounded-lg border border-white/10 bg-white/5">
              <div className="h-3.5 w-3.5 rotate-45 rounded-sm bg-[#ef233c] shadow-[0_0_12px_rgba(239,35,60,0.75)]" />
            </div>
            <div>
              <span className="block font-manrope text-lg font-extrabold tracking-tight text-white">
                CAREBRIDGE<span className="text-[#ef233c]">.AI</span>
              </span>
            </div>
          </a>

          <div className="hidden items-center gap-7 md:flex">
            <a
              href="#how-it-works"
              onClick={(e) => {
                if (hasResults) {
                  e.preventDefault();
                  onNavigateSection('how-it-works');
                }
              }}
              className="text-sm font-medium text-zinc-400 transition-colors hover:text-white"
            >
              How It Works
            </a>
            <a
              href="#safety-standards"
              onClick={(e) => {
                if (hasResults) {
                  e.preventDefault();
                  onNavigateSection('safety-standards');
                }
              }}
              className="text-sm font-medium text-zinc-400 transition-colors hover:text-white"
            >
              Safety Standards
            </a>
            <a
              href="#upload-card"
              onClick={(e) => {
                if (hasResults) {
                  e.preventDefault();
                  onNavigateSection('upload-card');
                }
              }}
              className="text-sm font-medium text-zinc-400 transition-colors hover:text-white"
            >
              Upload Rx
            </a>
          </div>

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={onScanNew}
              disabled={isAnalyzing}
              className="group relative inline-flex min-h-[40px] cursor-pointer items-center justify-center overflow-hidden rounded-full bg-white/5 px-5 py-2 transition-transform active:scale-95 disabled:opacity-50"
            >
              <span className="absolute inset-0 rounded-full border border-white/15" />
              <span className="absolute inset-[-100%] bg-[conic-gradient(from_90deg_at_50%_50%,transparent_0%,transparent_75%,#ef233c_100%)] opacity-0 transition-opacity group-hover:opacity-100 motion-safe:animate-[spin_3s_linear_infinite]" />
              <span className="absolute inset-[1px] rounded-full bg-black" />
              <span className="relative z-10 flex items-center gap-2 font-manrope text-xs font-bold uppercase tracking-wider text-white">
                <ScanLine className="h-3.5 w-3.5 text-[#ef233c]" aria-hidden="true" />
                <span>{isAnalyzing ? 'Scanning...' : 'Scan Prescription'}</span>
                <ArrowRight
                  className="h-3.5 w-3.5 text-zinc-400 transition-transform group-hover:translate-x-0.5 group-hover:text-white"
                  aria-hidden="true"
                />
              </span>
            </button>
          </div>
        </nav>
      </header>
    </>
  );
}
