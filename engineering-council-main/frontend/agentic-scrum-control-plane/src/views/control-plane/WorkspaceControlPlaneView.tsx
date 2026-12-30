import { useWorkspace } from '../../state/WorkspaceProvider';
import { useMeetingTranscript } from '../GenUIView/useMeetingTranscript';
import { deliveryPhase, useCouncilPlan } from '../../state/CouncilPlan';
import ControlPlaneView from './ControlPlaneView';

/**
 * Control Plane view bound to the shared workspace. This is the only place
 * that injects store state into the view; the view itself stays props-driven.
 */
export function WorkspaceControlPlaneView() {
  const { executeCommand, live, repository } = useWorkspace();
  const { snapshot, archived } = useMeetingTranscript();
  const phaseId = deliveryPhase(useCouncilPlan()?.state) ?? (archived ? 'prd' : snapshot.phaseId);
  const workspace = { ...snapshot, phaseId };
  return (
    <div className="deck-shell">
      <ControlPlaneView workspaceSnapshot={workspace} executeCommand={executeCommand} live={live} memoryApi={repository.memory} />
    </div>
  );
}
