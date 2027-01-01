import { useCouncilPlan, type Usage, type UsageTotals } from '../../state/CouncilPlan';

const count = (number: number | undefined) => number?.toLocaleString() ?? '—';

function cost(totals: UsageTotals) {
  if (totals.cost === null) return 'Cost unavailable';
  const amount = '$' + totals.cost.toLocaleString('en-US', { maximumFractionDigits: 6, minimumFractionDigits: 2 });
  return (totals.estimated ? '≈ ' : '') + amount + (totals.unknown ? ' known' : '');
}

function EstimateRates({ usage }: { usage: Usage }) {
  const controller = useCouncilPlan();
  const entries = usage.phases.flatMap(phase => phase.entries);
  const models = [...new Set(entries.filter(entry => entry.basis === 'unknown' || entry.basis === 'estimated')
    .map(entry => entry.model).filter((model): model is string => Boolean(model)))];
  if (!controller?.state?.run || !models.length) return null;
  return <details className="border-t border-[#E2E2E2] pt-3">
    <summary className="cursor-pointer font-medium">Estimate costs with model rates</summary>
    <p className="mt-2 text-[#555555]">Enter USD per million tokens. Provider charges take precedence.</p>
    {models.map(model => {
      const calls = entries.filter(entry => entry.model === model);
      const fields = ['input', 'output', ...(calls.some(entry => entry.cached) ? ['cache_read'] : []),
        ...(calls.some(entry => entry.written) ? ['cache_write'] : [])];
      return <form key={model} className="mt-3 space-y-2" onSubmit={event => {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        const rates = Object.fromEntries(fields.map(field => [field, Number(data.get(field))]));
        void controller.act('set-rates', { model, rates });
      }}>
        <h3 className="font-medium">{model}</h3>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {fields.map(field => <label key={field} className="min-w-0 text-xs">
            {field.replace('_', ' ')}
            <input name={field} type="number" min="0" step="any" required
              defaultValue={usage.rates?.[model]?.[field] ?? ''}
              className="mt-1 w-full rounded-md border border-[#DADADA] p-2 text-sm" />
          </label>)}
        </div>
        <button className="rounded-lg border border-[#DADADA] px-3 py-2 font-medium" disabled={controller.busy}>Save rates</button>
      </form>;
    })}
  </details>;
}

export function UsageSummary({ usage }: { usage?: Usage }) {
  if (!usage) return null;
  const partial = usage.unknown > 0 || usage.missingTokens > 0 || usage.missing.length > 0;
  return <details className="rounded-xl border border-[#E2E2E2] bg-white p-4 text-sm">
    <summary className="cursor-pointer font-semibold">
      Usage · {count(usage.input)} in · {count(usage.output)} out · {cost(usage)}
    </summary>
    <div className="mt-3 space-y-3">
      <p className="text-[#555555]">{usage.calls} recorded responses and attempts · {count(usage.cached)} cached input · {count(usage.reasoning)} reasoning tokens</p>
      {partial && <p className="text-[#A00000]">Partial total. {usage.unknown > 0 && usage.unknown + ' unpriced entries. '}
        {usage.missingTokens > 0 && usage.missingTokens + ' entries with missing tokens. '}{usage.missing.join(' · ')}</p>}
      <EstimateRates usage={usage} />
      {usage.phases.map(phase => <details key={phase.phase} className="border-t border-[#E2E2E2] pt-3">
        <summary className="cursor-pointer font-medium">{phase.phase} · {count(phase.input)} in · {count(phase.output)} out · {cost(phase)}</summary>
        <div className="mt-2 space-y-2">
          {phase.tasks.map(task => <div key={task.task} className="flex flex-wrap justify-between gap-2">
            <span>{task.task}</span>
            <span>{count(task.input)} in · {count(task.output)} out · {cost(task)}</span>
          </div>)}
          <details>
            <summary className="cursor-pointer text-[#555555]">Individual calls ({phase.calls})</summary>
          {phase.entries.map((entry, index) => <div key={index} className="flex flex-wrap justify-between gap-2 border-t border-[#F0F0F0] py-2">
            <div>
              <p>{entry.task || entry.domain || phase.phase} {entry.status === 'failed' || entry.status === 'invalid' ? '· ' + entry.status : ''}</p>
              <p className="text-xs text-[#555555]">{entry.model} {entry.session && '· ' + entry.session.slice(0, 12)}</p>
            </div>
            <span>{count(entry.input)} in · {count(entry.output)} out · {entry.cost === null ? 'Unpriced' : '$' + entry.cost.toFixed(6) + ' ' + entry.basis}</span>
          </div>)}
          </details>
        </div>
      </details>)}
    </div>
  </details>;
}
