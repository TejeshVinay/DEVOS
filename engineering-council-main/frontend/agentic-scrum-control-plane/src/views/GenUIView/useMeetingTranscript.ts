import { useEffect, useMemo, useState } from 'react';
import { useWorkspace } from '../../state/WorkspaceProvider';
import { selectAnswers } from '../../domain/selectors';
import type { WorkspaceSnapshot } from '../../domain/types';
import type { TranscriptMessage } from '../../types';

/**
 * Demo-narrative flags that the canonical seed mapping drops (the shared
 * message model carries no UI-only fields) and this view restores for its
 * known seed messages. If the seed ids ever change, the GenUIView
 * SME-checkpoint test fails loudly instead of stranding the user with no
 * way to advance past brainstorm.
 */
const SEED_SME_QUESTION_ID = 'msg-06';
const SEED_SME_QUESTION_CONTEXT = 'Architecture Decision: Should we mandate Redis pub/sub with partitioned Postgres sessions for sub-50ms sync, or defer to SQLite/Local WAL for single-tenant airgap compliance?';
const SEED_DEBATE_MESSAGE_ID = 'msg-04';
// The demo seed reuses message ids across meets (pre-existing seed quirk),
// so flags are scoped to the GenUI meet to avoid tagging the twin.
const GENUI_MEET_ID = 'meet-01';

export function useMeetingTranscript(smeOverlay?: Record<string, { smeAnswered: boolean; smeResponse: string }>) {
  const { snapshot: current, live } = useWorkspace();
  const [saved, setSaved] = useState<Pick<WorkspaceSnapshot, 'messages' | 'meets' | 'agents'> | null>(null);
  const restore = import.meta.env.VITE_DEVOS === 'true' && live && current.phaseId === 'kickoff';
  useEffect(() => {
    if (!restore) {
      setSaved(null);
      return;
    }
    const controller = new AbortController();
    fetch('/devos/meeting', { signal: controller.signal })
      .then(response => response.ok ? response.json() : null)
      .then(data => { if (!controller.signal.aborted) setSaved(data); })
      .catch(() => { if (!controller.signal.aborted) setSaved(null); });
    return () => controller.abort();
  }, [restore]);
  const snapshot = useMemo(() => {
    const source = restore && saved ? { ...current, ...saved } : current;
    if (import.meta.env.VITE_DEVOS !== 'true') return source;
    // Older meeting logs double-prefixed activity IDs. Prefer the corresponding roster entry.
    const ids = new Set(source.agents.map(agent => agent.id));
    const agents = source.agents.filter(agent => !agent.id.startsWith('agent-agent-') || !ids.has(agent.id.slice(6)));
    return { ...source, agents };
  }, [restore, saved, current]);
  const answers = useMemo(() => selectAnswers(snapshot), [snapshot]);
  const transcript: TranscriptMessage[] = useMemo(() => {
    const avatarBySender = new Map(snapshot.agents.map((agent) => [agent.id, agent.avatarColor ?? '#5B5B5B']));
    const roleBySender = new Map(snapshot.agents.map((agent) => [agent.id, agent.role]));
    // With a real backend the human's answers and the decision cards for documents and approvals are shown where they belong (the question card,
    // the document review, the decisions panel), not as lines in the meeting transcript.
    const shown = live
      ? snapshot.messages.filter((message) => message.kind !== 'answer' && !(message.question && message.question.kind !== 'meeting'))
      : snapshot.messages;
    return shown.map((message): TranscriptMessage => {
      const question = message.kind === 'question' ? message.question : undefined;
      const answer = question ? answers.get(question.id) : undefined;
      const flags = live
        ? question
          ? {
              isQuestionForSME: true,
              questionContext: message.text,
              questionDetail: question.context,
              questionId: question.id,
              questionOptions: question.options,
              questionRecommended: question.recommended,
              smeAnswered: answer !== undefined,
              smeResponse: answer ?? '',
            }
          : {}
        : {
            ...(message.id === SEED_SME_QUESTION_ID && message.meetId === GENUI_MEET_ID ? { isQuestionForSME: true, questionContext: SEED_SME_QUESTION_CONTEXT } : {}),
            ...(message.id === SEED_DEBATE_MESSAGE_ID && message.meetId === GENUI_MEET_ID ? { isDebate: true } : {}),
            ...(message.meetId === GENUI_MEET_ID ? smeOverlay?.[message.id] ?? {} : {}),
          };
      return {
        id: message.id,
        meetId: message.meetId,
        speakerId: message.senderId,
        speakerName: message.senderName,
        speakerRole: roleBySender.get(message.senderId) ?? 'Workspace participant',
        avatarColor: avatarBySender.get(message.senderId) ?? '#5B5B5B',
        timestamp: message.timestamp,
        content: message.kind === 'system' && message.text === 'Meeting artifacts are ready for human review in OpenCode Plan.'
          ? 'Meeting artifacts are ready for review in Documents.'
          : message.text,
        ...flags,
      };
    });
  }, [snapshot.messages, snapshot.agents, smeOverlay, live, answers]);

  const meetingTitle = snapshot.meets.find(meet => meet.title.startsWith('Kickoff meeting:'))?.title;
  return { snapshot, transcript, archived: restore && !!saved, meetingTitle };
}
