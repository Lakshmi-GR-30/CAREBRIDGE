import { useEffect, useRef, useState } from 'react';
import Navbar from './components/Navbar.jsx';
import HeroLanding from './components/HeroLanding.jsx';
import ScanningLoader from './components/ScanningLoader.jsx';
import ResultsHeaderBar from './components/ResultsHeaderBar.jsx';
import PrescriptionViewer from './components/PrescriptionViewer.jsx';
import SafetyAlerts from './components/SafetyAlerts.jsx';
import UncertaintyChecklist from './components/UncertaintyChecklist.jsx';
import VerifiedMedicines from './components/VerifiedMedicines.jsx';
import FollowUpChat from './components/FollowUpChat.jsx';
import CameraScannerModal from './components/CameraScannerModal.jsx';
import Footer from './components/Footer.jsx';
import {
  SAMPLE_OCR_OVERLAY_BOXES,
  SAMPLE_PRESCRIPTION_IMAGE_URL,
  SAMPLE_TRIAGE_RESULT,
} from './data/samplePrescription.js';

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000';

function offlineChatFallback(question, triageData) {
  const q = question.toLowerCase();
  if (/\b(diagnos|disease|prescribe|what should i take|stop|double)\b/.test(q)) {
    return {
      answer:
        'I cannot diagnose diseases, prescribe medicines, or recommend changing doses. Please consult your prescribing doctor or pharmacist.',
      refused: true,
    };
  }

  const refs = triageData.rag_references || [];
  const confirmed = triageData.confirmed_medicines || [];
  const uncertain = triageData.uncertain_items_requiring_verification || [];

  if (q.includes('fever')) {
    const feverMed = refs.find((r) =>
      String(r.documented_uses || '').toLowerCase().includes('fever')
    );
    if (feverMed) {
      return {
        answer: `${feverMed.medicine_name} (${feverMed.prescribed_dosage || ''}) is documented for fever reduction and mild-to-moderate pain relief.\n\nInstructions: ${feverMed.standard_instructions}\nSource: ${feverMed.source_name}`,
        refused: false,
      };
    }
  }

  if (q.includes('pharmacist') || q.includes('ask')) {
    if (uncertain.length > 0) {
      const lines = uncertain.map(
        (u) =>
          `• ${u.raw_text} — ${(u.reasons || []).join('; ')}${
            u.possible_matches?.length
              ? ` (Confirm between ${u.possible_matches.map((m) => m.name).join(' or ')})`
              : ''
          }`
      );
      return {
        answer: `Questions to ask your doctor or pharmacist:\n${lines.join('\n')}`,
        refused: false,
      };
    }
  }

  if (q.includes('schedule') || q.includes('summarize')) {
    const lines = confirmed.map(
      (m) =>
        `• ${m.medicine_name} (${m.dosage || 'dose N/A'}): ${
          m.frequency_plain_english || m.frequency || 'As directed'
        }${m.duration ? ` for ${m.duration}` : ''}`
    );
    return {
      answer: `Daily Schedule Summary:\n${lines.join('\n')}`,
      refused: false,
    };
  }

  return {
    answer:
      'Running in offline demo mode — ask about fever medicines, pharmacist verification questions, or your daily schedule.',
    refused: false,
  };
}

