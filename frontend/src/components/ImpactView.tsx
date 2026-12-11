'use client';

import React, { useEffect, useState } from 'react';
import { AlertCircle, ChevronDown, ChevronRight, FileCode2, Loader2, Search, Workflow } from 'lucide-react';
import { ImpactGraph } from '@/components/ImpactGraph';
import MarkdownMessage from '@/components/MarkdownMessage';
import { apiService } from '@/services/api';
import { AffectedEntity, BackendProject, CodeEntity, ImpactLevel, ImpactResponse, ImpactResult } from '@/types';

const LEVEL_STYLE: Record<ImpactLevel, string> = {
  HIGH: 'bg-rose-950/70 border-rose-800/60 text-rose-300',
  MEDIUM: 'bg-amber-950/70 border-amber-800/60 text-amber-300',
  LOW: 'bg-slate-800/70 border-slate-700 text-slate-300',
};

const CARD = 'rounded-xl bg-[#0d1322] border border-slate-800/90';
const HEADING = 'text-xs font-semibold uppercase tracking-wider text-slate-400';

const messageOf = (err: unknown) => (err instanceof Error ? err.message : 'Something went wrong.');
const steps = (n: number) => `${n} ${n === 1 ? 'step' : 'steps'}`;

const LevelBadge = ({ level, score }: { level: ImpactLevel; score: number }) => (
  <span className={`px-2 py-0.5 rounded border text-[10px] font-semibold font-mono shrink-0 ${LEVEL_STYLE[level]}`}>
    {level} {score}
  </span>
);

const EntityButton = ({ entity, onClick }: { entity: CodeEntity; onClick: () => void }) => (
  <button onClick={onClick} className="w-full text-left px-3 py-2 hover:bg-violet-600/15 transition-colors">
    <div className="flex items-center gap-2 text-xs">
      <span className="text-[10px] text-slate-400 w-14 shrink-0">{entity.kind}</span>
      <span className="font-mono text-slate-100 truncate">
        {entity.class_name && entity.kind !== 'class' ? `${entity.class_name}.` : ''}
        {entity.kind === 'class' ? entity.qualified_name : entity.signature}
      </span>
    </div>
    <div className="pl-16 text-[11px] font-mono text-slate-400 truncate">
      {entity.file_path}:{entity.start_line}
    </div>
  </button>
);

