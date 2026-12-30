import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import type { PhaseId } from '../domain/types';

export type Task = {
  id: string; domain: string; description: string; requirements: string[];
  files: string[]; depends: string[]; deliverable: string; checks: string[][];
};
type Plan = {
  model?: string;
  id: string; approved: boolean; stale: boolean; base: string | null; root: string | null;
  work: { tasks: Task[]; regression: string[][]; preview: string[]; port: number };
};
type Worker = {
  session: string; task: string; status: string; workspace: string; messages: string[]; output?: string;
  pins?: Record<string, string>; queued?: string;
  checks: { argv: string[]; output: string; commit: string; exit: number }[];
};
export type Execution = {
  root: string; base: string;
  status: string; error?: string; preview?: string; verified?: string;
  workers: Record<string, Worker>; completed: Record<string, string>;
  recoverable?: boolean;
  queue: Record<string, { task: string; waiting: string[]; status: string }>;
};
export type State = {
  run?: string; status: string; documents: Record<string, string>; versions: Record<string, string>;
  planningError?: string;
  planningModel?: string;
  requirements?: Record<string, { title: string; description: string; criteria: string }>;
  reviewNotes?: Record<string, string[]>;
  approved: Record<string, string>; verified: boolean; planning: boolean; revision: number;
  plan?: Plan; execution?: Execution;
};

export const documentNames = ['PRD.md', 'Technical_Approach.md', 'Design.md'];

export function deliveryPhase(state?: State): PhaseId | undefined {
  if (!state?.run) return;
  const execution = state.execution;
  if (execution?.status === 'preview' && execution.verified) return 'ship';
  if (execution && ['awaiting integration', 'integrating'].includes(execution.status)) return 'review';
  if (execution || state.plan || state.planning || state.planningError ||
      documentNames.every(name => state.versions[name] && state.versions[name] === state.approved[name])) return 'build';
  return 'prd';
}

function usePlanController() {
  const [state, setState] = useState<State>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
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
        if (alive && version === requestVersion.current) setState(data);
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
  return { state, busy, error, act };
}

const CouncilContext = createContext<ReturnType<typeof usePlanController> | null>(null);

export function CouncilProvider({ children }: { children: ReactNode }) {
  const controller = usePlanController();
  return <CouncilContext.Provider value={controller}>{children}</CouncilContext.Provider>;
}

export function useCouncilPlan() {
  return useContext(CouncilContext);
}
