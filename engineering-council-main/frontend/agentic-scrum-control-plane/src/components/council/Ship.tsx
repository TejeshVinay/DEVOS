import { useState } from 'react';
import { UsageSummary } from './UsageSummary';
import { useCouncilPlan } from '../../state/CouncilPlan';

const button = 'rounded-lg bg-[#C50000] px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-40';
const field = 'w-full rounded-lg border border-[#DADADA] bg-white p-3 text-sm';
const panel = 'space-y-3 rounded-xl border border-[#E2E2E2] bg-white p-5';

export function Ship() {
  const { state, busy, act, error, feedback, setFeedback } = useCouncilPlan()!;
  const [remote, setRemote] = useState<string>();
  const [confirm, setConfirm] = useState(false);
  const execution = state?.execution;
  const agent = state?.agentRun;
  const [commands, setCommands] = useState(() => agent?.services?.map(service =>
    JSON.stringify([service.name, service.port, ...service.command])).join('\n') ?? '');
  const [serviceError, setServiceError] = useState('');
  const runAgentPreview = () => {
    try {
      const services = commands.trim().split('\n').map(line => {
        const [name, port, ...command] = JSON.parse(line);
        return { name, port, command };
      });
      setServiceError('');
      void act('agent-preview', { identity: commit, services });
    } catch {
      setServiceError('Enter one JSON array for each service.');
    }
  };
  const commit = execution?.verified ?? state?.agentRun?.verified;
  const acceptance = state?.acceptance;
  const target = (remote ?? acceptance?.remote ?? '').trim();
  const links = execution?.links?.length ? execution.links : execution?.preview ? [{ name: 'Application', url: execution.preview }] : agent?.links ?? [];
  if (!commit) return <p className="p-6">Complete integration and testing to open Ship.</p>;
  return <section className="mx-auto max-w-[760px] space-y-4 px-4 py-6 text-sm [overflow-wrap:anywhere]">
    <h1 className="text-xl font-semibold">Ship</h1>
    <UsageSummary usage={state?.usage} />
    {error && <p role="alert" className="rounded-lg bg-red-50 p-3 text-red-800">{error}</p>}
    <section className={panel}>
      <h2 className="font-semibold">Verified build</h2>
      <code className="block text-xs">{commit}</code>
      {agent && !links.length && <div className="space-y-2">
        <label htmlFor="services">Local preview commands</label>
        <p className="text-xs text-[#555555]">Enter one JSON array per HTTP service in startup order, with a name, port and command arguments.</p>
        <textarea className={field} id="services" rows={3} value={commands} onChange={event => setCommands(event.target.value)}
          placeholder={'["Application", 3000, "npm", "run", "start"]'} />
        <button className={button} disabled={busy || agent.previewStarting || !commands.trim()} onClick={runAgentPreview}>
          {agent.previewStarting ? 'Starting preview…' : 'Approve commands and start preview'}
        </button>
        {(serviceError || agent.previewError) && <p role="alert">{serviceError || agent.previewError}</p>}
      </div>}
      {(execution || links.length > 0) && <div className="flex flex-wrap items-center gap-3">
        {links.map(link => <a key={link.url} href={link.url} target="_blank" rel="noreferrer" className={button}>
          Open {link.name} ↗
        </a>)}
        <button className="font-medium underline" disabled={busy || execution?.status === 'starting'} onClick={() => act(agent ? 'stop-agent-preview' : links.length ? 'stop-preview' : 'start-preview')}>
          {execution?.status === 'starting' ? 'Starting preview…' : links.length ? 'Stop preview' : 'Start preview'}
        </button>
      </div>}
      {execution?.previewError && <p role="alert">{execution.previewError}</p>}
      {execution && <details>
        <summary className="cursor-pointer font-medium">Integration and testing</summary>
        <div className="mt-2 space-y-2">
          {Object.entries(execution.completed).map(([task, sha]) => <div key={task}>
            <strong>{task}</strong> <code className="text-xs">{sha}</code>
          </div>)}
          {execution.workers.Integration?.checks.map((check, index) => <details key={index}>
            <summary className="cursor-pointer">{check.exit === 0 ? 'Passed' : 'Failed'} · {check.argv.join(' ')}</summary>
            <pre className="max-h-48 overflow-auto whitespace-pre-wrap text-xs">{check.output}</pre>
          </details>)}
        </div>
      </details>}
    </section>
    {!acceptance ? <section className={panel}>
      <h2 className="font-semibold">Review the project</h2>
      <label htmlFor="feedback">What should the team change?</label>
      <textarea id="feedback" className={field} rows={4} maxLength={4000} value={feedback}
        onChange={event => setFeedback(event.target.value)} placeholder="Describe the issue or improvement for the next sprint" />
      <div className="flex flex-wrap gap-3">
        <button className={button} disabled={busy || !feedback.trim()}
          onClick={async () => {
            if (await act('feedback', { identity: commit, feedback })) window.location.hash = 'genui';
          }}>Send feedback and start meeting</button>
        <button className="rounded-lg border border-[#DADADA] px-4 py-2.5 font-semibold" disabled={busy}
          onClick={() => act('accept', { identity: commit })}>Accept project</button>
      </div>
    </section> : <section className={panel}>
      <h2 className="font-semibold">{acceptance.published ? 'Published' : 'Project accepted'}</h2>
      <p>Branch <code>{acceptance.branch}</code></p>
      {acceptance.commits?.length ? <details>
        <summary className="cursor-pointer">{acceptance.commits.length} commits</summary>
        <ul className="mt-2 space-y-2 text-xs">{acceptance.commits.map(item => <li key={item}>{item}</li>)}</ul>
      </details> : null}
      {acceptance.published ? <p>{acceptance.remote}</p> : <>
        <label htmlFor="remote">Repository URL</label>
        <input id="remote" className={field} value={target} placeholder="https://github.com/owner/repository.git"
          onChange={event => { setRemote(event.target.value); setConfirm(false); }} />
        {confirm ? <div className="space-y-3">
          <p>Push {commit} to {target} on {acceptance.branch}?</p>
          <button className={button} disabled={busy} onClick={() => act('publish', { identity: commit, remote: target, branch: acceptance.branch })}>Approve and push</button>
          <button className="ml-4 underline" onClick={() => setConfirm(false)}>Cancel</button>
        </div> : <button className={button} disabled={busy || !target} onClick={() => setConfirm(true)}>Review push</button>}
      </>}
    </section>}
  </section>;
}