export const ImpactView = ({ activeProjectId }: { activeProjectId: string | null }) => {
  const [projects, setProjects] = useState<BackendProject[] | null>(null);
  const [chosenProject, setChosenProject] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [matches, setMatches] = useState<CodeEntity[]>([]);
  const [showMatches, setShowMatches] = useState(false);
  const [depth, setDepth] = useState(4);
  const [response, setResponse] = useState<ImpactResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Load projects, and keep checking while one is still being indexed.
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let cancelled = false;
    const load = async () => {
      try {
        const found = await apiService.listProjects();
        if (cancelled) return;
        setProjects(found);
        setError(null);
        if (found.some((p) => p.status === 'UPLOADED' || p.status === 'INDEXING')) {
          timer = setTimeout(load, 2000);
        }
      } catch (err) {
        if (cancelled) return;
        setProjects([]);
        setError(messageOf(err));
      }
    };
    load();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, []);

  const project =
    projects?.find((p) => p.projectId === (chosenProject ?? activeProjectId)) ??
    projects?.find((p) => p.status === 'READY') ??
    projects?.[0];
  const projectId = project?.projectId;
  const isReady = project?.status === 'READY';

  // Search as the developer types. A sentence is a question, not a name.
  const searchText = query.trim();
  const isQuestion = /\s/.test(searchText);
  useEffect(() => {
    if (!projectId || !isReady || isQuestion) return;
    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        const found = await apiService.searchEntities(projectId, searchText);
        if (!cancelled) setMatches(found);
      } catch (err) {
        if (!cancelled) setError(messageOf(err));
      }
    }, 200);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [projectId, isReady, isQuestion, searchText]);

  const analyze = async (target: { entityId: string } | { question: string }, maxDepth = depth) => {
    if (!projectId) return;
    setShowMatches(false);
    setIsLoading(true);
    setError(null);
    try {
      setResponse(await apiService.analyzeImpact(projectId, target, maxDepth));
    } catch (err) {
      setResponse(null);
      setError(messageOf(err));
    } finally {
      setIsLoading(false);
    }
  };

  const analyzeEntity = (entity: CodeEntity) => {
    setQuery(entity.qualified_name);
    analyze({ entityId: entity.id });
  };

  const changeDepth = (value: number) => {
    setDepth(value);
    if (response?.status === 'ok') analyze({ entityId: response.target.id }, value);
  };

  return (
    <div className="space-y-4">
      {/* Target selection */}
      <div className={`${CARD} p-5 space-y-3`}>
        <p className="text-sm text-slate-200">
          Choose a function to modify, or ask: <span className="text-violet-300">What could be affected if I modify calculateTotal()?</span>
        </p>
        <div className="flex flex-col lg:flex-row gap-2">
          <select
            aria-label="Project"
            value={projectId ?? ''}
            onChange={(e) => {
              setChosenProject(e.target.value);
              setResponse(null);
              setMatches([]);
              setQuery('');
            }}
            disabled={!projects?.length}
            className="px-3 py-2.5 rounded-lg bg-slate-900 border border-slate-800 text-xs text-slate-200 lg:w-56"
          >
            {!projects?.length && <option value="">{projects ? 'No projects uploaded' : 'Loading projects...'}</option>}
            {projects?.map((p) => (
              <option key={p.projectId} value={p.projectId}>
                {p.name}{p.status === 'READY' ? '' : ` (${p.status.toLowerCase()})`}
              </option>
            ))}
          </select>

          <form
            className="relative flex-1 flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (searchText) analyze({ question: searchText });
            }}
          >
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
              <input
                aria-label="Function name or question"
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setShowMatches(true);
                }}
                onFocus={() => setShowMatches(true)}
                onBlur={() => setShowMatches(false)}
                onKeyDown={(e) => e.key === 'Escape' && setShowMatches(false)}
                disabled={!isReady}
                placeholder="Function name or question"
                className="w-full pl-9 pr-3 py-2.5 rounded-lg bg-slate-900 border border-slate-800 text-xs text-white placeholder-slate-400 focus:outline-none focus:border-violet-500/80 disabled:opacity-50"
              />
              {showMatches && !isQuestion && matches.length > 0 && (
                // onMouseDown keeps the input focused, so the list is still there for the click
                <div
                  onMouseDown={(e) => e.preventDefault()}
                  className="absolute z-10 mt-1 w-full max-h-72 overflow-y-auto rounded-lg bg-slate-900 border border-slate-700 shadow-xl divide-y divide-slate-800"
                >
                  {matches.map((m) => (
                    <EntityButton key={m.id} entity={m} onClick={() => analyzeEntity(m)} />
                  ))}
                </div>
              )}
            </div>
            <button
              type="submit"
              disabled={!isReady || !searchText || isLoading}
              className="px-4 rounded-lg text-xs font-semibold bg-violet-600 hover:bg-violet-500 disabled:bg-slate-800 disabled:text-slate-400 text-white flex items-center gap-2"
            >
              {isLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Workflow className="w-4 h-4" />}
              Analyze
            </button>
          </form>

          <select
            aria-label="Dependency steps to follow"
            value={depth}
            onChange={(e) => changeDepth(Number(e.target.value))}
            className="px-3 py-2.5 rounded-lg bg-slate-900 border border-slate-800 text-xs text-slate-200"
          >
            <option value={1}>Direct only</option>
            {[2, 3, 4, 6, 8].map((n) => (
              <option key={n} value={n}>Up to {n} steps</option>
            ))}
          </select>
        </div>

        {projects?.length === 0 && !error && (
          <p className="text-xs text-slate-400">Upload a Java or Python project on the dashboard first.</p>
        )}
        {project && (project.status === 'UPLOADED' || project.status === 'INDEXING') && (
          <p className="text-xs text-amber-300 flex items-center gap-2">
            <Loader2 className="w-3.5 h-3.5 animate-spin" /> Building the dependency graph for {project.name}...
          </p>
        )}
        {project?.status === 'FAILED' && (
          <p className="text-xs text-rose-300">Indexing failed: {project.errorMessage}</p>
        )}
        {error && (
          <p role="alert" className="text-xs text-rose-300 flex items-start gap-2 break-words">
            <AlertCircle className="w-4 h-4 shrink-0" /> {error}
          </p>
        )}
      </div>

      {response && response.status !== 'ok' && (
        <div className={`${CARD} p-5 space-y-2`}>
          <p className="text-sm text-slate-200">{response.message}</p>
          {response.candidates.length > 0 && (
            <div className="rounded-lg border border-slate-800 divide-y divide-slate-800">
              {response.candidates.map((c) => (
                <EntityButton key={c.id} entity={c} onClick={() => analyzeEntity(c)} />
              ))}
            </div>
          )}
        </div>
      )}

      {response?.status === 'ok' && (
        <div className={isLoading ? 'opacity-50' : ''}>
          <Result key={response.target.id} result={response} />
        </div>
      )}
    </div>
  );
};