export default function App() {
  const [triageData, setTriageData] = useState(null);
  const [previewUrl, setPreviewUrl] = useState('');
  const [fileName, setFileName] = useState('');
  const [isPdf, setIsPdf] = useState(false);
  const [isSampleMode, setIsSampleMode] = useState(false);
  const [usedOfflineFallback, setUsedOfflineFallback] = useState(false);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');
  const [chatMessages, setChatMessages] = useState([]);
  const [isSendingChat, setIsSendingChat] = useState(false);
  const [isCameraOpen, setIsCameraOpen] = useState(false);
  const globalFileInputRef = useRef(null);

  // Revoke object URLs created for uploaded previews
  useEffect(() => {
    return () => {
      if (previewUrl && previewUrl.startsWith('blob:')) {
        URL.revokeObjectURL(previewUrl);
      }
    };
  }, [previewUrl]);

  const handleOpenFilePicker = () => {
    if (!isAnalyzing) {
      globalFileInputRef.current?.click();
    }
  };

  const handleOpenCamera = () => {
    if (!isAnalyzing) {
      setIsCameraOpen(true);
    }
  };

  const handleNavigateSection = (sectionId) => {
    setTriageData(null);
    setErrorMessage('');
    setChatMessages([]);
    setIsSampleMode(false);
    setUsedOfflineFallback(false);
    setPreviewUrl('');
    setFileName('');
    setIsPdf(false);
    setTimeout(() => {
      if (sectionId === 'top') {
        window.scrollTo({ top: 0, behavior: 'smooth' });
      } else {
        document.getElementById(sectionId)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    }, 60);
  };

  const handleLoadSample = () => {
    setErrorMessage('');
    setPreviewUrl(SAMPLE_PRESCRIPTION_IMAGE_URL);
    setFileName('sample_prescription_demo.png');
    setIsPdf(false);
    setIsSampleMode(true);
    setUsedOfflineFallback(false);
    setTriageData(SAMPLE_TRIAGE_RESULT);
    setChatMessages([]);
  };

  const handleFileSelected = async (file) => {
    setErrorMessage('');
    const lowerName = file.name.toLowerCase();
    const isValidExt =
      lowerName.endsWith('.jpg') ||
      lowerName.endsWith('.jpeg') ||
      lowerName.endsWith('.png') ||
      lowerName.endsWith('.pdf');

    if (!isValidExt) {
      setErrorMessage('Please upload a JPG, PNG, or PDF prescription file.');
      return;
    }

    const objectUrl = URL.createObjectURL(file);
    setPreviewUrl(objectUrl);
    setFileName(file.name);
    setIsPdf(lowerName.endsWith('.pdf'));
    setIsSampleMode(false);
    setUsedOfflineFallback(false);
    setChatMessages([]);
    setIsAnalyzing(true);

    const formData = new FormData();
    formData.append('file', file);

    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 45000);

    try {
      const response = await fetch(`${API_BASE}/analyze-prescription`, {
        method: 'POST',
        body: formData,
        signal: controller.signal,
      });
      if (!response.ok) {
        const errBody = await response.json().catch(() => ({}));
        throw new Error(errBody.detail || `Backend returned status ${response.status}`);
      }
      const data = await response.json();
      setTriageData(data);
    } catch (err) {
      setTriageData(null);
      if (err?.name === 'AbortError') {
        setErrorMessage(
          'Analysis timed out after 45 seconds. Please check that the backend and Ollama are running and try again.'
        );
      } else if (err instanceof TypeError) {
        setErrorMessage(
          `Could not reach the CAREBRIDGE AI backend at ${API_BASE}. Make sure the FastAPI server is running on port 8000 and retry.`
        );
      } else {
        setErrorMessage(err.message || 'Failed to analyze prescription. Please retry.');
      }
    } finally {
      clearTimeout(timeoutId);
      setIsAnalyzing(false);
    }
  };

  const handleSendChat = async (question) => {
    if (!triageData) return;
    const nextUserMsg = { role: 'user', content: question };
    const updatedHistory = [...chatMessages, nextUserMsg];
    setChatMessages(updatedHistory);
    setIsSendingChat(true);

    const payload = {
      question,
      session_id: triageData.session_id,
      prescription_context: {
        confirmed_medicines: triageData.confirmed_medicines || [],
        uncertain_items_requiring_verification:
          triageData.uncertain_items_requiring_verification || [],
        rag_references: triageData.rag_references || [],
        safety_alerts: triageData.safety_alerts || {},
      },
      chat_history: chatMessages.map(({ role, content }) => ({ role, content })),
    };

    try {
      if (isSampleMode) {
        const fallback = offlineChatFallback(question, triageData);
        setChatMessages([
          ...updatedHistory,
          { role: 'assistant', content: fallback.answer, refused: fallback.refused },
        ]);
        return;
      }

      const response = await fetch(`${API_BASE}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        const errBody = await response.json().catch(() => ({}));
        throw new Error(errBody.detail || `Chat error (${response.status})`);
      }

      const reply = await response.json();
      setChatMessages([
        ...updatedHistory,
        {
          role: 'assistant',
          content: reply.answer,
          refused: Boolean(reply.refused),
        },
      ]);
    } catch (err) {
      setChatMessages([
        ...updatedHistory,
        {
          role: 'assistant',
          content:
            err?.message ||
            `Could not reach the CAREBRIDGE AI backend at ${API_BASE}/chat. Ensure the local backend and Ollama are running.`,
          refused: false,
        },
      ]);
    } finally {
      setIsSendingChat(false);
    }
  };

  const showResults = Boolean(triageData) && !isAnalyzing;
  const confirmedList =
    triageData?.confirmed_medicines || triageData?.verified_medicines || [];
  const uncertainList =
    triageData?.uncertain_items_requiring_verification || triageData?.uncertain_items || [];

  return (
    <div className="selection-red relative flex min-h-screen flex-col overflow-x-hidden bg-black text-white">
      {/* Global Red Noir Atmospheric Backdrop */}
      <div className="pointer-events-none fixed inset-0 z-0" aria-hidden="true">
        <div className="absolute inset-0 bg-gradient-to-b from-[#1a0505] via-black to-black" />
        <div className="stars-1 noir-stars-fast absolute left-0 top-0 h-[1px] w-[1px] bg-transparent" />
        <div className="stars-2 noir-stars-slow absolute left-0 top-0 h-[2px] w-[2px] bg-transparent" />
        <div className="absolute left-1/2 top-1/2 h-[780px] w-[780px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-red-600/[0.07] blur-[120px]" />
        <div className="noir-grid absolute inset-0" />
      </div>

      <input
        ref={globalFileInputRef}
        type="file"
        accept=".jpg,.jpeg,.png,.pdf"
        className="hidden"
        aria-label="Global prescription file input"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) handleFileSelected(file);
          e.target.value = '';
        }}
        disabled={isAnalyzing}
      />

      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      <Navbar
        onScanNew={handleOpenCamera}
        onNavigateSection={handleNavigateSection}
        hasResults={showResults}
        isAnalyzing={isAnalyzing}
      />

      <main
        id="main-content"
        tabIndex={-1}
        className="relative z-10 mx-auto w-full max-w-6xl flex-1 px-4 pb-8 pt-24 sm:px-6 sm:pt-28"
      >
        {isAnalyzing ? (
          <ScanningLoader fileName={fileName} />
        ) : showResults ? (
          <div>
            <ResultsHeaderBar
              fileName={fileName}
              processingTimeSeconds={triageData.processing_time_seconds}
              onOpenFilePicker={handleOpenFilePicker}
              onOpenCamera={handleOpenCamera}
              onLoadSample={handleLoadSample}
              errorMessage={errorMessage}
            />

            {usedOfflineFallback && (
              <div
                role="status"
                className="mb-5 rounded-xl border border-amber-500/50 bg-amber-950/35 px-4 py-3 text-base font-medium text-amber-200"
              >
                Backend at <code>{API_BASE}</code> could not be reached — displaying built-in
                fallback triage JSON for immediate preview.
              </div>
            )}

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-[42fr_58fr] lg:items-start">
              <PrescriptionViewer
                previewUrl={previewUrl}
                fileName={fileName}
                isPdf={isPdf}
                overlayBoxes={isSampleMode ? SAMPLE_OCR_OVERLAY_BOXES : []}
                confirmedCount={confirmedList.length}
                uncertainCount={uncertainList.length}
              />

              <div className="space-y-6">
                <SafetyAlerts safetyAlerts={triageData.safety_alerts || {}} />
                <UncertaintyChecklist uncertainItems={uncertainList} />
                <VerifiedMedicines
                  confirmedMedicines={confirmedList}
                  ragReferences={triageData.rag_references || []}
                />
                {triageData.explanation && (
                  <section
                    aria-label="Plain-language AI summary"
                    className="rounded-2xl border border-white/10 bg-gradient-to-b from-zinc-900/75 to-black p-4 shadow-xl sm:p-5"
                  >
                    <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
                      <h2 className="font-manrope text-lg font-extrabold text-white">
                        AI Plain-Language Summary
                      </h2>
                      {triageData.generation_mode && (
                        <span className="rounded-full border border-[#ef233c]/40 bg-[#ef233c]/15 px-3 py-0.5 text-xs font-bold text-red-200">
                          {triageData.generation_mode}
                        </span>
                      )}
                    </div>
                    <div className="whitespace-pre-line text-base leading-relaxed text-zinc-200">
                      {triageData.explanation}
                    </div>
                  </section>
                )}
                <FollowUpChat
                  messages={chatMessages}
                  onSendMessage={handleSendChat}
                  isSending={isSendingChat}
                />
              </div>
            </div>
          </div>
        ) : (
          <HeroLanding
            onOpenFilePicker={handleOpenFilePicker}
            onOpenCamera={handleOpenCamera}
            onFileSelected={handleFileSelected}
            onLoadSample={handleLoadSample}
            isLoading={isAnalyzing}
            errorMessage={errorMessage}
          />
        )}
      </main>

      <CameraScannerModal
        isOpen={isCameraOpen}
        onClose={() => setIsCameraOpen(false)}
        onCaptureFile={handleFileSelected}
        onFallbackFilePicker={handleOpenFilePicker}
      />

      <Footer />
    </div>
  );
}
