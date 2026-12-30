import { useRef, useState } from 'react';
import { participantName } from '../models/lookup';
import type { StandupParticipant } from '../models/standup';
import type { ActiveLine } from './useCallScript';

const KIND: Record<string, string> = {
  statement: '', brainstorm: 'brainstorming', proposal: 'proposes', challenge: 'challenges', counterargument: 'replies', question: 'asks', clarification_requested: 'asks the Business SME',
  clarification_answered: 'answers', facilitator_intervention: 'facilitating',
};

/** The line being said, one piece at a time, like subtitles. It is a polite live region, so a screen reader hears each new line once. */
export function SubtitleBar({ active, participants, queued }: { active: ActiveLine | null; participants: StandupParticipant[]; queued: number }) {
  const reader = useRef<HTMLDialogElement>(null);
  const [message, setMessage] = useState({ who: '', text: '' });
  if (!active) {
    return <div data-testid="subtitle-bar" role="status" aria-live="polite" className="min-h-[44px] rounded-[10px] bg-[#0A0B10]/80 px-3 py-2 text-[12.5px] text-[#A8AFC3]">Nobody has spoken yet.</div>;
  }
  const who = participantName(participants, active.entry.actor_id);
  const kind = KIND[active.entry.event_type] ?? '';
  return (
    <div data-testid="subtitle-bar" className="min-h-[44px] rounded-[10px] bg-[#0A0B10]/85 px-3 py-2 backdrop-blur">
      <div className="flex flex-wrap items-center gap-2 text-[12px] text-[#9AA0B6]">
        <span className="font-semibold text-[#E9EAF0]">{who}</span>
        {kind && <span>{kind}</span>}
        <span className="font-mono text-[10px] text-[#A8AFC3]">{active.entry.elapsed}</span>
        {queued > 0 && <span className="ml-auto rounded-full bg-white/10 px-2 py-0.5 text-[10px]" title="Lines waiting their turn">+{queued} next</span>}
        <button type="button" className="ml-auto rounded-md bg-white/10 px-3 py-1.5 font-semibold text-[#CFD9FF] hover:bg-white/20"
          onClick={() => {
            setMessage({ who, text: active.entry.text });
            reader.current?.showModal();
          }}>Read full message</button>
      </div>
      <dialog ref={reader} aria-labelledby="message-speaker" className="m-auto w-[min(92vw,42rem)] rounded-xl bg-[#1B2033] text-white backdrop:bg-black/65">
        <div className="flex items-center justify-between gap-4 border-b border-white/15 px-5 py-3">
          <h2 id="message-speaker" className="font-semibold">{message.who}</h2>
          <button type="button" className="rounded-md bg-white/10 px-3 py-2" onClick={() => reader.current?.close()}>Close</button>
        </div>
        <p className="max-h-[65vh] overflow-y-auto whitespace-pre-wrap p-5 text-base leading-7 [overflow-wrap:anywhere]" tabIndex={0}>{message.text}</p>
      </dialog>
      <p data-testid="subtitle-text" role="status" aria-live="polite" aria-atomic="true" className="mt-1 whitespace-pre-wrap text-[15px] leading-relaxed text-white [overflow-wrap:anywhere]">{active.pieces[active.index] ?? ''}</p>
      {active.pieces.length > 1 && (
        <div className="mt-1 flex gap-1" aria-hidden>
          {active.pieces.map((_, i) => <span key={i} className={`h-[3px] flex-1 rounded-full ${i <= active.index ? 'bg-[#7C9CFF]' : 'bg-white/15'}`} />)}
        </div>
      )}
    </div>
  );
}
