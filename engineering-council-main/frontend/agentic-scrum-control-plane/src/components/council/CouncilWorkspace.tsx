import React, { useEffect, useRef, useState } from 'react';
import { ChevronRight, CircleCheck, GitFork, ListChecks, MessageSquare, Pencil, Terminal } from 'lucide-react';
import { Background, Controls, MarkerType, Position, ReactFlow, type Node, type Edge } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { useWorkspace } from '../../state/WorkspaceProvider';
import { MeetingMessage } from '../phases/BrainstormPhase';
import { useMeetingTranscript } from '../../views/GenUIView/useMeetingTranscript';
import { LiveTerminal } from '../common/LiveTerminal';

import { useCouncilPlan, documentNames as names, type Task, type Execution, type State } from '../../state/CouncilPlan';

const button = 'rounded-lg bg-[#234D42] px-4 py-2.5 text-sm font-medium text-white hover:bg-[#173C33] disabled:opacity-40';
const tab = 'rounded-lg border border-[#DAD9D3] bg-white px-4 py-2 font-medium aria-pressed:bg-[#234D42] aria-pressed:text-white';
const panel = 'min-w-0 rounded-xl border border-[#E2E0D9] bg-white p-4 sm:p-5';
const input = 'w-full rounded-md border border-[#DAD9D3] p-3 text-sm';
const planViews = [
  { id: 'tasks', title: 'Tasks', icon: ListChecks },
  { id: 'graph', title: 'Graph', icon: GitFork },
  { id: 'commands', title: 'Commands', icon: Terminal },
  { id: 'discussion', title: 'Discussion', icon: MessageSquare },
  { id: 'revise', title: 'Revise', icon: Pencil },
] as const;

const code = 'whitespace-pre-wrap [overflow-wrap:anywhere] font-mono text-xs leading-6';

function RequirementDetails({ task, requirements }: { task: Task; requirements: State['requirements'] }) {
  if (!requirements) return <p className="text-xs">{task.requirements.join(', ')}</p>;
  return <details className="rounded-lg border border-[#E2E0D9] px-3 py-2">
    <summary className="cursor-pointer font-medium text-[#234D42]">
      Requirements and acceptance criteria ({task.requirements.length})
    </summary>
    {task.requirements.map(ref => {
      const detail = requirements[ref];
      return <div key={ref} className="mt-3 border-t border-[#E2E0D9] pt-3">
        <h4 className="font-semibold">{ref} {detail?.title}</h4>
        <p>{detail?.description}</p>
        {detail?.criteria && <p className="mt-2 whitespace-pre-wrap text-[#535D55]">
          {detail.criteria.replaceAll('**', '')}
        </p>}
      </div>;
    })}
  </details>;
}