const Result = ({ result }: { result: ImpactResult }) => {
  const { target, summary, affected, affected_files: files } = result;
  const [showCode, setShowCode] = useState(false);

  return (
    <div className="space-y-4">
      {/* Target and totals */}
      <div className={`${CARD} p-5 space-y-3`}>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="text-xs text-slate-400">If you modify this {target.kind}</p>
            <h2 className="text-lg font-semibold font-mono text-white break-words">{target.qualified_name}</h2>
            <p className="text-xs font-mono text-slate-400 break-all">
              {target.file_path}:{target.start_line}-{target.end_line}
            </p>
          </div>
          <dl className="flex gap-6">
            {[
              ['Direct', summary.direct],
              ['Indirect', summary.indirect],
              ['Files', summary.files],
              ['Tests', summary.tests],
            ].map(([label, value]) => (
              <div key={label}>
                <dt className="text-xs text-slate-400">{label}</dt>
                <dd className="text-xl font-semibold text-white">{value}</dd>
              </div>
            ))}
          </dl>
        </div>
        {result.assumption && <p className="text-xs text-amber-300">{result.assumption}</p>}
        {summary.truncated && (
          <p className="text-xs text-amber-300">
            More code is affected beyond {steps(summary.max_depth)}. Increase the limit to see it.
          </p>
        )}
        {target.code && (
          <>
            <button
              onClick={() => setShowCode(!showCode)}
              aria-expanded={showCode}
              className="text-xs text-violet-300 hover:text-violet-200 flex items-center gap-1"
            >
              {showCode ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
              {showCode ? 'Hide code' : 'Show code'}
            </button>
            {showCode && <CodeBlock code={target.code} firstLine={target.start_line} />}
          </>
        )}
      </div>

      {/* Explanation */}
      <div className={`${CARD} p-5 space-y-3`}>
        <div className="flex items-center justify-between gap-3">
          <h3 className={HEADING}>Explanation</h3>
          <span className="text-[11px] text-slate-400">
            {result.explanation_source === 'llm' ? 'Written by AI, citations checked against the graph' : 'Generated from the graph by fixed rules'}
          </span>
        </div>
        <div className="text-[13px] leading-relaxed text-slate-200 break-words">
          <MarkdownMessage content={result.explanation} />
        </div>
        {result.explanation_note && <p className="text-xs text-amber-300">{result.explanation_note}</p>}
        <p className="text-xs text-slate-400 border-t border-slate-800 pt-3">{result.disclaimer}</p>
      </div>

      {affected.length > 0 && (
        <>
          <div className={`${CARD} p-5 space-y-3`}>
            <h3 className={HEADING}>How the change travels</h3>
            <ImpactGraph target={target} affected={affected} />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-start">
            <div className={`${CARD} lg:col-span-2`}>
              <h3 className={`${HEADING} px-5 py-4`}>Affected code, ranked</h3>
              <ol className="divide-y divide-slate-800 border-t border-slate-800">
                {affected.map((a) => <AffectedRow key={a.id} entity={a} />)}
              </ol>
            </div>
            <div className={CARD}>
              <h3 className={`${HEADING} px-5 py-4`}>Affected files</h3>
              <ul className="divide-y divide-slate-800 border-t border-slate-800">
                {files.map((f) => (
                  <li key={f.file_path} className="px-5 py-3 space-y-1">
                    <div className="flex items-start justify-between gap-2">
                      <span className="text-xs font-mono text-slate-200 break-all flex gap-1.5">
                        <FileCode2 className="w-3.5 h-3.5 text-violet-400 shrink-0 mt-0.5" />
                        {f.file_path}
                      </span>
                      <LevelBadge level={f.level} score={f.score} />
                    </div>
                    <p className="text-[11px] text-slate-400 pl-5">
                      {f.note ?? `${f.direct} direct, ${f.indirect} indirect`}
                    </p>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </>
      )}
    </div>
  );
};

const AffectedRow = ({ entity }: { entity: AffectedEntity }) => {
  const [open, setOpen] = useState(false);
  const uncertain = entity.path.some((p) => p.confidence < 0.6);

  return (
    <li>
      <button
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="w-full text-left px-5 py-3 flex items-start gap-3 hover:bg-slate-900/50"
      >
        <span className="text-xs font-mono text-slate-400 w-5 shrink-0 mt-0.5">{entity.rank}</span>
        <span className="flex-1 min-w-0">
          <span className="block text-[13px] font-mono text-white break-words">
            {entity.kind === 'file' ? `${entity.name} (top-level code)` : entity.qualified_name}
          </span>
          <span className="block text-[11px] font-mono text-slate-400 break-all">
            {entity.file_path}:{entity.start_line}-{entity.end_line}
          </span>
          <span className="block text-[11px] text-slate-400 mt-0.5">
            {entity.relation === 'direct' ? 'Direct' : `Indirect, ${steps(entity.hops)}`}
            {entity.is_test && ', test'}
            {uncertain && <span className="text-amber-300">, uncertain link</span>}
          </span>
        </span>
        <LevelBadge level={entity.level} score={entity.score} />
        {open ? <ChevronDown className="w-4 h-4 text-slate-400" /> : <ChevronRight className="w-4 h-4 text-slate-400" />}
      </button>
      {open && (
        <div className="pl-13 pr-5 pb-4 space-y-3">
          <ol className="space-y-1 text-xs text-slate-300">
            {entity.path.map((p) => (
              <li key={p.from_id} className="break-words">
                <span className="font-mono text-slate-100">{p.from}</span> {p.reason}{' '}
                <span className="font-mono text-slate-400">
                  ({p.file_path.split('/').pop()}:{p.lines.join(', ')})
                </span>
              </li>
            ))}
          </ol>
          {entity.usages.filter((u) => u.text).map((u) => (
            <CodeBlock key={u.line} code={u.text} firstLine={u.line} />
          ))}
        </div>
      )}
    </li>
  );
};

const CodeBlock = ({ code, firstLine }: { code: string; firstLine: number }) => (
  <pre className="code-container overflow-x-auto rounded-lg bg-[#090d16] border border-slate-800 p-3 text-xs text-slate-300">
    {code.split('\n').map((line, i) => (
      <div key={i} className="flex">
        <span className="w-10 pr-3 text-right text-slate-500 select-none shrink-0">{firstLine + i}</span>
        <span className="whitespace-pre">{line}</span>
      </div>
    ))}
  </pre>
);
