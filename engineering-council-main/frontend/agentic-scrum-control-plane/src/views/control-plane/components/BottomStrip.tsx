import { useCouncilPlan } from '../../../state/CouncilPlan';
import React from 'react';
import { useScrum } from '../context/ScrumContext';
import { Play, Pause, SkipForward, CheckCircle2, AlertCircle, FileText, Activity } from 'lucide-react';
import { Odometer } from './common/Odometer';

export const BottomStrip: React.FC = () => {
  const {
    selectedSprint,
    artifacts,
    setActiveTab,
    setSelectedArtifactId,
    isSimulating,
    toggleSimulation,
    stepSimulation,
    live,
    messages,
    totalPRs,
    activeAgentsCount
  } = useScrum();

  const state = useCouncilPlan()?.state;
  const progress = state?.plan ? Math.round(100 * Object.keys(state.execution?.completed ?? {}).length / state.plan.work.tasks.length) : selectedSprint.progress;
  const council = import.meta.env.VITE_DEVOS === 'true';
  return (
    <footer className="h-[40px] bg-[#FFFFFF] border-t border-[#E2E2E2] px-4 flex items-center justify-between shrink-0 select-none z-20 text-[11px] text-[#5B5B5B]">
      {/* Left: Phase Progress */}
      <div className="flex items-center gap-3 min-w-[340px] max-md:min-w-0">
        <div className="flex items-center gap-2">
          <span className="font-semibold text-[#161616] truncate max-w-[200px]">
            {state?.plan ? 'OpenCode' : selectedSprint.phase}
          </span>
          <span className="mono font-semibold text-[#161616]">
            {progress}%
          </span>
        </div>

        {/* Subtle Progress Bar */}
        <div className="w-24 h-1.5 bg-[#F5F5F5] rounded-full overflow-hidden border border-[#E2E2E2]">
          <div
            className="h-full bg-[#161616] rounded-full transition-all duration-300"
            style={{ width: `${progress}%` }}
          />
        </div>
      </div>

      {/* Center: Live Artifact Tray */}
      <div className="hidden lg:flex items-center gap-3">
        <span className="text-[10px] uppercase font-bold text-[#5B5B5B]/80 tracking-wider">
          ARTIFACT TRAY:
        </span>

        {council ? <a href="#documents" className="font-medium underline">Documents</a> : (live ? artifacts.filter(a => ['art-prd', 'art-tech', 'art-design'].includes(a.id)) : artifacts).map(art => {
          const isApproved = art.status === 'approved';

  return (
            <button
              key={art.id}
              onClick={() => {
                setSelectedArtifactId(art.id);
                setActiveTab('artifacts');
              }}
              className="flex items-center gap-1.5 px-2 py-0.5 rounded-[4px] bg-[#F5F5F5] hover:bg-[#EDEDED] border border-[#E2E2E2] transition-colors cursor-pointer text-[#161616]"
            >
              <FileText className="w-3 h-3 text-[#5B5B5B]" />
              <span className="font-mono font-medium text-[10.5px]">{art.filename}</span>
              <span className="text-[9.5px] mono text-[#5B5B5B]">({art.currentVersion})</span>
              {isApproved ? (
                <CheckCircle2 className="w-3 h-3 text-[#161616]" />
              ) : (
                <span className="text-[9px] font-bold text-[#B60000] bg-[#FFF0F0] px-1 rounded-xs">
                  {art.acceptedCount}/{art.totalRequired}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {council && <a href="#documents" className="lg:hidden font-medium underline">Documents</a>}
      {/* Right: Simulation Controls & Telemetry */}
      <div className="flex items-center gap-4">
        {/* Real-time telemetry */}
        {live ? (
          <div className="hidden md:flex items-center gap-3 text-[10.5px] mono">
            <span>{messages.length} messages</span>
            <span className="text-[#C8C8C8]">·</span>
            <span>{state?.plan ? Object.keys(state.execution?.completed ?? {}).length + ' tasks passed' : totalPRs + ' features merged'}</span>
            <span className="text-[#C8C8C8]">·</span>
            <span>{activeAgentsCount} working</span>
          </div>
        ) : <div className="hidden md:flex items-center gap-3 text-[10.5px] mono">
          <span className="text-[#161616] flex items-center gap-1 font-semibold">
            <span className="w-1.5 h-1.5 rounded-full bg-[#161616]" />
            FINMA Compliant
          </span>
          <span className="text-[#C8C8C8]">·</span>
          <span>14ms Latency</span>
          <span className="text-[#C8C8C8]">·</span>
          <span>4.2k tok/s</span>
        </div>}

        <div className="h-3 w-[1px] bg-[#E2E2E2]" />

        {/* Play/Pause & Step Controls (the demo loop; a real team runs on its own) */}
        {!live && <div className="flex items-center gap-1 bg-[#F5F5F5] p-0.5 rounded-[6px] border border-[#E2E2E2]">
          <button
            onClick={toggleSimulation}
            className="p-1 hover:bg-[#EDEDED] rounded-[4px] text-[#161616] cursor-pointer transition-colors"
            title={isSimulating ? 'Pause Automated Loop' : 'Resume Automated Loop'}
          >
            {isSimulating ? <Pause className="w-3 h-3" /> : <Play className="w-3 h-3 text-[#161616]" />}
          </button>
          <button
            onClick={stepSimulation}
            className="p-1 hover:bg-[#EDEDED] rounded-[4px] text-[#161616] cursor-pointer transition-colors"
            title="Step next agent message & pulse"
          >
            <SkipForward className="w-3 h-3" />
          </button>
        </div>}
      </div>
    </footer>
  );
};