function Graph({ tasks, execution, select }: { tasks: Task[]; execution?: Execution; select: (domain: string, id: string) => void }) {
  const [narrow, setNarrow] = useState(() => window.matchMedia('(max-width: 760px)').matches);
  useEffect(() => {
    const media = window.matchMedia('(max-width: 760px)');
    const resize = () => setNarrow(media.matches);
    media.addEventListener('change', resize);
    return () => media.removeEventListener('change', resize);
  }, []);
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
  const ancestors = new Map<string, Set<string>>();
  function upstream(id: string): Set<string> {
    if (!ancestors.has(id)) {
      const direct = deps.get(id) ?? [];
      ancestors.set(id, new Set(direct.flatMap(key => [key, ...upstream(key)])));
    }
    return ancestors.get(id)!;
  }
  function connect(target: string, parents: string[]) {
    // A path through another parent already represents an indirect dependency.
    for (const source of parents) {
      if (parents.some(key => upstream(key).has(source))) continue;
      edges.push({
        id: source + ':' + target, source, target, type: 'smoothstep',
        markerEnd: { type: MarkerType.ArrowClosed, color: '#75877D' },
        style: { stroke: '#75877D', strokeWidth: 1.5 },
        animated: execution?.status === 'running' && Boolean(execution.completed[source] && !execution.completed[target]),
      });
    }
  }
  const ordered = [...tasks].sort((a, b) => column(a.id) - column(b.id));
  const handles = {
    sourcePosition: narrow ? Position.Bottom : Position.Right,
    targetPosition: narrow ? Position.Top : Position.Left,
  };
  for (const task of tasks) {
    const slot = execution?.queue[task.domain];
    const active = slot?.task === task.id;
    const status = execution?.completed[task.id] ? 'Passed' :
      execution?.workers[task.domain]?.status === 'interrupted' && active ? 'Interrupted' : active
      ? slot.waiting.length ? 'Waiting for ' + slot.waiting.join(', ') : slot.status
      : execution ? 'Queued' : 'Planned';
    const running = active && slot.status === 'running';
    const passed = Boolean(execution?.completed[task.id]);
    nodes.push({
      id: task.id, ...handles,
      position: narrow ? { x: 0, y: ordered.indexOf(task) * 144 }
        : { x: column(task.id) * 204, y: domains.indexOf(task.domain) * 132 },
      data: { domain: task.domain, label: <div><strong>{task.domain}</strong>
        <div className="my-1 break-words font-medium">{task.id}</div><span>{status}</span></div> },
      style: { width: narrow ? 260 : 172, fontSize: 14, borderRadius: 10, borderColor: running || passed ? '#21835c' : '#DAD9D3',
        background: running ? '#E1F5E9' : passed ? '#EFF5F1' : '#fff', cursor: 'pointer' },
    });
    connect(task.id, deps.get(task.id)!);
  }
  nodes.push({ id: ':integration', ...handles,
    position: narrow ? { x: 0, y: tasks.length * 144 }
      : { x: (Math.max(...depth.values()) + 1) * 204, y: (domains.length - 1) * 66 },
    data: { domain: 'Integration', label: <><strong>OpenCode · Integration</strong>
      <div>{execution?.workers.Integration?.status ?? 'After domain checks'}</div></> },
    style: { width: narrow ? 260 : 172, fontSize: 14, borderRadius: 10 } });
  connect(':integration', [...previous.values()]);
  return <div className="overflow-hidden rounded-xl border border-[#DAD9D3] bg-[#FAFAF8]"
    style={{ height: narrow ? Math.min(144 * (tasks.length + 1), 1400) : 420 }}>
    <ReactFlow key={String(narrow)} nodes={nodes} edges={edges} fitView fitViewOptions={{ padding: .06, maxZoom: 1 }} minZoom={.1}
      zoomOnScroll={false} panOnDrag={!narrow}
      nodesDraggable={false} nodesConnectable={false} onNodeClick={(_, node) => select(String(node.data.domain), node.id)}>
      <Background />{!narrow && <Controls showInteractive={false} />}
    </ReactFlow>
  </div>;
}

