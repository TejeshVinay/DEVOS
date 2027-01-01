import React from 'react';
import { motion, AnimatePresence } from 'motion/react';
import { ScrumProvider, useScrum } from './context/ScrumContext';
import CouncilWorkspace from '../../components/council/CouncilWorkspace';
import { TopBar } from './components/TopBar';
import { TabRail } from './components/TabRail';
import { LeftRail } from './components/LeftRail';
import { RightInspector } from './components/RightInspector';
import { BottomStrip } from './components/BottomStrip';
import { OverviewTab } from './components/tabs/OverviewTab';
import { CanvasTab } from './components/tabs/CanvasTab';
import { MeetTab } from './components/tabs/MeetTab';
import { ArtifactsTab } from './components/tabs/ArtifactsTab';
import { TimelineTab } from './components/tabs/TimelineTab';
import { MemoryTab } from './components/tabs/MemoryTab';
import type { MemoryApi } from '../../domain/memory';
import { SmeInterventionModal } from './components/modals/SmeInterventionModal';
import type { WorkspaceSnapshot } from '../../domain/types';
import type { CommandResult, WorkspaceCommand } from '../../domain/commands';

const MainLayout: React.FC = () => {
  const { activeTab, setActiveTab, mobilePanel, setMobilePanel } = useScrum();
  const council = import.meta.env.VITE_DEVOS === 'true';
  const workspace = council && (activeTab === 'execution' || activeTab === 'artifacts' || activeTab === 'ship');
  React.useEffect(() => {
    if (!council) return;
    const navigate = () => {
      if (window.location.hash === '#ship') setActiveTab('ship');
      if (window.location.hash === '#canvas') setActiveTab('canvas');
      if (window.location.hash === '#documents') setActiveTab('artifacts');
      if (['#execution', '#opencode'].includes(window.location.hash)) setActiveTab('execution');
      if (['#overview', '#control-plane'].includes(window.location.hash)) setActiveTab('overview');
    };
    navigate();
    window.addEventListener('hashchange', navigate);
    return () => window.removeEventListener('hashchange', navigate);
  }, [council, setActiveTab]);

  return (
    <div className="flex flex-col h-screen w-screen bg-[#FFFFFF] text-[#161616] overflow-hidden select-none">
      {/* 1. Persistent Top Bar (72px) */}
      <TopBar />

      {/* 2. Middle Surface: [ TabRail (64px) | LeftRail (232px) | Center Stage | RightInspector (320px) ] */}
      <div className="flex flex-1 overflow-hidden relative max-[1100px]:flex-col">
        {/* Tab Rail (64px) */}
        <TabRail />

        {/* Left Agent Roster Rail (232px) */}
        {council && <div className="flex gap-2 border-b border-[#E2E2E2] px-3 py-2 min-[1101px]:hidden">
          <button className="text-sm font-medium" onClick={() => setMobilePanel('roster')}>Roster</button>
          <button className="text-sm font-medium" onClick={() => setMobilePanel('inspector')}>Inspector</button>
        </div>}
        {mobilePanel && <button className="absolute inset-0 z-30 bg-black/20 min-[1101px]:hidden" aria-label="Close panel" onClick={() => setMobilePanel(null)} />}
        <LeftRail />

        {/* Center Stage: Swappable Tab Views with Morph & Ease */}
        <main className="flex-1 min-w-0 flex flex-col overflow-hidden relative bg-[#FFFFFF]">
          <AnimatePresence mode="wait" initial={false}>
            <motion.div
              key={activeTab}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
              className="flex-1 flex flex-col overflow-hidden"
            >
              {workspace && <div className="min-h-0 flex-1 overflow-y-auto select-text">
                <CouncilWorkspace documents={activeTab === 'artifacts'} stage={activeTab === 'ship' ? 'ship' : undefined} />
              </div>}
              {activeTab === 'overview' && <OverviewTab />}
              {activeTab === 'canvas' && <CanvasTab />}
              {activeTab === 'meet' && <MeetTab />}
              {!council && activeTab === 'artifacts' && <ArtifactsTab />}
              {activeTab === 'timeline' && <TimelineTab />}
              {activeTab === 'memory' && <MemoryTab />}
            </motion.div>
          </AnimatePresence>
        </main>

        {/* Right Inspector Panel (320px) */}
        {activeTab !== 'memory' && <RightInspector />}
      </div>

      {/* 3. Persistent Bottom Strip (40px) */}
      <BottomStrip />

      {/* Business SME Directive Dialog */}
      <SmeInterventionModal />
    </div>
  );
};

export default function ControlPlaneView({ workspaceSnapshot, executeCommand, live = false, memoryApi }: { workspaceSnapshot?: WorkspaceSnapshot; executeCommand?: (command: WorkspaceCommand) => Promise<CommandResult>; live?: boolean; memoryApi?: MemoryApi }) {
  return (
    <ScrumProvider sharedWorkspace={workspaceSnapshot} sharedExecuteCommand={executeCommand} live={live} memoryApi={memoryApi}>
      <MainLayout />
    </ScrumProvider>
  );
}
