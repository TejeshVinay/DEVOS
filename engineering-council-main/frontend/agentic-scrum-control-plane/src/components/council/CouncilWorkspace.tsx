import React, { useEffect, useRef, useState } from 'react';
import { Check, Copy, ChevronRight, CircleCheck, ListChecks, MessageSquare, Pencil, Terminal } from 'lucide-react';
import { Ship } from './Ship';
import { UsageSummary } from './UsageSummary';
import { IntegrationReview } from './IntegrationReview';
import { useWorkspace } from '../../state/WorkspaceProvider';
import { MeetingMessage } from '../phases/BrainstormPhase';
import { useMeetingTranscript } from '../../views/GenUIView/useMeetingTranscript';
import { LiveTerminal } from '../common/LiveTerminal';

import { useCouncilPlan, documentNames as names, executionPlanDocument, planFilename, type Task, type State } from '../../state/CouncilPlan';

const button = 'rounded-lg bg-[#C50000] px-4 py-2.5 text-sm font-medium text-white hover:bg-[#B90000] disabled:opacity-40';
const tab = 'rounded-lg border border-[#DADADA] bg-white px-4 py-2 font-medium aria-pressed:bg-[#161616] aria-pressed:text-white';
const panel = 'min-w-0 rounded-xl border border-[#E2E2E2] bg-white p-4 sm:p-5';
const input = 'w-full rounded-md border border-[#DADADA] p-3 text-sm';
const planViews = [
  { id: 'tasks', title: 'Tasks', icon: ListChecks },
  { id: 'commands', title: 'Run & test', icon: Terminal },
  { id: 'discussion', title: 'Discussion', icon: MessageSquare },
  { id: 'revise', title: 'Revise', icon: Pencil },
] as const;

const code = 'whitespace-pre-wrap [overflow-wrap:anywhere] font-mono text-xs leading-6';

function CopyButton({ value, label }: { value: string; label: string }) {
  const [status, setStatus] = useState<'idle' | 'copied' | 'failed'>('idle');
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setStatus('copied');
    } catch {
      setStatus('failed');
    }
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setStatus('idle'), 1800);
  };

  return <button type="button" aria-label={label} onClick={copy}
    className={'grid place-items-center rounded-lg border px-4 py-2 font-medium motion-safe:transition-colors ' +
      (status === 'copied' ? 'border-[#161616] bg-[#161616] text-white' :
        status === 'failed' ? 'border-[#C50000] text-[#A00000]' : 'border-[#DADADA] bg-white hover:bg-[#F5F5F5]')}>
    <span aria-hidden="true" className={'col-start-1 row-start-1 flex items-center gap-2 ' + (status === 'idle' ? '' : 'invisible')}>
      <Copy size={16} />{label}
    </span>
    <span role="status" className="col-start-1 row-start-1 flex items-center gap-2">
      {status === 'copied' && <><Check size={18} className="motion-safe:animate-[copy-check_220ms_ease-out]" />Copied</>}
      {status === 'failed' && 'Copy failed'}
    </span>
  </button>;
}

function RequirementDetails({ task, requirements }: { task: Task; requirements: State['requirements'] }) {
  if (!requirements) return <p className="text-xs">{task.requirements.join(', ')}</p>;
  return <details className="rounded-lg border border-[#E2E2E2] px-3 py-2">
    <summary className="cursor-pointer font-medium text-[#161616]">
      Requirements and acceptance criteria ({task.requirements.length})
    </summary>
    {task.requirements.map(ref => {
      const detail = requirements[ref];
      return <div key={ref} className="mt-3 border-t border-[#E2E2E2] pt-3">
        <h4 className="font-semibold">{ref} {detail?.title}</h4>
        <p>{detail?.description}</p>
        {detail?.criteria && <p className="mt-2 whitespace-pre-wrap text-[#555555]">
          {detail.criteria.replaceAll('**', '')}
        </p>}
      </div>;
    })}
  </details>;
}

