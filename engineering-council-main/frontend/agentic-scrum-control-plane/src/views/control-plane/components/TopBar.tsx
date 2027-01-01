import { useCouncilPlan } from '../../../state/CouncilPlan';
import React from 'react';
import { motion, AnimatePresence } from 'motion/react';
import { useScrum } from '../context/ScrumContext';
import { Odometer } from './common/Odometer';
import { ShieldAlert, Zap } from 'lucide-react';

export const TopBar: React.FC = () => {
  const {
    autopilot,
    setAutopilot,
    selectedMeet,
    activeTab,
    elapsedSeconds,
    remainingSeconds,
    formatTime,
    setIsSmeModalOpen,
    triggerDebate,
    live,
    projectName,
    sprintLabel
  } = useScrum();

  const delivery = useCouncilPlan()?.state;
  const council = import.meta.env.VITE_DEVOS === 'true';
  const isUrgent = !live && remainingSeconds < 120;

  const stage = live ? sprintLabel : 'Sprint 03';
  const breadcrumbText = 
    activeTab === 'overview' ? `${stage} / ${selectedMeet.title}` :
    activeTab === 'canvas' ? `${stage} / ${delivery?.plan ? 'Task dependencies' : 'Multi-Agent Delegation Graph'}` :
    activeTab === 'meet' ? `${stage} / ${selectedMeet.title}` :
    activeTab === 'execution' ? delivery?.engine === 'agent' ? 'Agent Runtime' : 'Execution and models' :
    activeTab === 'ship' ? 'Ship / Preview and feedback' :
    activeTab === 'artifacts' ? `${stage} / Documents` :
    `${stage} / Sprint & Standup Timeline`;

  return (
    <header className="h-[72px] bg-[#FFFFFF] border-b border-[#E2E2E2] px-6 max-sm:px-2 flex items-center justify-between shrink-0 select-none z-30 relative shadow-[0_1px_2px_rgba(22,22,22,0.03)]">
      {/* Left: Mark & Brand Wordmark */}
      <div className="flex items-center gap-4 min-w-0 sm:min-w-[220px]">
        {/* Geometric diamond with red corner accent */}
        <div className="relative w-5 h-5 flex items-center justify-center">
          <div className="w-4 h-4 bg-[#161616] rotate-45 rounded-[1px] relative shadow-xs">
            <span className="absolute top-0 right-0 w-1.5 h-1.5 bg-[#E60000] rounded-tl-[0.5px]" />
          </div>
        </div>

        <div className="flex items-baseline gap-2.5">
          <span className="font-bold text-[17px] max-sm:text-sm whitespace-nowrap tracking-tight text-[#161616]">
            CONTROL PLANE
          </span>
          <span className="max-sm:hidden text-[10px] font-semibold tracking-wider uppercase px-1.5 py-0.5 bg-[#F5F5F5] text-[#5B5B5B] rounded-[3px] border border-[#E2E2E2]">
            V2 DECK
          </span>
        </div>
      </div>

      {/* Center: Live Breadcrumb with AnimatePresence */}
      <div className="hidden flex-1 items-center justify-center px-4 overflow-hidden md:flex">
        <AnimatePresence mode="wait">
          <motion.div
            key={breadcrumbText}
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.2, ease: [0.16, 1, 0.3, 1] }}
            className="flex items-center gap-2 text-[13px] text-[#5B5B5B] truncate"
          >
            <span className="font-medium text-[#5B5B5B]">{live ? projectName || 'New project' : 'Fintech Clearing SDLC'}</span>
            <span className="text-[#C8C8C8]">/</span>
            <span className="font-semibold text-[#161616] truncate">{breadcrumbText}</span>
          </motion.div>
        </AnimatePresence>
      </div>

      {/* Center-Right & Right Controls */}
      <div className="flex items-center gap-3 min-w-0 justify-end">
        {/* Live Cluster Pill */}
        <div
          className={`flex items-center gap-3 px-3.5 py-1.5 max-sm:px-2 max-sm:gap-1 whitespace-nowrap rounded-full border transition-all duration-300 ${
            isUrgent
              ? 'bg-[#FDECEC] border-[#E60000] shadow-[0_0_24px_rgba(230,0,0,0.35)]'
              : 'bg-[#FFFFFF]/90 backdrop-blur-md border-[#E2E2E2] shadow-[0_0_0_1px_rgba(230,0,0,0.2),0_0_16px_rgba(230,0,0,0.12)]'
          }`}
        >
          {/* Pulsing Red Dot */}
          <div className="relative flex items-center justify-center w-2.5 h-2.5">
            <span className="absolute w-2.5 h-2.5 rounded-full bg-[#E60000] live-pulse" />
            <span className="relative w-2 h-2 rounded-full bg-[#E60000]" />
          </div>

          <span className="text-[10.5px] font-bold tracking-wider text-[#E60000] uppercase">
            {council && selectedMeet.status !== 'live' ? delivery?.planningError ? 'Planning paused' : stage : 'LIVE'}
          </span>

          {!live && <>
          <div className="h-3 w-[1px] bg-[#E2E2E2]" />

          {/* Elapsed Time */}
          <div className="flex items-center gap-1.5 text-[12px] mono text-[#161616]">
            <span className="text-[10px] text-[#5B5B5B] uppercase font-sans font-medium">Elapsed</span>
            <Odometer value={formatTime(elapsedSeconds)} className="font-semibold" />
          </div>

          <div className="h-3 w-[1px] bg-[#E2E2E2]" />

          {/* Time Remaining */}
          <div className={`flex items-center gap-1.5 text-[12px] mono ${isUrgent ? 'text-[#E60000] font-bold' : 'text-[#5B5B5B]'}`}>
            <span className="text-[10px] uppercase font-sans font-medium">Left</span>
            <Odometer value={formatTime(remainingSeconds)} className="font-semibold" />
          </div>
          </>}
        </div>

        {(!council || selectedMeet.status === "live" || delivery?.agentRun?.status === "running") && <>
        {/* Business SME Directive Button */}
        <button
          onClick={() => setIsSmeModalOpen(true)}
          className="flex items-center gap-1.5 px-3 py-1.5 text-[12px] font-semibold bg-[#F5F5F5] hover:bg-[#EDEDED] text-[#161616] border border-[#E2E2E2] rounded-[8px] transition-colors cursor-pointer active:scale-[0.98]"
          title="Intervene as Business SME to enforce compliance constraints"
        >
          <ShieldAlert className="w-3.5 h-3.5 text-[#161616]" />
          <span>SME Override</span>
        </button>

        {/* Quick Challenge Button */}
        <button
          onClick={triggerDebate}
          className="flex items-center gap-1.5 px-3 py-1.5 text-[12px] font-semibold bg-[#F5F5F5] hover:bg-[#EDEDED] text-[#161616] border border-[#E2E2E2] rounded-[8px] transition-colors cursor-pointer active:scale-[0.98]"
          title="Inject an architectural challenge into the active meet"
        >
          <Zap className="w-3.5 h-3.5 text-[#E60000]" />
          <span>Inject Debate</span>
        </button>

        </>}
        {/* Autopilot / Manual Segmented Toggle (a demo setting: a real team always runs on its own and asks you when it needs you) */}
        {!live && <div className="relative flex items-center bg-[#F5F5F5] p-1 rounded-full border border-[#E2E2E2]">
          <button
            onClick={() => setAutopilot(true)}
            className={`relative z-10 px-3 py-1 text-[11px] font-semibold tracking-wider uppercase transition-colors cursor-pointer ${
              autopilot ? 'text-[#FFFFFF]' : 'text-[#5B5B5B] hover:text-[#161616]'
            }`}
          >
            AUTOPILOT
          </button>
          <button
            onClick={() => setAutopilot(false)}
            className={`relative z-10 px-3 py-1 text-[11px] font-semibold tracking-wider uppercase transition-colors cursor-pointer ${
              !autopilot ? 'text-[#FFFFFF]' : 'text-[#5B5B5B] hover:text-[#161616]'
            }`}
          >
            MANUAL
          </button>

          {/* Sliding Pill Thumb */}
          <motion.div
            layout
            transition={{ type: 'spring', stiffness: 520, damping: 30, mass: 0.7 }}
            className={`absolute top-1 bottom-1 rounded-full ${
              autopilot ? 'left-1 w-[82px] bg-[#161616]' : 'left-[86px] w-[70px] bg-[#5B5B5B]'
            }`}
          />
        </div>}
      </div>
    </header>
  );
};