export default function CouncilWorkspace({ documents = false, stage, onContinue }: {
  documents?: boolean;
  stage?: 'review' | 'ship';
  onContinue?: () => void;
}) {
  const { snapshot } = useWorkspace();
  const { state, error, busy, act } = useCouncilPlan()!;
  const { transcript } = useMeetingTranscript();
  const agents = snapshot.agents.filter(agent => agent.terminal?.length ||
    (agent.activeTask && agent.status !== 'idle' && snapshot.phaseId === 'build'));
  const [runtime, setRuntime] = useState<'both' | 'openCode' | 'agents'>('both');
  const [selectedTask, setSelectedTask] = useState('');
  const [doc, setDoc] = useState(names[0]);
  const [feedback, setFeedback] = useState('');
  const [models, setModels] = useState<string[]>([]);
  const [modelError, setModelError] = useState('');
  const [refreshModels, setRefreshModels] = useState(0);
  const [selected, setSelected] = useState('');
  const [view, setView] = useState<typeof planViews[number]['id']>('tasks');
  const [domain, setDomain] = useState('');
  const sessionPanel = useRef<HTMLElement>(null);
  const taskList = useRef<HTMLElement>(null);
  const [message, setMessage] = useState('');

  useEffect(() => {
    if (documents || state?.execution || !state?.run) return;
    const controller = new AbortController();
    setModelError('');
    const loadModels = async () => {
      const response = await fetch('/devos/models', { signal: controller.signal });
      if (!response.ok) throw new Error('Could not list OpenCode models');
      const list = await response.json();
      if (!list.length) setModelError('No supported OpenCode models found.');
      setModels(list);
    };
    void loadModels().catch(() => {
      if (!controller.signal.aborted) setModelError('Could not load the OpenCode model list.');
    });
    return () => controller.abort();
  }, [documents, state?.run, state?.execution?.status, refreshModels]);
  const plan = state?.plan;
  const previousModel = state?.planningModel;
  const model = selected || (previousModel && models.includes(previousModel) ? previousModel : plan?.model) || models[0];
  const execution = state?.execution;

  useEffect(() => {
    setView('tasks');
    setDomain('');
    setSelectedTask('');
    setMessage('');
    setFeedback('');
    setSelected('');
    setRuntime('both');
  }, [state?.run, plan?.id]);
  function showSession(name: string, id = '') {
    setMessage('');
    setView(id === ':integration' && !execution ? 'commands' : 'tasks');
    setSelectedTask(id);
    setDomain(name);
    requestAnimationFrame(() => {
      const detail = sessionPanel.current;
      if (!detail) return;
      detail.focus({ preventScroll: true });
      if (detail.getBoundingClientRect().top > window.innerHeight - 160 || detail.getBoundingClientRect().top < 100) {
        detail.scrollIntoView({ block: 'start' });
      }
    });
  }

  const ready = state?.run && names.every(name => state.versions[name] === state.approved[name]);
  const showAgents = agents.length > 0 && (!plan || runtime !== 'openCode');
  const showPlan = plan && (!agents.length || runtime !== 'agents');
  const tasks = plan?.work.tasks ?? [];
  const domains = [...new Set(tasks.map(t => t.domain))];
  const task = tasks.find(t => t.id === selectedTask) ?? (domain ? undefined : tasks[0]);
  const activeDomain = domain || task?.domain;
  const worker = activeDomain ? execution?.workers[activeDomain] : undefined;
  const currentView = execution && view === 'revise' ? 'tasks' : view;
  const prior = task && tasks.slice(0, tasks.indexOf(task)).reverse().find(t => t.domain === task.domain);
  const dependencies = task ? [...new Set([...task.depends, ...(prior ? [prior.id] : [])])] : [];
  const passed = Object.keys(execution?.completed ?? {}).length;
  const recent = transcript.filter(msg => msg.speakerId !== 'agent-sm' || msg.isQuestionForSME);
  const latest = (recent.length ? recent : transcript).slice(-4).reverse();
  const conversation = <aside className={panel + ' space-y-3'}>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="font-semibold">Latest discussion</h2>
      {!showPlan && <a href="#genui" className="text-sm font-medium text-[#234D42] hover:underline">Open GenUI</a>}
    </div>
    <div className={'space-y-3 overflow-y-auto ' + (showPlan ? 'max-h-[65vh]' : 'max-h-[360px]')}>
      {latest.map(msg => <MeetingMessage key={msg.meetId + '/' + msg.id} msg={msg} />)}
      {!latest.length && <p className="text-[#535D55]">No meeting messages yet.</p>}
    </div>
  </aside>;
  const agentPanel = showAgents && <section className={panel + ' space-y-3'}>
    <h2 className="font-semibold">Agent runtime</h2>
    {agents.map(agent => <details key={agent.id} className="rounded-lg border border-[#E2E0D9] p-3">
      <summary className="cursor-pointer font-medium">{agent.name} · {agent.status}</summary>
      <p className="py-2">{agent.activeTask}</p>
      {agent.terminal?.length && <LiveTerminal agentName={agent.name} lines={agent.terminal} maxHeight={260} />}
    </details>)}
  </section>;
  const planningAction = !execution && state?.run && <section className={panel + ' space-y-3'}>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="font-semibold">OpenCode model</h2>
      <button className={tab} disabled={busy || state.planning} onClick={() => setRefreshModels(n => n + 1)}>Refresh models</button>
    </div>
    <select aria-label="OpenCode model for planning and workers" className={input} value={model ?? ''}
      onChange={e => setSelected(e.target.value)} disabled={busy || state.planning}>
      {!model && <option value="">{modelError ? 'Model list unavailable' : models.length ? 'Select a model' : 'Loading models...'}</option>}
      {model && !models.includes(model) && <option value={model}>{model}</option>}
      {models.map(id => <option key={id} value={id}>{id}</option>)}
    </select>
    {modelError && <p role="alert">{modelError}</p>}
    <p className="text-[#535D55]">The selected model generates the plan and runs its workers. Hydrogen uses your OpenRouter account.</p>
    {plan && model !== plan.model && <p>Generate a revised plan to switch models. The current plan uses {plan.model}.</p>}
    {plan && <textarea className={input} value={feedback} onChange={e => setFeedback(e.target.value)} placeholder="Describe changes to the worklists or dependencies" />}
    <button className={button} disabled={busy || state.planning || !model || !ready || !state.verified}
      onClick={() => act('propose', { feedback, model })}>
      {state.planning ? 'Planning...' : plan ? 'Generate revised plan' : state.planningError ? 'Retry planning' : 'Generate plan'}
    </button>
  </section>;
  if (stage && execution && plan) {
    return <section className="mx-auto w-full max-w-[760px] space-y-4 px-4 py-6">
      <h1 className="text-xl font-semibold">{stage === 'ship' ? 'Preview' : 'Review and integration'}</h1>
      <section className={panel + ' space-y-3'}>
        <p>{execution.status}</p>
        {Object.entries(execution.completed).map(([id, sha]) => <p key={id}>{id} <code className="break-all">{sha}</code></p>)}
        {execution.verified && <p>Verified commit <code className="break-all">{execution.verified}</code></p>}
        {execution.preview && <a className={button + ' inline-block'} href={execution.preview} target="_blank" rel="noreferrer">Open preview</a>}
        {execution.status === 'awaiting integration' && <button disabled={busy} className={button} onClick={() => act('integrate')}>Approve commits and integrate</button>}
      </section>
      {execution.error && <p role="alert">{execution.error}</p>}
    </section>;
  }
  return <section className="mx-auto w-full max-w-[1500px] space-y-4 px-3 py-4 text-sm text-[#202923] [overflow-wrap:anywhere] sm:px-6">
    <section className="flex flex-wrap items-center justify-between gap-3 border-b border-[#DAD9D3] pb-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{documents ? 'Documents' : showPlan ? (execution ? 'Execution' : 'Review plan') : 'Build'}</h1>
        {!documents && showPlan && <p className="mt-1 text-[#535D55]">
          {execution ? passed + ' of ' + tasks.length + ' tasks passed · ' + Object.keys(execution.workers).length + ' sessions'
            : tasks.length + ' tasks · ' + domains.length + ' domains · Revision ' + state?.revision}
        </p>}
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <span className="rounded-full bg-[#E1EFE7] px-3 py-1.5 font-medium text-[#234D42]">{documents && state?.run
        ? Object.keys(state.approved).length + ' of 3 approved'
        : state?.planning ? 'Generating plan' : execution?.status ??
        (plan?.approved ? 'Ready to dispatch' : plan && !plan.stale ? 'Awaiting plan approval' :
          state?.planningError ? 'Planning paused' : ready ? 'Awaiting plan generation' : state?.run ? 'Awaiting document approvals' : 'Awaiting Council meeting')}</span>
        {!documents && showPlan && plan && !execution && !plan.stale && (plan.approved ?
          <button className={button} disabled={busy || state?.planning || model !== plan.model}
            onClick={() => act('dispatch')}>Run OpenCode and approved checks</button> :
          <button className={button} disabled={busy || state?.planning || !ready || !state?.verified || model !== plan.model}
            onClick={() => act('approve-plan')}>Approve plan and commands</button>)}
        {!documents && showPlan && execution?.status === 'awaiting integration' &&
          <button className={button} disabled={busy} onClick={() => act('integrate')}>Approve commits and integrate</button>}
      </div>
    </section>
    {!documents && state?.planningError && !error && <p role="alert" className="rounded-md bg-red-50 p-3 text-red-800">
      {previousModel && previousModel !== model && <span className="block font-medium">Previous attempt with {previousModel}</span>}
      {state.planningError}
    </p>}
    {error && <p role="alert" className="rounded-md bg-red-50 p-3 text-red-800">{error}</p>}
    {state && !state.run ? <p>{state?.status === 'meeting' ? 'Council is preparing the documents.' :
      'Complete a Council meeting to review its documents here.'} <a className="underline" href="#genui">Open GenUI</a></p>
      : state?.run && <>
      <div className="flex flex-wrap items-center gap-3 empty:hidden">
        {!documents && !ready && <a href="#documents" className={button}>Review documents</a>}
        {documents && (onContinue
          ? <button className={tab} disabled={!ready} onClick={onContinue}>Continue to build</button>
          : <a href="#execution" className={tab}>Open execution</a>)}
        {!documents && agents.length > 0 && plan && <div role="group" aria-label="Runtime" className="flex flex-wrap gap-1">
          {(['both', 'openCode', 'agents'] as const).map(value => <button key={value} className={tab}
            aria-pressed={runtime === value} onClick={() => setRuntime(value)}>
            {value === 'both' ? 'Both' : value === 'openCode' ? 'OpenCode' : 'Agent runtime'}
          </button>)}
        </div>}
        {plan?.stale && <strong className="text-amber-800">Documents changed. Review and regenerate the plan.</strong>}
        {!state.verified && <strong className="text-red-800">Council verification failed.</strong>}
        {!documents && showPlan && execution && !['blocked', 'interrupted'].includes(execution.status) &&
          <button className={button} onClick={() => act('stop')}>Stop run</button>}
      </div>
      {!documents && execution?.error && <p role="alert" className="text-red-800">{execution.error}</p>}
      {!documents && showPlan && (execution?.recoverable || (execution?.status === 'blocked' &&
        ['Worker stopped or timed out', 'Worker exceeded 10 minutes of active execution'].includes(execution.error ?? ''))) &&
        <button className={button} disabled={busy} onClick={() => act('recover')}>Check interrupted task and resume</button>}
      {!documents && showPlan && execution?.preview && <a className={button} href={execution.preview} target="_blank" rel="noreferrer">Open preview</a>}
      {documents ? <section className={panel + ' mx-auto max-w-5xl'}>
        <div className="flex flex-wrap gap-2">{names.map(name =>
          <button key={name} aria-pressed={doc === name} className={tab}
            onClick={() => setDoc(name)}>{name} {state.approved[name] && state.approved[name] === state.versions[name] && '✓'}</button>)}</div>
        <pre className='my-4 max-h-[55vh] overflow-auto whitespace-pre-wrap rounded-lg bg-[#F7F7F4] p-4 text-[15px] leading-7'>{state.documents[doc]}</pre>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <code className="text-xs">{state.versions[doc]}</code>
          <button className={button} disabled={busy || state.approved[doc] === state.versions[doc]}
            onClick={() => act('approve-document', { document: doc, identity: state.versions[doc] })}>
            {state.approved[doc] === state.versions[doc] ? 'Approved' : 'Approve this version'}</button>
        </div>
      </section> : <>
        {!showPlan ? <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_310px]">
          <div className="min-w-0 space-y-4">{planningAction}{agentPanel}</div>
          {conversation}
        </div> : <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <nav aria-label="Plan views" className="flex flex-wrap gap-1">
              {planViews.filter(item => item.id !== 'revise' || !execution).map(({ id, title, icon: Icon }) =>
                <button key={id} aria-pressed={currentView === id} onClick={() => setView(id)}
                  className="flex items-center gap-1.5 rounded-lg px-3 py-2 font-medium text-[#535D55] hover:bg-[#F0F0EB] aria-pressed:bg-[#E1EFE7] aria-pressed:text-[#234D42]">
                  <Icon size={16} />{title}
                </button>)}
            </nav>
            <span className="text-xs text-[#535D55]">{plan.model}</span>
          </div>
          {model !== plan.model && !execution && <p className="text-amber-800">Choose {plan.model} or generate a revised plan before continuing.</p>}
          {currentView === 'revise' && planningAction}
          {view === 'discussion' && conversation}
          {view === 'graph' && <Graph key={plan.id} tasks={tasks} execution={execution} select={showSession} />}
          {view === 'commands' && <section className={panel + ' space-y-4'}>
            <h2 className="text-lg font-semibold">Integration and preview</h2>
            <p className={code}>{execution ? execution.root + ' · ' + execution.base :
              plan.root ? plan.root + ' · ' + plan.base : 'DEVOS will create a local Git repository when you dispatch this plan.'}</p>
            <h3 className="font-medium">Regression checks</h3>
            <pre className={code}>{plan.work.regression.map(cmd => JSON.stringify(cmd)).join('\n')}</pre>
            <h3 className="font-medium">Local preview</h3>
            <pre className={code}>{JSON.stringify(plan.work.preview)}</pre>
            {execution?.verified && <code>{execution.verified}</code>}
            {tasks.map(t => <details key={t.id} className="border-t border-[#E2E0D9] pt-3">
              <summary className="cursor-pointer font-medium">{t.id} · {t.checks.length} checks</summary>
              <pre className={code}>{t.checks.map(cmd => JSON.stringify(cmd)).join('\n')}</pre>
            </details>)}
          </section>}
          {currentView === 'tasks' && <div className="grid items-start gap-4 md:grid-cols-[minmax(230px,30%)_minmax(0,1fr)]">
            <nav ref={taskList} aria-label="Tasks by domain" className={panel + ' space-y-4 scroll-mt-28'}>
              {domains.map(name => <div key={name}>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-[#535D55]">{name}</h3>
                {tasks.filter(t => t.domain === name).map(t => <button key={t.id}
                  aria-pressed={task?.id === t.id} onClick={() => showSession(name, t.id)}
                  className="flex w-full items-center gap-2 rounded-lg px-3 py-2.5 text-left font-medium hover:bg-[#F4F3EE] aria-pressed:bg-[#E1EFE7] aria-pressed:text-[#234D42]">
                  {execution?.completed[t.id] && <CircleCheck size={16} className="shrink-0" />}
                  <span className="flex-1">{t.id}</span>
                  {execution?.queue[name]?.task === t.id && <span className="text-xs">{execution.queue[name].status}</span>}
                  <ChevronRight size={15} className="shrink-0" />
                </button>)}
              </div>)}
              {execution && <button className={tab} onClick={() => showSession('Integration')}>Integration session</button>}
            </nav>
            <section ref={sessionPanel} tabIndex={-1} className={panel + ' space-y-4 scroll-mt-28 outline-none'}>
              <button className="text-sm font-medium text-[#234D42] md:hidden"
                onClick={() => taskList.current?.scrollIntoView({ block: 'start' })}>Back to tasks</button>
              {!task && <h2 className="text-xl font-semibold">Integration</h2>}
              {task && <div key={task.id} className="space-y-4 leading-6">
                <div>
                  <h2 className="text-xl font-semibold tracking-tight">{task.id}</h2>
                  {dependencies.length > 0 && <p className="mt-1 text-[#535D55]">After {dependencies.join(', ')}</p>}
                </div>
                <p className="whitespace-pre-wrap text-[15px]">{task.description}</p>
                <div className="rounded-lg bg-[#EFF5F1] p-3">
                  <h3 className="font-semibold text-[#234D42]">Expected result</h3>
                  <p className="whitespace-pre-wrap">{task.deliverable}</p>
                </div>
                {state.reviewNotes?.[task.id]?.map(note =>
                  <p key={note} className="rounded-lg bg-amber-50 px-3 py-2 text-amber-900">{note}</p>)}
                <RequirementDetails task={task} requirements={state.requirements} />
                <details className="rounded-lg border border-[#E2E0D9] px-3 py-2">
                  <summary className="cursor-pointer font-medium">Files in scope ({task.files.length})</summary>
                  <pre className={code}>{task.files.join('\n')}</pre>
                </details>
                <details className="rounded-lg border border-[#E2E0D9] px-3 py-2">
                  <summary className="cursor-pointer font-medium">Verification ({task.checks.length})</summary>
                  <pre className={code}>{task.checks.map(cmd => JSON.stringify(cmd)).join('\n')}</pre>
                </details>
                {execution?.completed[task.id] && <p>Commit <code>{execution.completed[task.id]}</code></p>}
              </div>}
              {worker ? <>
                <h3 className="font-semibold">Worker session · {worker.status}</h3>
                <p className={code}>{worker.session} · {worker.workspace}</p>
                {Object.entries(worker.pins ?? {}).map(([task, sha]) => <p key={task} className={code}>{task} · {sha}</p>)}
                <p className="text-[#535D55]">Edits to approved task files are allowed automatically.</p>
                <pre className={code + ' max-h-[40vh] overflow-auto rounded-lg bg-[#171717] p-4 text-white'}>
                  {worker.messages.join('\n\n')}
                  {worker.checks.map(check => '\n' + JSON.stringify(check.argv) + ' · Exit ' + check.exit + '\n' + check.output)}
                  {worker.output}
                </pre>
                {worker.task && worker.status === 'running' && <div className="flex gap-2">
                  <input className={input} value={message} placeholder="Message for the next turn" onChange={e => setMessage(e.target.value)} />
                  <button className={button} disabled={busy || !message.trim() || Boolean(worker.queued)}
                    onClick={async () => { if (await act('message', { domain: activeDomain, task: worker.task, feedback: message })) setMessage(''); }}>Send</button>
                </div>}
                {worker.queued && <p>Queued · {worker.queued}</p>}
              </> : execution && <p>Session starts when dependencies pass.</p>}
            </section>
          </div>}
          {agentPanel}
        </>}
      </>}
    </>}
    {!documents && state && !state.run && <div className="grid gap-4 lg:grid-cols-2">{agentPanel}{conversation}</div>}
  </section>;
}
