import { ArrowUpRight, Check, ChevronRight, CircleAlert, Clock, GitMerge } from 'lucide-react';
import { useCouncilPlan, type Execution, type State, type Task } from '../../state/CouncilPlan';

const primary = 'inline-flex items-center justify-center gap-2 rounded-lg bg-[#C50000] px-4 py-2.5 font-semibold text-white hover:bg-[#A90000] disabled:opacity-50';
const secondary = 'inline-flex items-center justify-center gap-2 rounded-lg border border-[#DADADA] bg-white px-4 py-2.5 font-medium hover:bg-[#F5F5F5]';
const section = 'space-y-3 rounded-xl border border-[#E2E2E2] bg-white p-4 sm:p-5';

function resultLabel(check: Execution['workers'][string]['checks'][number]) {
  const count = check.output.match(/^# pass (\d+)\s*$/m);
  return check.exit !== 0 ? 'Failed' : count ? count[1] + ' tests passed' : 'Passed';
}

export function IntegrationReview({ tasks, execution, requirements }: {
  tasks: Task[];
  execution: Execution;
  requirements: State['requirements'];
}) {
  const { state, busy, act, error, feedback, setFeedback } = useCouncilPlan()!;
  const integration = execution.workers.Integration;
  const checks = integration?.checks ?? [];
  const latest = checks.filter(check => check.commit === (execution.verified ?? integration?.commit));
  const previous = checks.filter(check => !latest.includes(check));
  const completed = tasks.filter(task => execution.completed[task.id]).length;
  const ready = execution.status === 'awaiting integration';
  const verified = Boolean(execution.verified);
  const failed = execution.status === 'blocked' || execution.status === 'interrupted' || execution.status === 'stopped';
  const finding = integration?.messages.filter(line => line.startsWith('assistant · ')).at(-1)?.slice('assistant · '.length).trim();
  const draft = finding?.replace(/^[-*] /, '') ?? '';
  const nextFeedback = [feedback.trim(), draft].filter(Boolean).join('\n\n');
  const canDraft = verified && !state?.acceptance && !state?.feedback && draft && !feedback.includes(draft);
  const title = verified ? 'Build verified' : ready ? 'Ready to integrate' : failed ? 'Integration paused' : 'Integrating changes';
  const issue = error || execution.error || execution.previewError;
  return <section className="mx-auto w-full max-w-[960px] space-y-4 px-3 py-5 text-sm [overflow-wrap:anywhere] sm:px-6">
    <header className="flex flex-wrap items-center justify-between gap-3">
      <h1 className="text-xl font-semibold tracking-tight">Review and integration</h1>
      <a className="text-sm font-medium underline underline-offset-4" href="#canvas">Inspect in Control Plane</a>
    </header>
    <section className={section}>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-semibold">
            {verified ? <Check size={20} /> : failed ? <CircleAlert size={20} /> : <GitMerge size={20} />}
            {title}
          </h2>
          <p className="mt-1 text-[#555555]">{completed} of {tasks.length} tasks complete · {execution.preview ? 'Preview running' : verified ? 'Preview stopped' : ready ? 'Awaiting your approval' : failed ? 'Review the error below' : 'Combining work and running checks'}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {ready && <button disabled={busy} className={primary} onClick={() => act('integrate')}>Approve and integrate</button>}
          {execution.preview && <a className={primary} href={execution.preview} target="_blank" rel="noreferrer">Open app <ArrowUpRight size={16} /></a>}
          {verified && <a className={secondary} href="#ship">Go to Ship <ChevronRight size={16} /></a>}
          {failed && <a className={secondary} href="#execution">Inspect workers</a>}
        </div>
      </div>
      {issue && <p role="alert" className="rounded-lg bg-[#FFF1F1] p-3 text-[#A00000]">{issue}</p>}
      {ready && <p>Approval merges the completed worktrees, runs the regression suite and starts the local preview if the checks pass.</p>}
    </section>
    {draft && <section className="space-y-3 rounded-xl border border-[#E2E2E2] border-l-4 border-l-[#C50000] bg-white p-4 sm:p-5">
      <h2 className="font-semibold">Integration review · OpenCode</h2>
      <p className="whitespace-pre-wrap leading-6">{draft}</p>
      {canDraft && nextFeedback.length > 4000 && <p>Shorten your draft in Ship to add this finding.</p>}
      {canDraft && nextFeedback.length <= 4000 && <button className={secondary} onClick={() => {
        setFeedback(nextFeedback);
        window.location.hash = 'ship';
      }}>Add to feedback draft <ChevronRight size={15} /></button>}
    </section>}
    <section className={section}>
      <h2 className="font-semibold">Regression results</h2>
      {!latest.length && <p className="text-[#555555]">{verified ? 'No results recorded for this commit.' : 'Checks run after the worktrees merge.'}</p>}
      {latest.map((check, index) => <details key={index}>
        <summary className="cursor-pointer font-medium">{resultLabel(check)} · <code>{check.argv.join(' ')}</code></summary>
        <pre className="mt-3 max-h-64 overflow-auto whitespace-pre-wrap rounded-lg bg-[#161616] p-4 text-xs text-white">{check.output}</pre>
      </details>)}
      {previous.length > 0 && <details>
        <summary className="cursor-pointer text-[#555555]">Earlier runs ({previous.length})</summary>
        {previous.map((check, index) => <details key={index} className="mt-2">
          <summary className="cursor-pointer">{resultLabel(check)} · {check.commit.slice(0, 7)} · {check.argv.join(' ')}</summary>
          <pre className="max-h-64 overflow-auto whitespace-pre-wrap text-xs">{check.output}</pre>
        </details>)}
      </details>}
    </section>
    <section className={section}>
      <h2 className="font-semibold">What to verify</h2>
      {tasks.map(task => <details key={task.id} className="border-t border-[#E2E2E2] pt-3">
        <summary className="cursor-pointer font-medium">
          <span className="inline-flex items-center gap-2 align-middle">
            {execution.completed[task.id] ? <Check size={16} /> : <Clock size={16} />}
            {task.id.replaceAll('-', ' ')}
          </span>
        </summary>
        <p className="mt-2 leading-6">{task.deliverable}</p>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-[#555555]">
          {task.requirements.map(ref => <li key={ref}>{requirements?.[ref]?.title || ref}</li>)}
        </ul>
      </details>)}
    </section>
    <details className={section}>
      <summary className="cursor-pointer font-medium">Git and build details</summary>
      {Object.entries(execution.completed).map(([id, sha]) => <p key={id}>{id} <code>{sha}</code></p>)}
      {execution.verified && <p>Verified commit <code>{execution.verified}</code></p>}
    </details>
  </section>;
}
