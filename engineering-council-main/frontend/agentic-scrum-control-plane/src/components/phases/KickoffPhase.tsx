import React, { useState, useEffect, useRef } from 'react';
import { motion } from 'framer-motion';
import { Upload, FileText, ArrowRight, Sparkles, FolderUp } from 'lucide-react';
import { Agent } from '../../types';

interface KickoffPhaseProps {
  agents: Agent[];
  onStartMeet: (briefTitle: string, briefContent: string, repo?: string, constraints?: string[], teamSize?: number, engine?: 'opencode' | 'agent', opencodeModel?: string) => void;
  /** A real backend is attached: no canned brief, no pretend attachments. */
  live?: boolean;
}

const PRESET_BRIEFS = [
  {
    title: 'High-Throughput Multi-Tenant Agent SDLC Engine',
    desc: 'Orchestrate 6 generic developer agents with session partitioning, Redis pub/sub state cache, and real-time PR review contracts.',
  },
  {
    title: 'Idempotent Payment Router & Ledger Integration',
    desc: 'Dual-currency settlement bridge connecting Stripe & Adyen with automated reconciliation migrations and fault injection suites.',
  },
  {
    title: 'Distributed Vector Memory & Knowledge Graph Hub',
    desc: 'Self-hosted pgvector cluster with sub-5ms semantic indexing and live embedding cache eviction policies.',
  },
];

