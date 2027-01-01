import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Clock, Send, CheckCircle2, MessageSquare, ArrowRight } from 'lucide-react';
import { TranscriptMessage } from '../../types';
import { useCouncilPlan } from '../../state/CouncilPlan';
import { UsageSummary } from '../council/UsageSummary';

export function MeetingMessage({ msg }: { msg: TranscriptMessage }) {
  const isDebate = msg.isDebate;
  const [expanded, setExpanded] = useState(false);
  const long = msg.content.length > 650 && !msg.isQuestionForSME;
  const firstParagraph = msg.content.indexOf('\n\n');
  const splitAt = firstParagraph > 0 && firstParagraph < 420 ? firstParagraph : msg.content.lastIndexOf(' ', 420);
  const preview = long && !expanded ? msg.content.slice(0, splitAt > 0 ? splitAt : 420) : msg.content;
  const isScrumMaster = msg.speakerId === 'scrum-master' || msg.speakerId === 'agent-sm';
  return (
  <motion.article
    initial={{ opacity: 0, y: 4 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ duration: 0.18 }}
    className={`rounded-xl border px-4 py-3 [overflow-wrap:anywhere] sm:px-5 ${
      isScrumMaster ? 'border-[#E0DDD5] bg-[#F5F5F5]' : 'border-[#E6E6E6] bg-white'
    }`}
  >
    <header className="mb-2 flex flex-wrap items-center gap-x-2 gap-y-1">
      <span aria-hidden className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: msg.avatarColor }} />
      <span className="text-sm font-semibold">{msg.speakerName}</span>
      <span className="text-xs text-[#61615D]">{msg.speakerRole}</span>
      {isDebate && <span className="rounded bg-[#F9E9E5] px-2 py-0.5 text-xs text-[#903B2B]">divergent architectural opinions · live debate</span>}
      <time className="ml-auto font-mono text-xs text-[#61615D]">{msg.timestamp}</time>
    </header>
    <p className="whitespace-pre-wrap text-[15px] leading-6 text-[#242421]">{preview}</p>
    {long && <button type="button" aria-expanded={expanded} onClick={() => setExpanded(value => !value)}
      className="mt-2 rounded-md border border-[#DADADA] px-3 py-1.5 text-sm font-medium hover:bg-[#F5F5F5]">
      {expanded ? 'Show less' : 'Read full response'}
    </button>}

    {/* Answered SME decision display */}
    {msg.isQuestionForSME && msg.smeAnswered && msg.smeResponse && (
      <div className="mt-3 p-3 rounded-lg bg-[#F5F5F5] border border-[#E6E6E6] text-xs text-[#161616]">
        <div className="flex items-center gap-1.5 font-medium text-[#161616] mb-1">
          <CheckCircle2 className="w-3.5 h-3.5 text-[#E60000]" />
          <span>Decision ratified by Business SME:</span>
        </div>
        <p className="whitespace-pre-wrap text-sm leading-6 text-[#343D35] pl-5">{msg.smeResponse}</p>
      </div>
    )}
  </motion.article>
  );
}

interface BrainstormPhaseProps {
  transcript: TranscriptMessage[];
  onSmeSubmitDecision: (messageId: string, decision: string) => void;
  onConcludeMeet: () => void;
  /** A real backend is attached: the meeting ends itself, and the options come from the question that was asked. */
  live?: boolean;
  title?: string;
}

