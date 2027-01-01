import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import type { PhaseId } from '../domain/types';

export type Task = {
  id: string; domain: string; description: string; requirements: string[];
  files: string[]; depends: string[]; deliverable: string; checks: string[][];
};
type Service = { name: string; command: string[]; port: number; http: boolean };
type Plan = {
  model?: string;
  plannerModel?: string; skill?: string;
  revision: number; id: string; approved: boolean; stale: boolean; base: string | null; root: string | null;
  work: { tasks: Task[]; regression: string[][]; preview: string[]; port: number; services?: Service[] };
};
type Worker = {
  commit?: string; session: string; task: string; status: string; workspace: string; messages: string[]; output?: string;
  pins?: Record<string, string>; queued?: string;
  checks: { argv: string[]; output: string; commit: string; exit: number }[];
};
export type Execution = {
  root: string; base: string;
  links?: { name: string; url: string }[];
  status: string; error?: string; preview?: string; previewError?: string; verified?: string;
  workers: Record<string, Worker>; completed: Record<string, string>;
  recoverable?: boolean;
  queue: Record<string, { task: string; waiting: string[]; status: string }>;
};
export type UsageTotals = {
  input: number; output: number; cached: number; reasoning: number; calls: number;
  unknown: number; estimated: boolean; cost: number | null; missingTokens: number;
};
export type Usage = UsageTotals & {
  missing: string[];
  rates: Record<string, Record<string, number | null>>;
  phases: (UsageTotals & { phase: string; tasks: (UsageTotals & { task: string })[]; entries: {
    task?: string; domain?: string; model?: string; session?: string; status?: string;
    cost: number | null; input?: number; output?: number; cached?: number; written?: number; basis: string;
  }[] })[];
};
export type State = {
  usage?: Usage;
  acceptance?: { commit: string; branch: string; remote: string; commits?: string[]; published?: boolean };
  engine?: 'agent' | 'opencode';
  agentRun?: { services?: Service[]; links?: { name: string; url: string }[]; previewStarting?: boolean; previewError?: string; status: string; error?: string; verified?: string; branch?: string; repository?: string };
  run?: string; status: string; documents: Record<string, string>; versions: Record<string, string>;
  feedback?: string;
  planningError?: string;
  planningModel?: string;
  preferredModel?: string;
  requirements?: Record<string, { title: string; description: string; criteria: string }>;
  reviewNotes?: Record<string, string[]>;
  approved: Record<string, string>; verified: boolean; planning: boolean; revision: number;
  plan?: Plan; execution?: Execution;
};

export const planFilename = 'Execution_Plan.md';

export function executionPlanDocument(plan: Plan, requirements: State['requirements']) {
  const status = plan.stale ? 'Needs revision' : plan.approved ? 'Approved' : 'Awaiting approval';
  const lines = [
    '# OpenCode execution plan',
    '',
    'Revision ' + plan.revision + ' · ' + status,
    '',
    'Worker model ' + (plan.model ?? 'Default'),
    ...(plan.plannerModel ? ['', 'Planning API · ' + plan.plannerModel, 'Skill · ' + plan.skill] : []),
    '',
    'Source documents · PRD.md, Technical_Approach.md, Design.md',
  ];
  const previous = new Map<string, string>();
  for (const task of plan.work.tasks) {
    const prior = previous.get(task.domain);
    const dependencies = [...new Set([...task.depends, ...(prior ? [prior] : [])])];
    previous.set(task.domain, task.id);
    lines.push('', '## ' + task.id, '', 'Worker · ' + task.domain,
      'Starts after · ' + (dependencies.join(', ') || 'Ready at dispatch'),
      '', task.description, '', 'Expected result · ' + task.deliverable, '',
      '### Requirements', '',
      ...task.requirements.map(ref => '- ' + ref + ' ' + (requirements?.[ref]?.title ?? '')),
      '', '### Files', '', ...task.files.map(file => '- ' + file),
      '', '### Checks', '', ...task.checks.map(command => '- ' + command.join(' ')));
  }
  lines.push('', '## Integration', '', ...plan.work.regression.map(command => '- ' + command.join(' ')),
    '', '## Preview', '', ...(plan.work.services ?? []).map(service => '- ' + service.name + ' · ' + service.command.join(' ')),
    '- ' + plan.work.preview.join(' '), '', 'Local port ' + plan.work.port);
  return lines.join('\n');
}

export const documentNames = ['PRD.md', 'Technical_Approach.md', 'Design.md'];

export function deliveryPhase(state?: State): PhaseId | undefined {
  if (!state?.run) return;
  if (state.agentRun?.verified) return 'ship';
  if (state.agentRun) return 'build';
  const execution = state.execution;
  if (execution?.verified && ['preview', 'verified', 'starting'].includes(execution.status)) return 'ship';
  if (execution && ['awaiting integration', 'integrating'].includes(execution.status)) return 'review';
  if (execution || state.plan || state.planning || state.planningError ||
      documentNames.every(name => state.versions[name] && state.versions[name] === state.approved[name])) return 'build';
  return 'prd';
}

function usePlanController() {
  const [state, setState] = useState<State>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState<{ run?: string; text: string }>();
  const feedback = draft?.run === state?.run ? draft?.text ?? '' : '';
  const setFeedback = (text: string) => setDraft({ run: state?.run, text });
  const requestVersion = useRef(0);
  const sending = useRef(false);
  useEffect(() => {
    let alive = true;
    const poll = async () => {
      if (sending.current) return;
      const version = ++requestVersion.current;
      try {
        const response = await fetch('/devos/plan');
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail);
        if (alive && version === requestVersion.current) {
          setState(previous => JSON.stringify(previous) === JSON.stringify(data) ? previous : data);
        }
      } catch (e) {
        if (alive && version === requestVersion.current) setError(String(e));
      }
    };
    void poll();
    const timer = setInterval(poll, 1200);
    return () => { alive = false; clearInterval(timer); };
  }, []);
  const plan = state?.plan;
  const act = async (action: string, payload: object = {}) => {
    sending.current = true;
    requestVersion.current++;
    setBusy(true);
    setError('');
    try {
      const response = await fetch('/devos/plan/' + action, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ run: state?.run, identity: plan?.id, revision: state?.revision, ...payload }),
      });
      const data = await response.json().catch(() => null);
      if (!response.ok || !data) throw new Error(data?.detail ?? 'The gateway could not complete this action. Refresh the plan status before retrying.');
      setState(data);
      return true;
    } catch (e) { setError(e instanceof Error ? e.message : String(e)); return false; }
    finally { sending.current = false; setBusy(false); }
  };
  return { state, busy, error, act, feedback, setFeedback };
}

const CouncilContext = createContext<ReturnType<typeof usePlanController> | null>(null);

export function CouncilProvider({ children }: { children: ReactNode }) {
  const controller = usePlanController();
  return <CouncilContext.Provider value={controller}>{children}</CouncilContext.Provider>;
}

export function useCouncilPlan() {
  return useContext(CouncilContext);
}
