import { useId, useState } from 'react';
import { MessageSquare, Send, ShieldAlert, Loader2 } from 'lucide-react';

const QUICK_CHIPS = [
  'Which medicine is for fever?',
  'What should I ask my pharmacist?',
  'Summarize my daily schedule',
];

export default function FollowUpChat({
  messages = [],
  onSendMessage,
  isSending = false,
}) {
  const [inputValue, setInputValue] = useState('');
  const inputId = useId();

  const handleSubmit = (event) => {
    event.preventDefault();
    const trimmed = inputValue.trim();
    if (!trimmed || isSending) return;
    setInputValue('');
    onSendMessage(trimmed);
  };

  return (
    <section
      aria-labelledby="tier4-heading"
      className="rounded-2xl border border-white/10 bg-gradient-to-b from-zinc-900/80 to-black p-4 shadow-2xl backdrop-blur-xl sm:p-5"
    >
      <div className="mb-3 flex items-center gap-2.5">
        <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-white text-sm font-extrabold text-black">
          4
        </span>
        <h2 id="tier4-heading" className="font-manrope text-lg font-extrabold text-white">
          Grounded Follow-Up Chat
        </h2>
      </div>

      <p className="mb-3 text-sm font-medium text-zinc-400">
        Answers are strictly grounded in your verified medicines and safety alerts. Diagnostic or
        prescribing questions are refused.
      </p>

      {/* 3 One-Tap Question Chips */}
      <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Quick follow-up questions">
        {QUICK_CHIPS.map((chip) => (
          <button
            key={chip}
            type="button"
            disabled={isSending}
            onClick={() => onSendMessage(chip)}
            className="min-h-[40px] rounded-full border border-white/15 bg-white/5 px-3.5 py-1.5 text-sm font-semibold text-zinc-200 transition hover:border-[#ef233c] hover:bg-[#ef233c]/15 hover:text-white disabled:opacity-50"
          >
            {chip}
          </button>
        ))}
      </div>

      {/* Chat History */}
      <div
        aria-live="polite"
        className="mb-4 max-h-80 space-y-3 overflow-y-auto rounded-xl border border-white/10 bg-black/80 p-3.5"
      >
        {messages.length === 0 ? (
          <div className="flex items-center gap-2.5 text-base text-zinc-400">
            <MessageSquare className="h-5 w-5 shrink-0 text-[#ef233c]" aria-hidden="true" />
            <span>Tap a question above or type your own question below.</span>
          </div>
        ) : (
          messages.map((msg, idx) => {
            const isUser = msg.role === 'user';
            return (
              <div
                key={`chat-${idx}`}
                className={`rounded-xl p-3.5 text-base leading-relaxed ${
                  isUser
                    ? 'ml-6 bg-[#ef233c] text-white'
                    : msg.refused
                    ? 'mr-4 border border-amber-500/60 bg-amber-950/35 text-amber-100'
                    : 'mr-4 border border-white/10 bg-zinc-900/90 text-zinc-100'
                }`}
              >
                <div className="mb-1 flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wider opacity-85">
                  {msg.refused && <ShieldAlert className="h-4 w-4 text-amber-400" aria-hidden="true" />}
                  <span>{isUser ? 'You' : msg.refused ? 'Safety Guardrail' : 'CAREBRIDGE AI'}</span>
                </div>
                <div className="whitespace-pre-line">{msg.content}</div>
              </div>
            );
          })
        )}
      </div>

      {/* Chat Input Form */}
      <form onSubmit={handleSubmit} className="flex flex-col gap-2 sm:flex-row sm:items-end">
        <div className="flex-1">
          <label htmlFor={inputId} className="mb-1 block text-sm font-bold text-zinc-200">
            Ask a follow-up question
          </label>
          <input
            id={inputId}
            type="text"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            placeholder="e.g., Should Pantoprazole be taken before food?"
            className="min-h-[46px] w-full rounded-full border border-white/15 bg-white/5 px-5 py-2.5 text-base text-white placeholder:text-zinc-500 focus:border-[#ef233c]"
          />
        </div>

        <button
          type="submit"
          disabled={isSending || !inputValue.trim()}
          className="inline-flex min-h-[46px] items-center justify-center gap-2 rounded-full bg-[#ef233c] px-6 py-2.5 text-sm font-bold uppercase tracking-wider text-white shadow-[0_0_20px_rgba(239,35,60,0.3)] transition hover:bg-red-600 disabled:opacity-50"
        >
          {isSending ? (
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          ) : (
            <Send className="h-4 w-4" aria-hidden="true" />
          )}
          <span>{isSending ? 'Sending...' : 'Ask'}</span>
        </button>
      </form>
    </section>
  );
}
