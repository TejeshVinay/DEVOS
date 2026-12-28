import React, { useEffect, useState } from 'react';
import { Background, Controls, MarkerType, ReactFlow, type Node, type Edge } from '@xyflow/react';
import '@xyflow/react/dist/style.css';

type Task = {
  id: string; domain: string; description: string; requirements: string[];
  files: string[]; depends: string[]; deliverable: string; checks: string[][];
};
type Plan = {
  model?: string;
  id: string; approved: boolean; stale: boolean; base: string | null; root: string | null;
  work: { tasks: Task[]; regression: string[][]; preview: string[]; port: number };
};
type Permission = { id: string; action: string; resources: string[] };
type Worker = {
  session: string; task: string; status: string; workspace: string; messages: string[]; output?: string;
  pins?: Record<string, string>; permissions: Permission[]; queued?: string;
  checks: { argv: string[]; output: string; commit: string; exit: number }[];
};
type Execution = {
  root: string; base: string;
  status: string; error?: string; preview?: string; verified?: string;
  workers: Record<string, Worker>; completed: Record<string, string>;
  queue: Record<string, { task: string; waiting: string[]; status: string }>;
};
type State = {
  run?: string; status: string; documents: Record<string, string>; versions: Record<string, string>;
  planningError?: string;
  approved: Record<string, string>; verified: boolean; planning: boolean; revision: number;
  plan?: Plan; execution?: Execution;
};

const button = 'rounded-md bg-[#161616] px-4 py-2 text-sm text-white disabled:opacity-40';
const panel = 'rounded-xl border border-[#E2E0D9] bg-white p-5';
const input = 'w-full rounded-md border border-[#DAD9D3] p-3 text-sm';
const code = 'whitespace-pre-wrap break-words font-mono text-xs leading-6';
const names = ['PRD.md', 'Technical_Approach.md', 'Design.md'];

function Graph({ tasks, execution, select }: { tasks: Task[]; execution?: Execution; select: (domain: string) => void }) {
  const nodes: Node[] = [];
  const edges: Edge[] = [];
  const domains = [...new Set(tasks.map(task => task.domain))];
  const previous = new Map<string, string>();
  const deps = new Map<string, string[]>();
  const depth = new Map<string, number>();
  for (const task of tasks) {
    const prior = previous.get(task.domain);
    deps.set(task.id, [...new Set([...task.depends, ...(prior ? [prior] : [])])]);
    previous.set(task.domain, task.id);
  }
  function column(id: string): number {
    if (!depth.has(id)) depth.set(id, Math.max(0, ...deps.get(id)!.map(key => column(key) + 1)));
    return depth.get(id)!;
  }
  const connect = (source: string, target: string) => {
    edges.push({ id: source + ':' + target, source, target, markerEnd: { type: MarkerType.ArrowClosed },
      animated: Boolean(execution?.completed[source] && !execution.completed[target]) });
  };
  for (const task of tasks) {
    const slot = execution?.queue[task.domain];
    const active = slot?.task === task.id;
    const status = execution?.completed[task.id] ? 'Passed' : active
      ? slot.waiting.length ? 'Waiting for ' + slot.waiting.join(', ') : slot.status
      : execution ? 'Queued' : 'Planned';
    const running = active && slot.status === 'running';
    nodes.push({
      id: task.id, position: { x: column(task.id) * 260, y: domains.indexOf(task.domain) * 125 },
      data: { domain: task.domain, label: <div><strong>OpenCode · {task.domain}</strong>
        <div className="my-1 font-mono">{task.id}</div><span>{status}</span></div> },
      style: { width: 212, borderRadius: 10, borderColor: running ? '#21835c' : '#DAD9D3',
        background: running ? '#E1F5E9' : '#fff', cursor: 'pointer' },
    });
    deps.get(task.id)!.forEach(key => connect(key, task.id));
  }
  nodes.push({ id: ':integration', position: { x: (Math.max(...depth.values()) + 1) * 260, y: 0 },
    data: { domain: 'Integration', label: <><strong>OpenCode · Integration</strong>
      <div>{execution?.workers.Integration?.status ?? 'After domain checks'}</div></> },
    style: { width: 212, borderRadius: 10 } });
  previous.forEach(key => connect(key, ':integration'));
  return <div className="h-[360px] overflow-hidden rounded-xl border bg-[#FAFAF8]">
    <ReactFlow nodes={nodes} edges={edges} fitView fitViewOptions={{ padding: .15 }} minZoom={.1}
      nodesDraggable={false} nodesConnectable={false} onNodeClick={(_, node) => select(String(node.data.domain))}>
      <Background /><Controls showInteractive={false} />
    </ReactFlow>
  </div>;
}

