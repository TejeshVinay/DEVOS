import { useMemo } from 'react';
import type { WorkspaceAgent, WorkspaceEdge } from '../../domain/types';
import type { State } from '../../state/CouncilPlan';
import { useWorkspace } from '../../state/WorkspaceProvider';
import { useMeetingTranscript } from '../GenUIView/useMeetingTranscript';
import { deliveryPhase, useCouncilPlan } from '../../state/CouncilPlan';
import ControlPlaneView from './ControlPlaneView';

function openCodeRoster(state: State) {
  const tasks = state.plan!.work.tasks;
  const execution = state.execution;
  const domains = [...new Set(tasks.map(task => task.domain)), 'Integration'];
  const agents: WorkspaceAgent[] = domains.map(domain => {
    const session = execution?.workers[domain];
    const assigned = tasks.filter(task => task.domain === domain);
    const queue = execution?.queue[domain];
    const status = session?.status ?? queue?.status ?? (domain === 'Integration' ? 'waiting' : 'planned');
    const active = ['running', 'checking', 'resolving conflicts'].includes(status);
    return {
      id: 'worker:' + domain, name: domain, role: domain === 'Integration' ? 'Integration and testing' : 'OpenCode worker session',
      status: active ? 'active' : status === 'done' ? 'complete' : status === 'stopped' ? 'blocked' : 'idle',
      activeTask: queue?.task ?? session?.task ?? (domain === 'Integration' ? 'Merge and verify' : assigned[0]?.id),
      activeBranch: status, terminal: session?.messages ?? [],
    };
  });
  const edges: WorkspaceEdge[] = [];
  const connect = (source: string, target: string) => {
    const id = source + ':' + target;
    if (source !== target && !edges.some(edge => edge.id === id)) {
      edges.push({ id, source: 'worker:' + source, target: 'worker:' + target, latencyMs: 0,
        isActive: agents.find(agent => agent.name === target)?.status === 'active' });
    }
  };
  for (const task of tasks) {
    for (const dependency of task.depends) {
      const parent = tasks.find(item => item.id === dependency);
      if (parent) connect(parent.domain, task.domain);
    }
    connect(task.domain, 'Integration');
  }
  return { agents, edges, skills: [] };
}

/**
 * Control Plane view bound to the shared workspace. This is the only place
 * that injects store state into the view; the view itself stays props-driven.
 */
export function WorkspaceControlPlaneView() {
  const { executeCommand, live, repository } = useWorkspace();
  const { snapshot, archived } = useMeetingTranscript();
  const state = useCouncilPlan()?.state;
  const phaseId = deliveryPhase(state) ?? (archived ? 'prd' : snapshot.phaseId);
  const workspace = useMemo(() => ({
    ...snapshot, phaseId,
    ...(state?.plan && state.engine !== 'agent' ? openCodeRoster(state) : {}),
    ...(state?.agentRun && snapshot.phaseId === 'review' && !state.agentRun.verified ? { phaseId: 'review' as const } : {}),
  }), [snapshot, phaseId, state]);
  return (
    <div className="deck-shell">
      <ControlPlaneView workspaceSnapshot={workspace} executeCommand={executeCommand} live={live} memoryApi={repository.memory} />
    </div>
  );
}