export default function CouncilWorkspace({ documents = false, stage, onContinue }: {
  documents?: boolean;
  stage?: 'review' | 'ship';
  onContinue?: () => void;
}) {
  const { snapshot } = useWorkspace();
  const { state, error, busy, act } = useCouncilPlan()!;
  const { transcript } = useMeetingTranscript();
  const agents = snapshot.agents.filter(agent => !['agent-sm', 'sme-01'].includes(agent.id));
  const agentRuntime = state?.engine === 'agent';
  const [selectedTask, setSelectedTask] = useState('');
  const [doc, setDoc] = useState(names[0]);
  const [feedback, setFeedback] = useState('');
  const [skill, setSkill] = useState('implementation-plan');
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
    if (agentRuntime || documents || state?.execution || !state?.run) return;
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
  }, [agentRuntime, documents, state?.run, state?.execution?.status, refreshModels]);
  const plan = state?.plan;
  const previousModel = state?.planningModel;
  const model = selected || (previousModel && models.includes(previousModel) ? previousModel : plan?.model) || (state?.preferredModel && models.includes(state.preferredModel) ? state.preferredModel : models[0]);
  const execution = state?.execution;

  useEffect(() => {
    setView('tasks');
    setDoc(names[0]);
    setSkill(plan?.skill ?? 'implementation-plan');
    setDomain('');
    setSelectedTask('');
    setMessage('');
    setFeedback('');
    setSelected('');
  }, [state?.run, plan?.id]);
  function showSession(name: string, id = '') {
    setMessage('');
    setView('tasks');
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

  const planSelected = doc === planFilename && plan;
  const ready = state?.run && names.every(name => state.versions[name] === state.approved[name]);
  const showAgents = agentRuntime && agents.length > 0;
  const showPlan = plan && !agentRuntime;
  const tasks = plan?.work.tasks ?? [];
  const domains = [...new Set(tasks.map(t => t.domain))];
  const task = tasks.find(t => t.id === selectedTask) ?? (domain ? undefined : tasks[0]);
  const activeDomain = domain || task?.domain;
  const worker = activeDomain ? execution?.workers[activeDomain] : undefined;
  const currentView = execution && view === 'revise' ? 'tasks' : view;
  const prior = task && tasks.slice(0, tasks.indexOf(task)).reverse().find(t => t.domain === task.domain);
  const dependencies = task ? [...new Set([...task.depends, ...(prior ? [prior.id] : [])])] : [];
  const passed = Object.keys(execution?.completed ?? {}).length;
  const integration = execution?.workers.Integration;
  const checks = integration?.checks.filter(check => check.commit === execution?.verified && check.exit === 0) ?? [];
  const buildFolder = integration?.workspace.replace(/[\\/]Integration[\\/]worktree$/i, '');
  const launch = plan?.work.preview ?? [];
  const command = (args: string[]) => args.map(arg =>
    /^[a-zA-Z0-9_./:@=+-]+$/.test(arg) ? arg : "'" + arg.replaceAll("'", "''") + "'").join(' ');
  const runCommands = ['cd Integration\\worktree', command(launch)].join('\n');
  const recent = transcript.filter(msg => msg.speakerId !== 'agent-sm' || msg.isQuestionForSME);
  const latest = (recent.length ? recent : transcript).slice(-4).reverse();
  const conversation = <aside className={panel + ' space-y-3'}>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="font-semibold">Latest discussion</h2>
      {!showPlan && <a href="#genui" className="text-sm font-medium text-[#161616] hover:underline">Open GenUI</a>}
    </div>
    <div className={'space-y-3 overflow-y-auto ' + (showPlan ? 'max-h-[65vh]' : 'max-h-[360px]')}>
      {latest.map(msg => <MeetingMessage key={msg.meetId + '/' + msg.id} msg={msg} />)}
      {!latest.length && <p className="text-[#555555]">No meeting messages yet.</p>}
    </div>
  </aside>;
  const agentPanel = showAgents && <section className={panel + ' space-y-3'}>
    <h2 className="font-semibold">Agent runtime</h2>
    {agents.map(agent => <details key={agent.id} className="rounded-lg border border-[#E2E2E2] p-3">
      <summary className="cursor-pointer font-medium">{agent.name} · {agent.status}</summary>
      <p className="py-2">{agent.activeTask}</p>
      {agent.terminal?.length && <LiveTerminal agentName={agent.name} lines={agent.terminal} maxHeight={260} />}
    </details>)}
  </section>;
  const planningAction = !agentRuntime && !execution && state?.run && <section className={panel + ' space-y-3'}>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="font-semibold">OpenCode worker model</h2>
      <button className={tab} disabled={busy || state.planning} onClick={() => setRefreshModels(n => n + 1)}>Refresh models</button>
    </div>
    <select aria-label="OpenCode worker model" className={input} value={model ?? ''}
      onChange={e => setSelected(e.target.value)} disabled={busy || state.planning}>
      {!model && <option value="">{modelError ? 'Model list unavailable' : models.length ? 'Select a model' : 'Loading models...'}</option>}
      {model && !models.includes(model) && <option value={model}>{model}</option>}
      {models.map(id => <option key={id} value={id}>{id}</option>)}
    </select>
    {modelError && <p role="alert">{modelError}</p>}
    <label htmlFor="planning-skill" className="block font-semibold">Planning skill</label>
    <select id="planning-skill" className={input} value={skill} disabled={busy || state.planning}
      onChange={event => setSkill(event.target.value)}>
      <option value="implementation-plan">Implementation plan</option>
      <option value="understand-and-plan">Understand and plan</option>
      <option value="think-and-plan">Think and plan</option>
    </select>
    <p className="text-[#555555]">Council’s API model writes the plan. OpenCode uses the selected worker model for implementation and integration.</p>
    {plan && model !== plan.model && <p>Generate a revised plan to switch models. The current plan uses {plan.model}.</p>}
    {plan && <textarea className={input} value={feedback} onChange={e => setFeedback(e.target.value)} placeholder="Describe changes to the worklists or dependencies" />}
    <button className={button} disabled={busy || state.planning || !model || !ready || !state.verified}
      onClick={() => act('propose', { feedback, model, skill })}>
      {state.planning ? 'Planning...' : plan ? 'Generate revised plan' : state.planningError ? 'Retry planning' : 'Generate plan'}
    </button>
  </section>;
  if (stage === 'ship') return <Ship key={state?.run} />;
  if (stage === 'review' && execution && plan) {
    return <IntegrationReview key={plan.id} tasks={tasks} execution={execution} requirements={state.requirements} />;
  }
  return <section className="mx-auto w-full max-w-[1500px] space-y-4 px-3 py-4 text-sm text-[#161616] [overflow-wrap:anywhere] sm:px-6">
    <section className="flex flex-wrap items-center justify-between gap-3 border-b border-[#DADADA] pb-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{documents ? 'Documents' : showPlan ? (execution ? 'Execution' : 'Review plan') : 'Build'}</h1>
        {!documents && showPlan && <p className="mt-1 text-[#555555]">
          {execution ? passed + ' of ' + tasks.length + ' tasks passed · ' + Object.keys(execution.workers).length + ' sessions'
            : tasks.length + ' tasks · ' + domains.length + ' domains · Revision ' + state?.revision}
        </p>}
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <span className="rounded-full bg-[#F2F2F2] px-3 py-1.5 font-medium text-[#161616]">{documents && state?.run
        ? Object.keys(state.approved).length + ' of 3 approved'
        : agentRuntime ? state?.agentRun?.status ?? 'Agent Runtime' : state?.planning ? 'Generating plan' : execution?.status ??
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
    {!documents && <UsageSummary usage={state?.usage} />}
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
        {plan?.stale && <strong className="text-[#AF0000]">Documents changed. Review and regenerate the plan.</strong>}
        {!state.verified && <strong className="text-red-800">Council verification failed.</strong>}
        {!documents && showPlan && execution && !['blocked', 'interrupted', 'preview', 'verified', 'stopped'].includes(execution.status) &&
          <button className={button} onClick={() => act('stop')}>Stop run</button>}
      </div>
      {!documents && execution?.error && <p role="alert" className="text-red-800">{execution.error}</p>}
      {!documents && showPlan && (execution?.recoverable || (execution?.status === 'blocked' &&
        ['Worker stopped or timed out', 'Worker exceeded 10 minutes of active execution'].includes(execution.error ?? ''))) &&
        <button className={button} disabled={busy} onClick={() => act('recover')}>Check interrupted task and resume</button>}
      {!documents && currentView !== 'commands' && (execution?.verified || state.agentRun?.verified) && <div className="flex flex-wrap items-center gap-2 py-1">
        <a className={tab} href="#ship">Open Ship</a>
        {showPlan && execution?.preview && <a className={button} href={execution.preview} target="_blank" rel="noreferrer">Open preview</a>}
      </div>}

      {documents ? <section className={panel + ' mx-auto max-w-5xl'}>
        <div className="flex flex-wrap gap-2">{(plan ? [...names, planFilename] : names).map(name =>
          <button key={name} aria-pressed={doc === name} className={tab}
            onClick={() => setDoc(name)}>{name} {state.approved[name] && state.approved[name] === state.versions[name] && '✓'}</button>)}</div>
        <pre className='my-4 max-h-[55vh] overflow-auto whitespace-pre-wrap rounded-lg bg-[#F7F7F7] p-4 text-[15px] leading-7'>{planSelected ? executionPlanDocument(planSelected, state.requirements) : state.documents[doc]}</pre>
        <div className="flex flex-wrap items-center justify-between gap-2">
          {planSelected ? <a href="#execution" className={tab}>View tasks and plan approval</a> : <>
            <code className="text-xs">{state.versions[doc]}</code>
          <button className={button} disabled={busy || state.approved[doc] === state.versions[doc]}
            onClick={() => act('approve-document', { document: doc, identity: state.versions[doc] })}>
            {state.approved[doc] === state.versions[doc] ? 'Approved' : 'Approve this version'}</button>
          </>}
        </div>
      </section> : <>
        {!showPlan ? <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_310px]">
          <div className="min-w-0 space-y-4">
            {agentRuntime && <section className={panel + ' space-y-3'}>
              <h2 className="font-semibold">Agent Runtime</h2>
              <p>Council developers plan and implement the approved project in sprints.</p>
              {!state.agentRun && <button className={button} disabled={busy || !ready || !state.verified}
                onClick={() => act('start-agent')}>Start Agent Runtime</button>}
              {state.agentRun?.error && <p role="alert">{state.agentRun.error}</p>}
              {state.agentRun && <a className="underline" href="#overview">View agents in Control Plane</a>}
            </section>}
            {planningAction}{agentPanel}
          </div>
          {conversation}
        </div> : <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <nav aria-label="Plan views" className="flex flex-wrap gap-1">
              {planViews.filter(item => item.id !== 'revise' || !execution).map(({ id, title, icon: Icon }) =>
                <button key={id} aria-pressed={currentView === id} onClick={() => setView(id)}
                  className="flex items-center gap-1.5 rounded-lg px-3 py-2 font-medium text-[#555555] hover:bg-[#F0F0F0] aria-pressed:bg-[#FFE8E8] aria-pressed:text-[#AE0000]">
                  <Icon size={16} />{title}
                </button>)}
            </nav>
            <a href="#canvas" className="font-medium text-[#161616] underline">View dependencies in Control Plane</a>
            <span className="text-xs text-[#555555] break-all">{plan.model}</span>
          </div>
          {model !== plan.model && !execution && <p className="text-[#AF0000]">Choose {plan.model} or generate a revised plan before continuing.</p>}
          {currentView === 'revise' && planningAction}
          {view === 'discussion' && conversation}

          {currentView === 'commands' && <section className={panel + ' space-y-5'}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold">Local preview</h2>
                <p className="text-[#555555]">{execution?.preview ? 'Running' : execution?.status === 'starting' ? 'Starting…' : execution?.verified ? 'Stopped' : 'Available after integration'}</p>
              </div>
              {execution?.verified && <div className="flex flex-wrap items-center gap-2">
                {execution.preview && <a className={button} href={execution.preview} target="_blank" rel="noreferrer">Open app</a>}
                <button className={tab} disabled={busy || execution.status === 'starting'}
                  onClick={() => act(execution.preview ? 'stop-preview' : 'start-preview')}>
                  {execution.status === 'starting' ? 'Starting…' : execution.preview ? 'Stop preview' : 'Start preview'}
                </button>
              </div>}
            </div>
            {execution?.previewError && <p role="alert" className="text-red-800">{execution.previewError}</p>}
            <section className="space-y-3 border-t border-[#E2E2E2] pt-4">
              <h3 className="font-semibold">Run from PowerShell</h3>
              <p className="text-[#555555]">Open PowerShell in the build folder. {execution?.preview && 'Stop the preview first to free port ' + plan.work.port + '.'}</p>
              {plan.work.services?.map(service => <div key={service.port} className="space-y-2">
                <p>{service.name} · Run in a separate PowerShell window first</p>
                <pre className={code + ' rounded-lg bg-[#161616] p-4 text-white'}>{['cd Integration\\worktree', command(service.command)].join('\n')}</pre>
                <CopyButton value={['cd Integration\\worktree', command(service.command)].join('\n')} label={'Copy ' + service.name + ' command'} />
              </div>)}
              <pre className={code + ' rounded-lg bg-[#161616] p-4 text-white'}>{runCommands}</pre>
              <div className="flex flex-wrap items-center gap-3">
                <CopyButton value={runCommands} label="Copy commands" />
                {buildFolder && <CopyButton value={buildFolder} label="Copy build folder" />}
              </div>
            </section>
            <details className="border-t border-[#E2E2E2] pt-4">
              <summary className="cursor-pointer font-semibold">Test results · {passed} of {tasks.length} tasks complete
                {checks.length > 0 && ' · ' + checks.length + (checks.length === 1 ? ' regression check passed' : ' regression checks passed')}
              </summary>
              <div className="mt-3 space-y-3">
                <pre className={code}>{plan.work.regression.map(command).join('\n')}</pre>
                {integration?.checks.map((check, i) => <details key={i}>
                  <summary className="cursor-pointer">{check.exit === 0 ? 'Passed' : 'Failed'} · {command(check.argv)}</summary>
                  <pre className={code + ' max-h-60 overflow-auto'}>{check.output}</pre>
                </details>)}
                {tasks.map(t => <details key={t.id}>
                  <summary className="cursor-pointer">{t.id} · {t.checks.length} {t.checks.length === 1 ? 'check' : 'checks'}</summary>
                  <pre className={code}>{t.checks.map(command).join('\n')}</pre>
                  {execution?.workers[t.domain]?.checks.filter(check => check.commit === execution.completed[t.id]).map((check, i) =>
                    <pre key={i} className={code + ' max-h-60 overflow-auto'}>{check.output}</pre>)}
                </details>)}
              </div>
            </details>
            <details className="border-t border-[#E2E2E2] pt-4">
              <summary className="cursor-pointer font-medium">Git and build details</summary>
              <div className="mt-3 space-y-2">
                <p>Starting checkout <code>{execution?.root ?? plan.root ?? 'Created at dispatch'}</code></p>
                <p>Base commit <code>{execution?.base ?? plan.base}</code></p>
                {integration && <p>Finished project <code>{integration.workspace}</code></p>}
                {execution?.verified && <p>Verified commit <code>{execution.verified}</code></p>}
              </div>
            </details>
          </section>}
          {currentView === 'tasks' && <div className="grid items-start gap-4 md:grid-cols-[minmax(230px,30%)_minmax(0,1fr)]">
            <nav ref={taskList} aria-label="Tasks by domain" className={panel + ' space-y-4 scroll-mt-28'}>
              {domains.map(name => <div key={name}>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-[#555555]">{name}</h3>
                {tasks.filter(t => t.domain === name).map(t => <button key={t.id}
                  aria-pressed={task?.id === t.id} onClick={() => showSession(name, t.id)}
                  className="flex w-full min-w-0 items-center gap-2 rounded-lg px-3 py-2.5 text-left font-medium hover:bg-[#F5F5F5] aria-pressed:bg-[#FFE8E8] aria-pressed:text-[#AE0000]">
                  {execution?.completed[t.id] && <CircleCheck size={16} className="shrink-0" />}
                  <span className="flex-1">{t.id}</span>
                  {execution?.queue[name]?.task === t.id && <span className="text-xs">{execution.queue[name].status}</span>}
                  <ChevronRight size={15} className="shrink-0" />
                </button>)}
              </div>)}
              {execution && <button className={tab} onClick={() => showSession('Integration')}>Integration session</button>}
            </nav>
            <section ref={sessionPanel} tabIndex={-1} className={panel + ' space-y-4 scroll-mt-28 outline-none'}>
              <button className="text-sm font-medium text-[#161616] md:hidden"
                onClick={() => taskList.current?.scrollIntoView({ block: 'start' })}>Back to tasks</button>
              {!task && <h2 className="text-xl font-semibold">Integration</h2>}
              {task && <div key={task.id} className="space-y-4 leading-6">
                <div>
                  <h2 className="text-xl font-semibold tracking-tight">{task.id}</h2>
                  {dependencies.length > 0 && <p className="mt-1 text-[#555555]">After {dependencies.join(', ')}</p>}
                </div>
                <p className="whitespace-pre-wrap text-[15px]">{task.description}</p>
                <div className="rounded-lg bg-[#F5F5F5] p-3">
                  <h3 className="font-semibold text-[#161616]">Expected result</h3>
                  <p className="whitespace-pre-wrap">{task.deliverable}</p>
                </div>
                {state.reviewNotes?.[task.id]?.map(note =>
                  <p key={note} className="rounded-lg bg-[#FFF1F1] px-3 py-2 text-[#9D0000]">{note}</p>)}
                <RequirementDetails task={task} requirements={state.requirements} />
                <details className="rounded-lg border border-[#E2E2E2] px-3 py-2">
                  <summary className="cursor-pointer font-medium">Files in scope ({task.files.length})</summary>
                  <pre className={code}>{task.files.join('\n')}</pre>
                </details>
                <details className="rounded-lg border border-[#E2E2E2] px-3 py-2">
                  <summary className="cursor-pointer font-medium">Verification ({task.checks.length})</summary>
                  <pre className={code}>{task.checks.map(cmd => JSON.stringify(cmd)).join('\n')}</pre>
                </details>
                {execution?.completed[task.id] && <p>Commit <code>{execution.completed[task.id]}</code></p>}
              </div>}
              {worker ? <>
                <h3 className="font-semibold">Worker session · {worker.status}</h3>
                <p className={code}>{worker.session} · {worker.workspace}</p>
                {Object.entries(worker.pins ?? {}).map(([task, sha]) => <p key={task} className={code}>{task} · {sha}</p>)}
                <p className="text-[#555555]">Edits to approved task files are allowed automatically.</p>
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