export const BrainstormPhase: React.FC<BrainstormPhaseProps> = ({
  transcript,
  onSmeSubmitDecision,
  onConcludeMeet,
  live = false,
  title,
}) => {
  const [secondsRemaining, setSecondsRemaining] = useState(882); // ~14m 42s left
  const [customReply, setCustomReply] = useState('');
  const [selectedQuickChoice, setSelectedQuickChoice] = useState<string | null>(null);

  // 15-minute meeting countdown timer
  useEffect(() => {
    const timer = setInterval(() => {
      setSecondsRemaining((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  const formatTimer = (totalSecs: number) => {
    const m = Math.floor(totalSecs / 60);
    const s = totalSecs % 60;
    return `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
  };

  const pendingSmeQuestion = transcript.find(
    (msg) => msg.isQuestionForSME && !msg.smeAnswered
  );

  const answeredSmeQuestions = transcript.filter(
    (msg) => msg.isQuestionForSME && msg.smeAnswered
  );

  const usage = useCouncilPlan()?.state?.usage;
  const handleDecision = (text: string) => {
    if (!pendingSmeQuestion) return;
    onSmeSubmitDecision(pendingSmeQuestion.id, text);
    setCustomReply('');
    setSelectedQuickChoice(null);
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -10 }}
      transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
      className="w-full max-w-[760px] min-w-0 mx-auto py-6 px-3 sm:px-6 flex flex-col"
    >
      {/* Header bar within the phase column */}
      <div className="flex flex-wrap items-center justify-between gap-2 pb-4 mb-5 border-b border-[#E6E6E6]">
        <div>
          <h2 className="text-[17px] font-semibold text-[#161616] tracking-tight">
            {live ? (title ?? 'Kickoff meeting') : 'Meet 01: Architecture & Data Invariants'}
          </h2>
          <p className="text-xs text-[#5B5B5B] mt-0.5">
            {live ? transcript.filter(message => /^\[\d+\/10\]/.test(message.content)).at(-1)?.content
              ?? 'Waiting for the first update' : 'Autonomous agent sync · Business SME supervision active'}
          </p>
        </div>

        {/* 15m Cutoff Timer */}
        {!live && <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-[#F5F5F5] border border-[#E6E6E6] text-xs font-mono text-[#161616]">
          <Clock className="w-3.5 h-3.5 text-[#E60000]" />
          <span>{formatTimer(secondsRemaining)}</span>
          <span className="text-[10px] text-[#8E8E8E]">/ 15m cutoff</span>
        </div>}
      </div>

      {live && usage && <div className="mb-4"><UsageSummary usage={usage} /></div>}
      {/* Transcript Messages Stream */}
      <div className="space-y-3" aria-label="Meeting messages">
        {transcript.map((msg) => {
          // A question still waiting for you is shown once, as the decision card below; it joins the transcript when answered.
          if (live && msg.isQuestionForSME && !msg.smeAnswered) return null;
          return <MeetingMessage key={msg.meetId + "/" + msg.id} msg={msg} />;
        })}

        {/* SME Question Inline Card (§3.2) */}
        <AnimatePresence>
          {pendingSmeQuestion && (
            <motion.div
              initial={{ opacity: 0, scale: 0.96, y: 12 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.96, y: -8 }}
              transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
              className="mt-5 rounded-xl border border-[#B78C49] bg-[#FFFBF1] p-4 [overflow-wrap:anywhere] sm:p-6"
            >
              {/* Subtle top indicator */}
              <div className="flex items-center gap-2 mb-3">
                <span className="w-2 h-2 rounded-full bg-[#E60000] animate-ping" />
                <span className="text-xs font-semibold uppercase tracking-wider text-[#161616] font-mono">
                  Supervisory Checkpoint · Action Required
                </span>
              </div>

              <h3 className="whitespace-pre-wrap text-base font-semibold text-[#161616] mb-2 leading-snug">
                {pendingSmeQuestion.questionContext || 'Decision requested from Business SME'}
              </h3>
              <p className="text-sm text-[#484842] mb-5 leading-relaxed whitespace-pre-wrap">
                {live
                  ? (pendingSmeQuestion.questionDetail || 'Your answer goes straight into the documents the team is writing.')
                  : 'The agent bench has converged on two implementation paths. Your guidance will be codified directly into Section 2.4 of the PRD.'}
              </p>

              {/* Quick Decision Options */}
              <div className="space-y-2 mb-4">
                {(live
                  ? (pendingSmeQuestion.questionOptions ?? [])
                  : [
                      'Option A: Mandate Redis Pub/Sub + partitioned Postgres sessions for sub-50ms sync.',
                      'Option B: Use SQLite WAL mode with local memory ring buffer for airgap compliance.',
                    ]
                ).map((option, idx) => (
                  <button
                    key={idx}
                    onClick={() => {
                      setSelectedQuickChoice(option);
                      handleDecision(option);
                    }}
                    className="w-full text-left p-3 rounded-xl border border-[#E6E6E6] bg-[#F5F5F5] hover:bg-[#EAEAEA] text-xs font-medium text-[#161616] transition-all flex items-center justify-between group active:scale-98"
                  >
                    <span>{option}{live && option === pendingSmeQuestion.questionRecommended ? '  (recommended)' : ''}</span>
                    <ArrowRight className="w-3.5 h-3.5 opacity-0 group-hover:opacity-100 transition-opacity text-[#E60000]" />
                  </button>
                ))}
              </div>

              {/* Or Custom Input */}
              <div className="flex items-center gap-2 pt-2 border-t border-[#E6E6E6]">
                <input
                  type="text"
                  value={customReply}
                  onChange={(e) => setCustomReply(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && customReply.trim()) {
                      handleDecision(customReply.trim());
                    }
                  }}
                  placeholder="Or enter custom directive for the agents..."
                  className="min-w-0 flex-1 px-3 py-2 text-sm bg-[#F5F5F5] border border-[#E6E6E6] rounded-lg focus:outline-none focus:border-[#161616] text-[#161616]"
                />
                <button
                  onClick={() => customReply.trim() && handleDecision(customReply.trim())}
                  disabled={!customReply.trim()}
                  className="px-3.5 py-2 rounded-lg bg-[#161616] text-[#FFFFFF] text-xs font-medium hover:bg-black disabled:opacity-40 transition-colors flex items-center gap-1.5"
                >
                  <Send className="w-3 h-3" />
                  <span>Submit</span>
                </button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* If SME has answered, show synthesis action or auto-advance */}
        {!live && answeredSmeQuestions.length > 0 && !pendingSmeQuestion && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            className="pt-8 pb-4 flex flex-col items-center text-center"
          >
            <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-[#161616] text-[#FFFFFF] text-xs font-medium mb-3">
              <CheckCircle2 className="w-3.5 h-3.5 text-[#E60000]" />
              <span>Consensus reached · Scrum Master compiling PRD</span>
            </div>
            <button
              onClick={onConcludeMeet}
              className="px-5 py-2.5 rounded-xl bg-[#161616] text-[#FFFFFF] text-xs font-medium hover:bg-black transition-all shadow-sm flex items-center gap-2 active:scale-98"
            >
              <span>Conclude Meet 01 → Advance to PRD</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </motion.div>
        )}
      </div>
    </motion.div>
  );
};