export default function OpenCodePlan() {
  const [state, setState] = useState<State>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [doc, setDoc] = useState(names[0]);
  const [feedback, setFeedback] = useState('');
  const [models, setModels] = useState<string[]>([]);
  const [selected, setSelected] = useState('');
  const [domain, setDomain] = useState('');
  const [message, setMessage] = useState('');
  const [section, setSection] = useState<'documents' | 'plan'>('plan');
  useEffect(() => {
    const loadModels = async () => {
      const response = await fetch('/devos/models');
      if (!response.ok) throw new Error('Could not list OpenCode models');
      setModels(await response.json());
    };
    void loadModels().catch(e => setError(String(e)));
  }, []);
  useEffect(() => {
    let alive = true;
    const poll = async () => {
      try {
        const response = await fetch('/devos/plan');
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail);
        if (alive) setState(data);
      } catch (e) {
        if (alive) setError(String(e));
      }
    };
    void poll();
    const timer = setInterval(poll, 1200);
    return () => { alive = false; clearInterval(timer); };
  }, []);
  const plan = state?.plan;
  const model = selected || plan?.model || models[0];
  const execution = state?.execution;
  const worker = execution?.workers[domain];
  const act = async (action: string, payload: object = {}) => {
    setBusy(true);
    setError('');
    try {
      const response = await fetch('/devos/plan/' + action, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ run: state?.run, identity: plan?.id, revision: state?.revision, ...payload }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail);
      setState(data);
      if (action === 'propose') { setSection('plan'); setFeedback(''); }
      if (action === 'message') setMessage('');
    } catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  };
  const ready = state?.run && names.every(name => state.versions[name] === state.approved[name]);
  const showDocs = !plan || section === 'documents';
  const planningAction = !execution && ready && state.verified && <section className={panel + ' space-y-3'}>
    {plan && <textarea className={input} value={feedback} onChange={e => setFeedback(e.target.value)} placeholder="Describe changes to the worklists or dependencies" />}
    <label className="block">OpenCode model for planning and workers
      <select className={input + ' mt-1'} value={model ?? ''} onChange={e => setSelected(e.target.value)}
        disabled={busy || state.planning}>
        {models.map(id => <option key={id} value={id}>{id}</option>)}
      </select>
    </label>
    <button className={button} disabled={busy || state.planning || !model} onClick={() => act('propose', { feedback, model })}>
      {state.planning ? 'Planning…' : plan ? 'Generate revised plan' : 'Generate OpenCode plan'}</button>
  </section>;
  return <main className="mx-auto max-w-6xl space-y-4 px-5 py-6 text-sm text-[#161616]">
    <section className={panel + ' flex flex-wrap items-center justify-between gap-3'}>
      <h1 className="font-semibold">OpenCode runtime</h1>
      <span>{execution ? Object.keys(execution.workers).length : 0} worker sessions</span>
      <span>{state?.planning ? 'Generating plan' : execution?.status ??
        (plan?.approved ? 'Ready to dispatch' : plan && !plan.stale ? 'Awaiting plan approval' :
          ready ? 'Awaiting plan generation' : state?.run ? 'Awaiting document approvals' : 'Awaiting Council meeting')}</span>
    </section>
    {state?.planningError && !error && <p role="alert" className="rounded-md bg-red-50 p-3 text-red-800">{state.planningError}</p>}
    {error && <p role="alert" className="rounded-md bg-red-50 p-3 text-red-800">{error}</p>}
    {!state?.run ? <p>{state?.status === 'meeting' ? 'Council is preparing the documents.' :
      'Complete a Council meeting to review its documents here.'}</p> : <>
      <div className="flex flex-wrap items-center gap-3">
        <button className={button} onClick={() => setSection('documents')}>Documents · {Object.keys(state.approved).length}/3</button>
        {plan && <button className={button} onClick={() => setSection('plan')}>Plan · Revision {state.revision}</button>}
        {plan?.stale && <strong className="text-amber-800">Documents changed. Review and regenerate the plan.</strong>}
        {!state.verified && <strong className="text-red-800">Council verification failed.</strong>}
        {execution && <span className="ml-auto">{execution.status}</span>}
        {execution && !['blocked', 'interrupted'].includes(execution.status) &&
          <button className={button} onClick={() => act('stop')}>Stop run</button>}
      </div>
      {execution?.error && <p role="alert" className="text-red-800">{execution.error}</p>}
      {Object.entries(execution?.workers ?? {}).filter(([, w]) => w.permissions.length).map(([name]) =>
        <button key={name} className={button} onClick={() => { setDomain(name); setSection('plan'); }}>
          Review edit requests · {name}
        </button>)}
      {execution?.status === 'blocked' &&
        ['Worker stopped or timed out', 'Worker exceeded 10 minutes of active execution'].includes(execution.error ?? '') &&
        <button className={button} disabled={busy} onClick={() => act('recover')}>Check interrupted task and resume</button>}
      {execution?.preview && <a className={button} href={execution.preview} target="_blank" rel="noreferrer">Open preview</a>}
      {showDocs && !plan && planningAction}
      {showDocs ? <section className={panel}>
        <div className="flex flex-wrap gap-2">{names.map(name =>
          <button key={name} aria-pressed={doc === name} className="rounded-md bg-[#F4F3EE] p-3 aria-pressed:bg-[#E2E0D9]"
            onClick={() => setDoc(name)}>{name} {state.approved[name] && '✓'}</button>)}</div>
        <pre className={code + ' my-4 max-h-[55vh] overflow-auto'}>{state.documents[doc]}</pre>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <code className="text-xs">{state.versions[doc]}</code>
          <button className={button} disabled={busy || Boolean(state.approved[doc])}
            onClick={() => act('approve-document', { document: doc, identity: state.versions[doc] })}>
            {state.approved[doc] ? 'Approved' : 'Approve this version'}</button>
        </div>
      </section> : plan && <>
        <Graph key={plan.id} tasks={plan.work.tasks} execution={execution} select={setDomain} />
        {domain && <section className={panel + ' space-y-3'}>
          <button className="float-right" onClick={() => setDomain('')}>Close</button>
          <h2 className="font-semibold">OpenCode · {domain}</h2>
          {worker ? <>
            <p className={code}>{worker.session} · {worker.workspace}</p>
            {Object.entries(worker.pins ?? {}).map(([task, sha]) => <p key={task} className={code}>{task} · {sha}</p>)}
            {worker.permissions.map(req => <div key={req.id} className="flex flex-wrap items-center gap-2 bg-amber-50 p-3">
              {req.action} {req.resources.join(', ')}
              {['once', 'reject'].map(decision => <button key={decision} className={button} disabled={busy}
                onClick={() => act('permission', { domain, request: req.id, resources: req.resources, decision })}>
                {decision === 'once' ? 'Allow once' : 'Reject'}</button>)}
            </div>)}
            <pre className={code + ' max-h-[40vh] overflow-auto rounded-lg bg-[#171717] p-4 text-white'}>
              {worker.messages.join('\n\n')}
              {worker.checks.map(check => '\n' + JSON.stringify(check.argv) + ' · Exit ' + check.exit + '\n' + check.output)}
              {worker.output}
            </pre>
            {worker.task && worker.status === 'running' && <div className="flex gap-2">
              <input className={input} value={message} placeholder="Message for the next turn" onChange={e => setMessage(e.target.value)} />
              <button className={button} disabled={busy || !message.trim() || Boolean(worker.queued)}
                onClick={() => act('message', { domain, task: worker.task, feedback: message })}>Send</button>
            </div>}
            {worker.queued && <p>Queued · {worker.queued}</p>}
          </> : <p>Session starts when dependencies pass.</p>}
        </section>}
        <div className="grid gap-4 md:grid-cols-2">
          {[...new Set(plan.work.tasks.map(t => t.domain))].map(name => <section key={name} className={panel}>
            <h2 className="font-semibold">{name}</h2>
            {plan.work.tasks.filter(t => t.domain === name).map(t => <details key={t.id} open className="mt-3 border-t pt-3">
              <summary className="cursor-pointer font-medium">{t.id} · {t.description}</summary>
              <div className="mt-2 space-y-2 text-[#53534F]">
                <p>{t.requirements.join(', ')} · {t.deliverable}</p>
                <p>Depends on {t.depends.join(', ') || 'domain order only'}</p>
                <pre className={code}>{t.files.join('\n')}{"\n"}{t.checks.map(cmd => JSON.stringify(cmd)).join('\n')}</pre>
                {execution?.completed[t.id] && <code className="break-all">{execution.completed[t.id]}</code>}
              </div>
            </details>)}
          </section>)}
        </div>
        <section className={panel + ' space-y-2'}>
          <h2 className="font-semibold">Integration and preview</h2>
          <p className={code}>{plan.model}</p>
          <p className={code}>{execution ? execution.root + ' · ' + execution.base :
            plan.root ? plan.root + ' · ' + plan.base : 'DEVOS will create a local Git repository when you dispatch this plan.'}</p>
          <pre className={code}>{[...plan.work.regression, plan.work.preview].map(cmd => JSON.stringify(cmd)).join('\n')}</pre>
          {execution?.verified && <code>{execution.verified}</code>}
          {!execution && !plan.stale && (plan.approved ?
            <button className={button} disabled={busy} onClick={() => act('dispatch')}>Run OpenCode and approved checks</button> :
            <button className={button} disabled={busy || !ready} onClick={() => act('approve-plan')}>Approve plan and commands</button>)}
          {execution?.status === 'awaiting integration' &&
            <button className={button} disabled={busy} onClick={() => act('integrate')}>Approve commits and integrate</button>}
        </section>
      </>}
      {plan && planningAction}
    </>}
  </main>;
}