export const KickoffPhase: React.FC<KickoffPhaseProps> = ({ agents, onStartMeet, live = false }) => {
  const [briefText, setBriefText] = useState(
    live ? '' : 'We need an ultra-low-latency SDLC orchestration engine where autonomous generic agents collaborate on PRDs, write integration contracts, and merge pull requests under Business SME supervision.'
  );
  const council = live && import.meta.env.VITE_DEVOS === 'true';
  const [engine, setEngine] = useState<'opencode' | 'agent'>('opencode');
  const [models, setModels] = useState<string[]>([]);
  const [model, setModel] = useState('');
  const [checking, setChecking] = useState(false);
  const [result, setResult] = useState('');
  const [modelError, setModelError] = useState('');
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    if (!council || engine !== 'opencode') return;
    const controller = new AbortController();
    setModelError('');
    const load = async () => {
      const response = await fetch('/devos/models', { signal: controller.signal });
      if (!response.ok) throw new Error('Could not load OpenCode models.');
      const list: string[] = await response.json();
      if (!list.length) throw new Error('No supported OpenCode models available.');
      setModels(list);
      setModel(current => list.includes(current) ? current : list[0]);
    };
    void load().catch(error => {
      if (!controller.signal.aborted) setModelError(error.message);
    });
    return () => controller.abort();
  }, [council, engine, refresh]);

  const checkModel = async () => {
    setChecking(true);
    setResult('');
    setModelError('');
    try {
      const response = await fetch('/devos/models/check', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ run: '', model }),
      });
      const data = await response.json();
      if (!response.ok || !data.ready || data.model !== model) throw new Error(data.detail || 'Model check failed.');
      setResult('Model responded successfully.');
    } catch (error) {
      setModelError(error instanceof Error ? error.message : 'Model check failed.');
    } finally {
      setChecking(false);
    }
  };

  const [projectTitle, setProjectTitle] = useState('');
  const [repoUrl, setRepoUrl] = useState('');
  const [constraintsText, setConstraintsText] = useState('');
  const [teamSizeText, setTeamSizeText] = useState('');
  const [problemFile, setProblemFile] = useState('');
  const [fileError, setFileError] = useState('');
  const [activePreset, setActivePreset] = useState(0);
  const [attachedFiles, setAttachedFiles] = useState<string[]>(live ? [] : [
    'prd_template_v3.md',
    'system_architecture_draft.png',
  ]);
  const [isDragging, setIsDragging] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const submitTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => () => {
    if (submitTimer.current) clearTimeout(submitTimer.current);
  }, []);

  const handleStart = () => {
    setIsSubmitting(true);
    if (submitTimer.current) clearTimeout(submitTimer.current);
    submitTimer.current = setTimeout(() => {
      onStartMeet(live ? projectTitle.trim() : (PRESET_BRIEFS[activePreset]?.title || 'System SDLC Sprint'), briefText, live ? repoUrl.trim() : undefined, live ? constraintsText.split('\n').map((line) => line.trim()).filter(Boolean) : undefined, live && /^[1-6]$/.test(teamSizeText.trim()) ? Number(teamSizeText.trim()) : undefined, council ? engine : undefined, council && engine === 'opencode' ? model : undefined);
      if (live) setIsSubmitting(false);
    }, 450);
  };

  const loadProblemFile = async (file: File | undefined) => {
    if (!file) return;
    if (file.size > 200_000) { setFileError(`${file.name} is too large (limit 200 KB).`); return; }
    try {
      const text = await file.text();
      setBriefText(text);
      setProblemFile(file.name);
      setFileError('');
    } catch {
      setFileError(`Could not read ${file.name}.`);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    if (live) { void loadProblemFile(e.dataTransfer.files?.[0]); return; }
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      const names = Array.from(e.dataTransfer.files).map((f) => f.name);
      setAttachedFiles((prev) => [...prev, ...names]);
    }
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, scale: 0.96 }}
      transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
      className="max-w-[760px] mx-auto py-12 px-6 flex flex-col items-center text-center"
    >
      {/* Editorial Hero Headline */}
      <h1 className="text-[30px] leading-[38px] font-semibold text-[#161616] tracking-tight mb-2">
        Give the team a problem to solve
      </h1>
      <p className="text-sm text-[#5B5B5B] max-w-lg mb-8 leading-relaxed">
        Describe what you want to build and attach any reference documents.
      </p>

      {/* Preset Quick Selectors */}
      {!live && <div className="w-full flex items-center justify-center gap-2 mb-4">
        {PRESET_BRIEFS.map((preset, idx) => (
          <button
            key={idx}
            onClick={() => {
              setActivePreset(idx);
              setBriefText(preset.desc);
            }}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all text-left ${
              activePreset === idx
                ? 'bg-[#161616] text-[#FFFFFF] shadow-sm'
                : 'bg-[#F5F5F5] text-[#5B5B5B] hover:text-[#161616] hover:bg-[#EAEAEA]'
            }`}
          >
            {preset.title.split(' ')[0]} {preset.title.split(' ')[1]}
          </button>
        ))}
      </div>}

      {/* Input / Drop Zone Card */}
      <motion.div
        layoutId="kickoff-brief-card"
        className={`w-full bg-[#FFFFFF] border rounded-2xl p-6 shadow-sm transition-all duration-200 text-left relative ${
          isDragging ? 'border-[#E60000] bg-[#E60000]/5' : 'border-[#E6E6E6]'
        }`}
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
      >
        {council && <fieldset className="mb-4 text-left">
          <legend className="mb-2 text-sm font-semibold">Execution engine</legend>
          <div className="grid grid-cols-2 gap-2">
            {(['opencode', 'agent'] as const).map(value => <button type="button" key={value}
              aria-pressed={engine === value} onClick={() => setEngine(value)}
              className="rounded-xl border border-[#DADADA] px-3 py-3 text-sm font-semibold aria-pressed:border-[#161616] aria-pressed:bg-[#161616] aria-pressed:text-white">
              {value === 'opencode' ? 'OpenCode' : 'Agent Runtime'}
            </button>)}
          </div>
          <p className="mt-2 text-xs text-[#5B5B5B]">{engine === 'opencode'
            ? 'Review a task plan and run OpenCode workers by domain.'
            : 'Council developers plan and implement the project in sprints.'}</p>
          {engine === 'opencode' && <div className="mt-4 space-y-2">
            <label htmlFor="kickoff-model" className="text-sm font-semibold">OpenCode model</label>
            <div className="flex flex-wrap gap-2">
              <select id="kickoff-model" disabled={checking} value={model}
                onChange={event => { setModel(event.target.value); setResult(''); setModelError(''); }}
                className="min-w-0 flex-1 rounded-lg border border-[#DADADA] bg-white p-2 text-sm">
                {!model && <option value="">Select model</option>}
                {models.map(id => <option key={id} value={id}>{id}</option>)}
              </select>
              <button type="button" disabled={checking || !model} onClick={checkModel}
                className="rounded-lg border border-black px-3 py-2 text-sm font-medium disabled:opacity-50">
                {checking ? 'Checking…' : 'Check model'}
              </button>
              {!model && modelError && <button type="button" className="text-sm underline" onClick={() => setRefresh(n => n + 1)}>Reload</button>}
            </div>
            <p className="text-xs text-[#555555]">The check sends one short request to the provider and may use quota.</p>
            {modelError && <p role="alert" className="text-sm text-[#B00000]">{modelError}</p>}
            {result && <p role="status" className="text-sm font-medium">{result}</p>}
          </div>}
        </fieldset>}
        {live && (
          <input
            value={projectTitle}
            onChange={(e) => setProjectTitle(e.target.value)}
            aria-label="Project name"
            placeholder="Project name (optional; taken from the first line of the brief if empty)"
            className="w-full mb-3 pb-2 text-sm font-semibold text-[#161616] bg-transparent border-0 border-b border-[#E6E6E6] focus:outline-none focus:border-[#161616] placeholder:font-normal placeholder:text-[#8E8E8E]"
          />
        )}
        {live && (
          <input
            value={repoUrl}
            onChange={(e) => setRepoUrl(e.target.value)}
            aria-label={import.meta.env.VITE_DEVOS === 'true' ? 'Local Git repository' : 'GitHub repository'}
            placeholder={import.meta.env.VITE_DEVOS === 'true' ? 'Absolute project folder (optional, initializes Git if needed)' : 'GitHub repository URL (optional): build on it and publish to it'}
            className="w-full mb-3 pb-2 text-sm text-[#161616] bg-transparent border-0 border-b border-[#E6E6E6] focus:outline-none focus:border-[#161616] placeholder:text-[#8E8E8E]"
          />
        )}
        <label className="block text-xs font-semibold uppercase tracking-wider text-[#5B5B5B] mb-2 font-mono">
          Sprint Objective & Problem Definition
        </label>
        <textarea
          value={briefText}
          onChange={(e) => setBriefText(e.target.value)}
          rows={live ? 8 : 4}
          aria-label="Project brief"
          placeholder="Describe the problem, target SLAs, schema constraints, or acceptance rules..."
          className="w-full text-sm text-[#161616] leading-relaxed bg-transparent border-0 focus:ring-0 focus:outline-none resize-none placeholder:text-[#8E8E8E]"
        />

        {live && (
          <div className="mt-3 pt-3 border-t border-[#E6E6E6]">
            <label className="block text-xs font-semibold uppercase tracking-wider text-[#5B5B5B] mb-2 font-mono" htmlFor="constraints-input">
              Constraints
            </label>
            <textarea
              id="constraints-input"
              value={constraintsText}
              onChange={(e) => setConstraintsText(e.target.value)}
              rows={3}
              aria-label="Constraints"
              placeholder="One per line, e.g. Python only; no external services; must run offline"
              className="w-full text-sm text-[#161616] leading-relaxed bg-transparent border-0 focus:ring-0 focus:outline-none resize-none placeholder:text-[#8E8E8E]"
            />
            <div className="mt-2 flex items-center gap-2 text-xs text-[#5B5B5B]">
              <label htmlFor="team-size-input" className="font-semibold uppercase tracking-wider font-mono">Developers</label>
              <select
                id="team-size-input"
                aria-label="Developers"
                value={council ? "3" : teamSizeText}
                disabled={council}
                onChange={(e) => setTeamSizeText(e.target.value)}
                className="rounded-md border border-[#E6E6E6] bg-[#F5F5F5] px-2 py-1 text-xs"
              >
                <option value="">Decide from the size of the work</option>
                {[1, 2, 3, 4, 5, 6].map((n) => <option key={n} value={String(n)}>{n}</option>)}
              </select>
              {council && <span>Three developers for this Council workspace</span>}
            </div>
            <div className="mt-2 flex items-center gap-3 text-xs text-[#5B5B5B]">
              <label className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border border-[#E6E6E6] bg-[#F5F5F5] hover:bg-[#EAEAEA] cursor-pointer">
                <FileText size={12} /> Load a problem file (.md, .txt)
                <input
                  type="file"
                  accept=".md,.markdown,.txt,text/plain,text/markdown"
                  aria-label="Problem file"
                  className="sr-only"
                  onChange={(e) => { void loadProblemFile(e.target.files?.[0]); e.target.value = ''; }}
                />
              </label>
              {problemFile && <span>Loaded {problemFile} into the brief; edit it above if needed.</span>}
              {fileError && <span role="alert" className="text-[#E60000]">{fileError}</span>}
            </div>
          </div>
        )}

        {/* Attached Files Strip */}
        {!live && <div className="mt-4 pt-4 border-t border-[#E6E6E6] flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            {attachedFiles.map((file, i) => (
              <span
                key={i}
                className="inline-flex items-center gap-1.5 text-xs text-[#5B5B5B] bg-[#F5F5F5] px-2.5 py-1 rounded-md border border-[#E6E6E6]"
              >
                <FileText className="w-3 h-3 text-[#161616]" />
                <span className="font-mono text-[11px]">{file}</span>
              </span>
            ))}

            <label className="cursor-pointer inline-flex items-center gap-1 text-xs text-[#5B5B5B] hover:text-[#161616] px-2 py-1 rounded hover:bg-[#F5F5F5] transition-colors">
              <FolderUp className="w-3.5 h-3.5" />
              <span>Attach folder</span>
              <input
                type="file"
                multiple
                className="hidden"
                onChange={(e) => {
                  if (e.target.files) {
                    const names = Array.from(e.target.files).map((f) => f.name);
                    setAttachedFiles((prev) => [...prev, ...names]);
                  }
                }}
              />
            </label>
          </div>

          <div className="flex items-center gap-1 text-[11px] text-[#8E8E8E] font-mono">
            <Upload className="w-3 h-3" />
            <span>Drag specs & diagrams</span>
          </div>
        </div>}
      </motion.div>

      {/* Developer Agents Bench Status */}
      <div className="mt-10 mb-8 flex flex-col items-center">
        <span className="text-xs text-[#5B5B5B] mb-3 font-medium">
          {live
            ? `${agents.length} on the bench: the developers join once the meeting has picked their skills`
            : `${agents.length} generic developer agents assembled on the bench`}
        </span>

        {/* Breathing live agent dots */}
        <div className="flex items-center gap-3">
          {agents.map((agent, i) => (
            <div key={agent.id} className="relative group">
              <motion.div
                animate={{
                  scale: [1, 1.15, 1],
                  opacity: [0.85, 1, 0.85],
                }}
                transition={{
                  repeat: Infinity,
                  duration: 2.8,
                  delay: i * 0.35,
                  ease: 'easeInOut',
                }}
                className="w-3 h-3 rounded-full bg-[#161616] ring-4 ring-[#FFFFFF] shadow-sm cursor-default"
              />
              <div className="absolute bottom-full mb-2 left-1/2 -translate-x-1/2 hidden group-hover:block z-20 px-2 py-1 bg-[#161616] text-[#FFFFFF] text-[10.5px] rounded whitespace-nowrap font-mono pointer-events-none">
                {agent.name} · {agent.claimedSkill || 'Unclaimed template'}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Primary Action Button */}
      <button
        onClick={handleStart}
        disabled={isSubmitting || checking || (live && !briefText.trim()) || (council && engine === 'opencode' && !model)}
        className="px-6 py-3 rounded-xl bg-[#161616] text-[#FFFFFF] text-sm font-medium hover:bg-black transition-all flex items-center gap-2.5 shadow-md active:scale-98 cursor-pointer disabled:opacity-50"
      >
        <span>Start the meeting</span>
        <ArrowRight className="w-4 h-4" />
      </button>
    </motion.div>
  );
};
