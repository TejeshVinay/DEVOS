import React, { useState, useRef, useEffect } from 'react';
import { useCouncilPlan } from '../../../../state/CouncilPlan';
import { motion, AnimatePresence } from 'motion/react';
import { useScrum } from '../../context/ScrumContext';
import { Agent, DelegationEdge } from '../../types';
import { 
  ZoomIn, 
  ZoomOut, 
  Maximize2, 
  RotateCcw, 
  Layers, 
  Sparkles, 
  ShieldCheck, 
  FileText,
  Activity,
  Cpu
} from 'lucide-react';

interface NodeLayout {
  id: string;
  x: number;
  y: number;
  type: 'agent' | 'sme' | 'artifact';
  label: string;
  roleTitle?: string;
  agentRef?: Agent;
  artifactRef?: { name: string; version: string; status: string };
}

interface DelegationCanvasProps {
  isMini?: boolean;
  onExpand?: () => void;
}

export const DelegationCanvas: React.FC<DelegationCanvasProps> = ({ isMini = false, onExpand }) => {
  const { agents, edges, selectedAgent, setSelectedAgent, artifacts, live } = useScrum();
  const state = useCouncilPlan()?.state;
  const workers = agents.some(agent => agent.id.startsWith('worker:'));
  const viewport = useRef<HTMLDivElement>(null);
  const [compact, setCompact] = useState(false);
  useEffect(() => {
    const element = viewport.current;
    if (!element || typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(() => setCompact(element.clientWidth < 540 && !isMini));
    observer.observe(element);
    return () => observer.disconnect();
  }, [isMini]);
  const [zoom, setZoom] = useState<number>(isMini ? 0.78 : 1);
  const [pan, setPan] = useState<{ x: number; y: number }>({ x: isMini ? -20 : 40, y: isMini ? -10 : 30 });
  const [isDragging, setIsDragging] = useState(false);
  const dragStartRef = useRef<{ x: number; y: number }>({ x: 0, y: 0 });

  // Node position map (hierarchical layout matching fintech command architecture)
  const demoNodes: NodeLayout[] = [
    // Top Row: Scrum Master & SME
    { id: 'agent-sm', x: 380, y: 50, type: 'agent', label: 'ScrumMaster', roleTitle: 'Sprint Arbiter', agentRef: agents.find(a => a.id === 'agent-sm') },
    { id: 'sme-01', x: 680, y: 50, type: 'sme', label: 'Business SME', roleTitle: 'FINMA Compliance' },

    // Middle Row: Backend Lead, DB Lead, Frontend Lead
    { id: 'agent-03', x: 200, y: 220, type: 'agent', label: 'Agent-03', roleTitle: 'Backend Lead · Raft', agentRef: agents.find(a => a.id === 'agent-03') },
    { id: 'agent-05', x: 440, y: 220, type: 'agent', label: 'Agent-05', roleTitle: 'Database · Partitioning', agentRef: agents.find(a => a.id === 'agent-05') },
    { id: 'agent-01', x: 680, y: 220, type: 'agent', label: 'Agent-01', roleTitle: 'Frontend Principal', agentRef: agents.find(a => a.id === 'agent-01') },

    // Third Row: Streaming, QA/Chaos, Telemetry
    { id: 'agent-04', x: 120, y: 390, type: 'agent', label: 'Agent-04', roleTitle: 'Stream Infra · Kafka', agentRef: agents.find(a => a.id === 'agent-04') },
    { id: 'agent-06', x: 340, y: 390, type: 'agent', label: 'Agent-06', roleTitle: 'QA · Chaos & Splits', agentRef: agents.find(a => a.id === 'agent-06') },
    { id: 'agent-02', x: 680, y: 390, type: 'agent', label: 'Agent-02', roleTitle: 'Real-time WebSocket', agentRef: agents.find(a => a.id === 'agent-02') },

    // Bottom Row: Target Artifacts
    { id: 'art-01', x: 260, y: 540, type: 'artifact', label: 'PRD.md', artifactRef: { name: 'PRD.md', version: 'v2.3', status: 'Approved (6/6)' } },
    { id: 'art-02', x: 500, y: 540, type: 'artifact', label: 'architecture.md', artifactRef: { name: 'architecture.md', version: 'v1.4', status: 'Review (5/6)' } }
  ];

  // A real team: the Scrum Master and you on top, the developers the meeting assembled below, the three documents at the bottom.
  const developers = agents.filter(agent => agent.id !== 'agent-sm' && agent.id !== 'sme-01');
  const developerRows = Math.max(1, Math.ceil(developers.length / 3));
  const documents = artifacts.filter(artifact => ['art-prd', 'art-tech', 'art-design'].includes(artifact.id));
  const liveNodes: NodeLayout[] = [
    { id: 'agent-sm', x: 320, y: 50, type: 'agent', label: 'Scrum Master', roleTitle: 'Runs the sprints', agentRef: agents.find(a => a.id === 'agent-sm') },
    { id: 'sme-01', x: 620, y: 50, type: 'sme', label: 'You', roleTitle: 'Business SME' },
    ...developers.map((agent, index) => ({
      id: agent.id, x: 200 + (index % 3) * 240, y: 220 + Math.floor(index / 3) * 170, type: 'agent' as const, label: agent.name, roleTitle: agent.roleTitle, agentRef: agent,
    })),
    ...documents.map((doc, index) => ({
      id: doc.id, x: 200 + index * 240, y: 220 + developerRows * 170 + 20, type: 'artifact' as const, label: doc.filename,
      artifactRef: { name: doc.filename, version: doc.currentVersion, status: doc.status === 'approved' ? 'Accepted' : 'Waiting for you' },
    })),
  ];
  const tasks = state?.plan?.work.tasks ?? [];
  const dependencies = new Map<string, string[]>();
  const last = new Map<string, string>();
  const columns = new Map<string, number>();
  for (const task of tasks) {
    const previous = last.get(task.domain);
    dependencies.set(task.id, [...new Set([...task.depends, ...(previous ? [previous] : [])])]);
    last.set(task.domain, task.id);
  }
  function column(id: string): number {
    if (!columns.has(id)) columns.set(id, Math.max(0, ...dependencies.get(id)!.map(dep => column(dep) + 1)));
    return columns.get(id)!;
  }
  const workerNodes: NodeLayout[] = [];
  const taskEdges: DelegationEdge[] = [];
  if (workers) {
    const ordered = [...tasks].sort((a, b) => column(a.id) - column(b.id));
    const ancestors = new Map<string, Set<string>>();
    function upstream(id: string): Set<string> {
      const known = ancestors.get(id);
      if (known) return known;
      const direct = dependencies.get(id) ?? [];
      const all = new Set(direct.flatMap(parent => [parent, ...upstream(parent)]));
      ancestors.set(id, all);
      return all;
    }
    for (const task of ordered) {
      const agent = agents.find(item => item.name === task.domain);
      if (!agent) continue;
      const passed = state?.execution?.completed[task.id];
      const status = passed ? 'Passed' : !state?.execution ? 'Planned' : agent.activeTask === task.id ? agent.activeBranch : 'Queued';
      workerNodes.push({
        id: task.id, type: 'agent', label: task.id, roleTitle: task.domain + ' · OpenCode worker',
        x: compact ? 36 : column(task.id) * 212, y: compact ? ordered.indexOf(task) * 108 : agents.indexOf(agent) * 145,
        agentRef: { ...agent, activeTask: status ?? 'Planned' },
      });
      const parents = dependencies.get(task.id)!;
      for (const dep of parents) {
        if (parents.some(parent => upstream(parent).has(dep))) continue;
        taskEdges.push({ id: dep + ':' + task.id, source: dep, target: task.id, latencyMs: 0,
          isActive: !passed && agent.activeTask === task.id && agent.status === 'orchestrating' });
      }
    }
    const integration = agents.find(agent => agent.name === 'Integration');
    if (integration) {
      workerNodes.push({ id: ':integration', type: 'agent', label: 'Integration and testing',
        roleTitle: 'OpenCode worker session', agentRef: integration,
        x: compact ? 36 : (Math.max(...columns.values()) + 1) * 212, y: compact ? tasks.length * 108 : (last.size - 1) * 72 });
      for (const source of last.values()) {
        if ([...last.values()].some(parent => upstream(parent).has(source))) continue;
        taskEdges.push({ id: source + ':integration', source, target: ':integration', latencyMs: 0,
          isActive: integration.status === 'orchestrating' });
      }
    }
  }
  const nodes = workers ? workerNodes : live ? liveNodes : demoNodes;
  const width = Math.max(1, ...nodes.map(node => node.x + (workers && compact ? 260 : 185)));
  const height = Math.max(1, ...nodes.map(node => node.y + 95));
  useEffect(() => {
    const element = viewport.current;
    if (!element || !live) return;
    const fit = () => {
      const scale = workers && compact ? Math.min(1, (element.clientWidth - 32) / width)
        : Math.max(0.2, Math.min(1, (element.clientWidth - 32) / width, (element.clientHeight - 64) / height));
      setZoom(scale);
      setPan({ x: Math.max(12, (element.clientWidth - width * scale) / 2), y: Math.max(12, (element.clientHeight - height * scale) / 2) });
    };
    fit();
    if (typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(fit);
    observer.observe(element);
    return () => observer.disconnect();
  }, [live, width, height, compact, workers]);

  // Artifact edges
  const demoArtifactEdges: DelegationEdge[] = [
    { id: 'e-sm-art1', source: 'agent-sm', target: 'art-01', label: 'Signoff', isActive: true, latencyMs: 2 },
    { id: 'e-05-art2', source: 'agent-05', target: 'art-02', label: 'DDL Update', isActive: true, latencyMs: 5 },
    { id: 'e-03-art2', source: 'agent-03', target: 'art-02', label: 'Raft Spec', isActive: true, latencyMs: 4 }
  ];

  const allEdges = workers ? taskEdges : live ? edges : [...edges, ...demoArtifactEdges];

  // Selected neighbors calculation for Focus Mode (§5.2)
  const connectedNodeIds = new Set<string>();
  if (selectedAgent) {
    connectedNodeIds.add(selectedAgent.id);
    allEdges.forEach(e => {
      if (e.source === selectedAgent.id) connectedNodeIds.add(e.target);
      if (e.target === selectedAgent.id) connectedNodeIds.add(e.source);
    });
  }

  // Mouse pan handlers
  const handleMouseDown = (e: React.MouseEvent) => {
    if (isMini) return;
    setIsDragging(true);
    dragStartRef.current = { x: e.clientX - pan.x, y: e.clientY - pan.y };
  };

  const handleMouseMove = (e: React.MouseEvent) => {
    if (!isDragging || isMini) return;
    setPan({
      x: e.clientX - dragStartRef.current.x,
      y: e.clientY - dragStartRef.current.y
    });
  };

  const handleMouseUp = () => setIsDragging(false);

  return (
    <div
      ref={viewport}
      onMouseDown={handleMouseDown}
      onMouseMove={handleMouseMove}
      onMouseUp={handleMouseUp}
      onMouseLeave={handleMouseUp}
      className={`w-full h-full relative select-none bg-[#FFFFFF] ${workers && compact ? 'overflow-auto' : 'overflow-hidden'} ${
        isMini ? 'cursor-pointer' : isDragging ? 'cursor-grabbing' : 'cursor-grab'
      }`}
      onClick={isMini ? onExpand : undefined}
    >
      {workers && compact && <div style={{ height: height * zoom + 80 }} />}
      {/* Background Dot Grid + Radial Vignette */}
      <div 
        className="absolute inset-0 pointer-events-none"
        style={{
          backgroundImage: 'radial-gradient(#161616 1px, transparent 1px)',
          backgroundSize: '24px 24px',
          opacity: 0.08
        }}
      />
      <div 
        className="absolute inset-0 pointer-events-none"
        style={{
          background: 'radial-gradient(ellipse at center, transparent 40%, rgba(22,22,22,0.04) 100%)'
        }}
      />

      {/* SVG Edges Layer */}
      <svg
        className="absolute inset-0 w-full h-full overflow-visible pointer-events-none z-0"
        style={{
          transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
          transformOrigin: '0 0'
        }}
      >
        <defs>
          {/* Animated gradient for active edge transmission (§7.3) */}
          <linearGradient id="edge-active-gradient" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#161616" />
            <stop offset="50%" stopColor="#E60000" />
            <stop offset="100%" stopColor="#161616" />
          </linearGradient>

          <filter id="glow-edge" x="-20%" y="-20%" width="140%" height="140%">
            <feGaussianBlur stdDeviation="3" result="blur" />
            <feComposite in="SourceGraphic" in2="blur" operator="over" />
          </filter>
        </defs>

        {allEdges.map(edge => {
          const sourceNode = nodes.find(n => n.id === edge.source);
          const targetNode = nodes.find(n => n.id === edge.target);
          if (!sourceNode || !targetNode) return null;

          // Node center offsets (cards are ~170w x ~75h)
          const sx = sourceNode.x + 85;
          const sy = sourceNode.y + 40;
          const tx = targetNode.x + 85;
          const ty = targetNode.y + 35;

          // Smooth bezier curve
          const dx = tx - sx;
          const dy = ty - sy;
          const cx1 = sx + dx * 0.1;
          const cy1 = sy + dy * 0.6;
          const cx2 = sx + dx * 0.8;
          const cy2 = sy + dy * 0.4;
          const pathD = workers && compact
            ? `M ${sourceNode.x} ${sy} H 12 V ${ty} H ${targetNode.x}`
            : `M ${sx} ${sy} C ${cx1} ${cy1}, ${cx2} ${cy2}, ${tx} ${ty}`;

          const isEdgeSelected = selectedAgent && (edge.source === selectedAgent.id || edge.target === selectedAgent.id);
          const isDimmed = !workers && selectedAgent && !isEdgeSelected;

          return (
            <g key={edge.id} opacity={isDimmed ? 0.25 : 1} className="transition-opacity duration-300">
              {/* Resting Edge Path */}
              <path
                d={pathD}
                fill="none"
                stroke={workers ? '#666666' : edge.isActive ? '#C8C8C8' : '#E2E2E2'}
                strokeWidth={edge.isActive ? 2 : 1.5}
              />

              {/* Active Animated Gradient Dash Pulse */}
              {edge.isActive && (
                <path
                  d={pathD}
                  fill="none"
                  stroke="url(#edge-active-gradient)"
                  strokeWidth="2.5"
                  className="edge-pulse"
                />
              )}

              {/* Edge Latency Badge in center */}
              {!isMini && !live && edge.isActive && (
                <g transform={`translate(${(sx + tx) / 2}, ${(sy + ty) / 2})`}>
                  <rect
                    x="-18"
                    y="-9"
                    width="36"
                    height="18"
                    rx="4"
                    fill="#FFFFFF"
                    stroke="#E2E2E2"
                    strokeWidth="1"
                  />
                  <text
                    x="0"
                    y="3"
                    textAnchor="middle"
                    fontSize="9.5"
                    fontFamily="var(--font-mono)"
                    fontWeight="600"
                    fill="#161616"
                  >
                    {edge.latencyMs}ms
                  </text>
                </g>
              )}
            </g>
          );
        })}
      </svg>

      {/* HTML Nodes Layer */}
      <div
        className="absolute inset-0 pointer-events-none z-10"
        style={{
          transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
          transformOrigin: '0 0'
        }}
      >
        {nodes.map(node => {
          const isSelected = selectedAgent?.id === (workers ? node.agentRef?.id : node.id);
          const isConnected = workers || !selectedAgent || connectedNodeIds.has(node.id);
          const opacity = isConnected ? 1 : 0.45;
          const isLive = workers ? node.agentRef?.isLive && node.agentRef.activeTask === 'running' : node.agentRef?.isLive;

          if (node.type === 'agent') {
            const agent = node.agentRef;
            if (!agent) {
              return (
                <div
                  key={node.id}
                  style={{
                    left: `${node.x}px`,
                    top: `${node.y}px`,
                    opacity,
                  }}
                  className="absolute w-[185px] p-2.5 rounded-[12px] bg-[#F5F5F5] border border-dashed border-[#C8C8C8] pointer-events-none"
                >
                  <span className="font-bold text-[12.5px] text-[#5B5B5B] truncate">{node.label}</span>
                  <div className="text-[10px] text-[#8E8E8E] font-medium">Unavailable in snapshot</div>
                </div>
              );
            }
            return (
              <motion.div
                key={node.id}
                role="button" tabIndex={0} aria-label={node.label + ' ' + node.roleTitle}
                onKeyDown={event => { if (event.key === 'Enter' || event.key === ' ') setSelectedAgent(agent, workers ? node.id : undefined); }}
                onClick={e => {
                  e.stopPropagation();
                  setSelectedAgent(agent, workers ? node.id : undefined);
                }}
                style={{
                  left: `${node.x}px`,
                  top: `${node.y}px`,
                  opacity
                }}
                className={`absolute ${workers && compact ? "w-[260px]" : "w-[185px]"} p-2.5 rounded-[12px] bg-[#FFFFFF]/90 backdrop-blur-md border pointer-events-auto transition-all duration-200 ${
                  isLive
                    ? 'border-[#E60000] shadow-[0_0_24px_rgba(230,0,0,0.22)]'
                    : isSelected
                    ? 'border-[#161616] ring-2 ring-[#161616] shadow-md'
                    : 'border-[#E2E2E2] shadow-xs hover:border-[#C8C8C8]'
                }`}
              >
                <div className="flex items-center justify-between mb-1">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <span className={`w-2 h-2 rounded-full ${isLive ? 'bg-[#E60000] live-pulse' : 'bg-[#161616]'}`} />
                    <span title={node.label} className="font-bold text-[12.5px] text-[#161616] truncate">{node.label}</span>
                  </div>
                  {workers ? null : agent.subAgentsCount ? (
                    <span className="text-[9.5px] font-bold text-[#5B5B5B] bg-[#F5F5F5] px-1.5 py-0.2 rounded-full border border-[#E2E2E2]">
                      +{agent.subAgentsCount}
                    </span>
                  ) : (
                    <span className="text-[9px] mono text-[#5B5B5B]">{agent.avatarNumber}</span>
                  )}
                </div>

                <div className="text-[10px] text-[#5B5B5B] truncate font-medium mb-1.5">
                  {node.roleTitle}
                </div>

                <div className="pt-1.5 border-t border-[#EDEDED] flex items-center justify-between text-[9px] mono text-[#5B5B5B]">
                  {live ? (
                    <span className="truncate">{workers && agent.name !== 'Integration' ? agent.activeTask : agent.activeBranch ?? agent.activeTask}</span>
                  ) : (
                    <>
                      <span>{agent.tokensVelocity} tok/s</span>
                      <span className="text-[#161616] font-semibold">{agent.confidenceScore}%</span>
                    </>
                  )}
                </div>
              </motion.div>
            );
          }

          if (node.type === 'sme') {
            return (
              <div
                key={node.id}
                style={{ left: `${node.x}px`, top: `${node.y}px`, opacity }}
                className="absolute w-[185px] p-2.5 rounded-[12px] bg-[#E8F0FA]/90 backdrop-blur-md border border-[#161616]/40 shadow-xs pointer-events-auto"
              >
                <div className="flex items-center justify-between mb-1">
                  <div className="flex items-center gap-1.5">
                    <ShieldCheck className="w-3.5 h-3.5 text-[#161616]" />
                    <span className="font-bold text-[12.5px] text-[#161616]">{node.label}</span>
                  </div>
                  <span className="text-[9px] font-bold uppercase tracking-wider text-[#161616] bg-[#161616]/10 px-1 rounded-xs">
                    GOVERNANCE
                  </span>
                </div>
                <div className="text-[10px] text-[#5B5B5B] font-medium">{live ? 'Decisions and directives' : 'FINMA Circular 2026/02'}</div>
              </div>
            );
          }

          // Artifact Node
          return (
            <div
              key={node.id}
              style={{ left: `${node.x}px`, top: `${node.y}px`, opacity }}
              className="absolute w-[185px] p-2.5 rounded-[8px] bg-[#F5F5F5] border border-[#C8C8C8] shadow-xs pointer-events-auto"
            >
              <div className="flex items-center gap-1.5 mb-1">
                <FileText className="w-3.5 h-3.5 text-[#161616]" />
                <span className="font-mono font-bold text-[12px] text-[#161616] truncate">
                  {node.artifactRef?.name}
                </span>
                <span className="text-[9px] mono text-[#5B5B5B]">{node.artifactRef?.version}</span>
              </div>
              <div className="text-[10px] text-[#161616] font-semibold">
                {node.artifactRef?.status}
              </div>
            </div>
          );
        })}
      </div>

      {/* Floating Canvas Controls (for full canvas tab) */}
      {!isMini && (
        <div className="absolute bottom-5 right-5 z-20 flex items-center gap-1.5 bg-[#FFFFFF]/90 backdrop-blur-md p-1.5 rounded-[10px] border border-[#E2E2E2] shadow-md">
          <button
            onClick={() => setZoom(prev => Math.min(prev + 0.15, 1.8))}
            className="p-1.5 hover:bg-[#F5F5F5] rounded-[6px] text-[#161616] cursor-pointer"
            title="Zoom In"
          >
            <ZoomIn className="w-4 h-4" />
          </button>
          <button
            onClick={() => setZoom(prev => Math.max(prev - 0.15, 0.3))}
            className="p-1.5 hover:bg-[#F5F5F5] rounded-[6px] text-[#161616] cursor-pointer"
            title="Zoom Out"
          >
            <ZoomOut className="w-4 h-4" />
          </button>
          <button
            onClick={() => {
              const element = viewport.current;
              if (live && element) {
                const scale = compact && workers ? Math.min(1, (element.clientWidth - 32) / width)
                  : Math.min(1, (element.clientWidth - 32) / width, (element.clientHeight - 64) / height);
                setZoom(scale);
                setPan({ x: Math.max(12, (element.clientWidth - width * scale) / 2), y: 12 });
              } else {
                setZoom(1);
                setPan({ x: 40, y: 30 });
              }
            }}
            className="p-1.5 hover:bg-[#F5F5F5] rounded-[6px] text-[#161616] cursor-pointer"
            title="Reset Viewport"
          >
            <RotateCcw className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Focus Mode helper chip */}
      {!isMini && !workers && selectedAgent && (
        <div className="absolute top-4 left-4 z-20 flex items-center gap-2 bg-[#161616] text-[#FFFFFF] px-3 py-1.5 rounded-[8px] text-[11px] font-medium shadow-md">
          <span>Focus Mode: {selectedAgent.name}</span>
          <button
            onClick={() => setSelectedAgent(null)}
            className="text-[10px] text-[#C8C8C8] hover:text-[#FFFFFF] underline cursor-pointer ml-1"
          >
            Clear
          </button>
        </div>
      )}
    </div>
  );
};
