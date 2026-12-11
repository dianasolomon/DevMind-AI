'use client';

import React, { useEffect, useMemo, useState } from 'react';
import { AlertCircle, ArrowLeft, FileCode2, Loader2, Network } from 'lucide-react';
import { apiService } from '@/services/api';
import { EdgeKind, GraphEdge, GraphNode, ProjectGraph, ProjectSummary } from '@/types';

const CARD = 'rounded-xl bg-[#0d1322] border border-slate-800/90';
const HEADING = 'text-xs font-semibold uppercase tracking-wider text-slate-400';

const KINDS: { kind: EdgeKind; label: string; color: string; on: boolean }[] = [
  { kind: 'CALLS', label: 'calls', color: '#a78bfa', on: true },
  { kind: 'IMPORTS', label: 'imports', color: '#38bdf8', on: true },
  { kind: 'INHERITS', label: 'extends / implements', color: '#fbbf24', on: true },
  { kind: 'OVERRIDES', label: 'overrides', color: '#fb923c', on: true },
  { kind: 'INSTANTIATES', label: 'creates', color: '#2dd4bf', on: true },
  // Mentions without a call (types, callbacks) are the most numerous, so they start hidden.
  { kind: 'REFERENCES', label: 'mentions', color: '#64748b', on: false },
];
const COLOR = Object.fromEntries(KINDS.map((k) => [k.kind, k.color])) as Record<EdgeKind, string>;
const LANGUAGE_FILL: Record<string, string> = { java: '#172554', python: '#3f3410' };
const LANGUAGE_STROKE: Record<string, string> = { java: '#3b82f6', python: '#eab308' };

const basename = (path: string) => path.slice(path.lastIndexOf('/') + 1);
const folder = (path: string) => (path.includes('/') ? path.slice(0, path.lastIndexOf('/')) : '');
const folderLabel = (path: string) => folder(path).split('/').slice(-2).join('/').slice(-34);
const shorten = (text: string, max: number) => (text.length > max ? `${text.slice(0, max - 1)}…` : text);
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** How a class, function or method is named in the picture. */
const entityLabel = (n: GraphNode, withClass: boolean) => {
  if (n.kind === 'file') return '(top-level code)';
  if (n.kind === 'class') return n.name;
  const prefix = withClass && n.class_name ? `${n.class_name}.` : '';
  return `${prefix}${n.name}()`;
};

const FILE_W = 210;
const FILE_H = 34;
const FILE_GAP_X = 36;
const FILE_GAP_Y = 64; // between layers
const FILE_GAP_WRAP = 18; // between wrapped lines of one layer
const PER_ROW = 5;

interface Box {
  id: string;
  x: number; // centre
  y: number;
  w: number;
  h: number;
}

/** Where a line from the centre of a box towards (tx, ty) leaves the box. */
function border(b: Box, tx: number, ty: number) {
  const dx = tx - b.x;
  const dy = ty - b.y;
  if (!dx && !dy) return { x: b.x, y: b.y };
  const s = Math.min(dx ? b.w / 2 / Math.abs(dx) : Infinity, dy ? b.h / 2 / Math.abs(dy) : Infinity);
  return { x: b.x + dx * s, y: b.y + dy * s };
}

/**
 * Layered layout: every file sits above the files it depends on, so arrows mostly
 * point down. Files that depend on nothing are in the last layer; files with
 * no links at all get a layer of their own. Each layer is ordered to reduce crossings.
 */
function layeredLayout(count: number, links: [number, number][]) {
  const out = Array.from({ length: count }, () => [] as number[]);
  const into = Array.from({ length: count }, () => [] as number[]);
  for (const [a, b] of links) {
    out[a].push(b);
    into[b].push(a);
  }
  // Longest path to a file with no dependencies; edges that close a cycle are ignored.
  const depth = new Array<number>(count).fill(-1);
  const visiting = new Set<number>();
  const visit = (n: number): number => {
    if (depth[n] >= 0) return depth[n];
    visiting.add(n);
    let d = 0;
    for (const m of out[n]) if (!visiting.has(m)) d = Math.max(d, visit(m) + 1);
    visiting.delete(n);
    depth[n] = d;
    return d;
  };
  for (let n = 0; n < count; n++) visit(n);
  const linked = (n: number) => out[n].length > 0 || into[n].length > 0;
  const maxDepth = Math.max(0, ...depth.filter((_, n) => linked(n)));
  const column = depth.map((d, n) => (linked(n) ? maxDepth - d : maxDepth + 1));
  // One (possibly empty) list per layer, so there are no holes in the array.
  const columns: number[][] = Array.from({ length: Math.max(0, ...column) + 1 }, () => []);
  column.forEach((c, n) => columns[c].push(n));

  // Order each column by the average row of its neighbours, sweeping both ways.
  const row = new Array<number>(count).fill(0);
  columns.forEach((c) => c?.forEach((n, i) => (row[n] = i)));
  const sweep = (c: number[] | undefined, neighbours: number[][]) => {
    if (!c) return;
    const key = (n: number) => (neighbours[n].length ? neighbours[n].reduce((s, m) => s + row[m], 0) / neighbours[n].length : row[n]);
    c.sort((a, b) => key(a) - key(b));
    c.forEach((n, i) => (row[n] = i));
  };
  for (let pass = 0; pass < 4; pass++) {
    for (let c = 1; c < columns.length; c++) sweep(columns[c], into);
    for (let c = columns.length - 2; c >= 0; c--) sweep(columns[c], out);
  }
  return { column, row, columns };
}

const Arrowheads = () => (
  <defs>
    {KINDS.map(({ kind, color }) => (
      <marker key={kind} id={`arrow-${kind}`} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
        <path d="M 0 0 L 10 5 L 0 10 z" fill={color} />
      </marker>
    ))}
    <marker id="arrow-mixed" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 0 L 10 5 L 0 10 z" fill="#94a3b8" />
    </marker>
  </defs>
);

export const GraphView = ({
  project,
  projects,
  onSelectProject,
  onOpenSource,
}: {
  project: ProjectSummary | null;
  /** Uploaded projects, to switch between their graphs. */
  projects: ProjectSummary[];
  onSelectProject: (project: ProjectSummary) => void;
  /** Opens "path:start-end" in File Explorer. */
  onOpenSource: (source: string) => void;
}) => {
  const [graph, setGraph] = useState<ProjectGraph | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [selectedFile, setSelectedFile] = useState<string | null>(null);
  const [kinds, setKinds] = useState<Set<EdgeKind>>(() => new Set(KINDS.filter((k) => k.on).map((k) => k.kind)));

  const projectId = project && project.status !== 'sample' ? project.id : null;

  useEffect(() => {
    if (!projectId) return;
    let cancelled = false;
    (async () => {
      setIsLoading(true);
      setError(null);
      setGraph(null);
      setSelectedFile(null);
      try {
        const found = await apiService.getProjectGraph(projectId);
        if (!cancelled) setGraph(found);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Could not load the graph.');
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  const byId = useMemo(() => new Map((graph?.nodes ?? []).map((n) => [n.id, n])), [graph]);
  const edges = useMemo(() => (graph?.edges ?? []).filter((e) => kinds.has(e.kind)), [graph, kinds]);

  const choices = projects.filter((p) => p.status !== 'sample');
  const picker = (
    <select
      aria-label="Project"
      value={projectId ?? ''}
      onChange={(e) => {
        const next = choices.find((p) => p.id === e.target.value);
        if (next) onSelectProject(next);
      }}
      disabled={choices.length === 0}
      className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-800 text-xs font-mono text-slate-200 max-w-[260px]"
    >
      {!projectId && <option value="">{choices.length ? 'Choose a project…' : 'No projects uploaded'}</option>}
      {choices.map((p) => (
        <option key={p.id} value={p.id}>
          {p.name}
        </option>
      ))}
    </select>
  );

  if (!projectId) {
    return (
      <div className={`${CARD} p-8 text-center space-y-2`}>
        <Network className="w-8 h-8 text-violet-400 mx-auto" />
        <p className="text-sm text-slate-200">Open an uploaded project to see its dependency graph.</p>
        <p className="text-xs text-slate-400">
          {choices.length ? 'Choose one here:' : 'Upload a ZIP on the dashboard first.'}
        </p>
        {choices.length > 0 && <div className="flex justify-center pt-1">{picker}</div>}
      </div>
    );
  }

  const counts = graph
    ? {
        files: graph.nodes.filter((n) => n.kind === 'file').length,
        classes: graph.nodes.filter((n) => n.kind === 'class').length,
        functions: graph.nodes.filter((n) => n.kind === 'function' || n.kind === 'method').length,
      }
    : null;

  return (
    <div className="space-y-4">
      <div className={`${CARD} p-4 space-y-3`}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0 flex items-start gap-3">
            {picker}
            <div className="min-w-0">
            <p className="text-sm text-slate-200 pt-1.5">
              {counts && (
                <span className="text-slate-400">
                  {plural(counts.files, 'file')} · {plural(counts.classes, 'class', 'classes')} ·{' '}
                  {plural(counts.functions, 'function')} · {plural(graph!.edges.length, 'dependency', 'dependencies')}
                </span>
              )}
            </p>
            <p className="text-[11px] text-slate-400">
              An arrow from A to B means A depends on B. {selectedFile ? 'Click code outside this file to go to its file.' : 'Click a file to see the classes and functions inside it.'}
            </p>
            </div>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {KINDS.map(({ kind, label, color }) => {
            const on = kinds.has(kind);
            const n = graph?.edges.filter((e) => e.kind === kind).length ?? 0;
            return (
              <button
                key={kind}
                type="button"
                aria-pressed={on}
                onClick={() =>
                  setKinds((prev) => {
                    const next = new Set(prev);
                    if (next.has(kind)) next.delete(kind);
                    else next.add(kind);
                    return next;
                  })
                }
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-[11px] ${
                  on ? 'border-slate-600 bg-slate-800/70 text-slate-200' : 'border-slate-800 text-slate-500'
                }`}
              >
                <span className="w-3 h-0.5 rounded" style={{ background: on ? color : '#334155' }} />
                {label}
                <span className="font-mono text-slate-500">{n}</span>
              </button>
            );
          })}
        </div>
      </div>

      {isLoading && (
        <div className={`${CARD} p-8 flex items-center justify-center gap-2 text-sm text-slate-300`}>
          <Loader2 className="w-4 h-4 animate-spin" /> Loading the dependency graph...
        </div>
      )}
      {error && (
        <p role="alert" className={`${CARD} p-4 text-xs text-rose-300 flex items-start gap-2 break-words`}>
          <AlertCircle className="w-4 h-4 shrink-0" /> {error}
        </p>
      )}

      {graph && !selectedFile && <FileGraph nodes={graph.nodes} edges={edges} byId={byId} onSelect={setSelectedFile} />}
      {graph && selectedFile && (
        <FileDetail
          file={selectedFile}
          nodes={graph.nodes}
          edges={edges}
          byId={byId}
          onBack={() => setSelectedFile(null)}
          onSelectFile={setSelectedFile}
          onOpenSource={onOpenSource}
        />
      )}
    </div>
  );
};

/** One box per file, one arrow per pair of files that depend on each other. */
const FileGraph = ({
  nodes,
  edges,
  byId,
  onSelect,
}: {
  nodes: GraphNode[];
  edges: GraphEdge[];
  byId: Map<string, GraphNode>;
  onSelect: (file: string) => void;
}) => {
  const [hovered, setHovered] = useState<string | null>(null);

  const picture = useMemo(() => {
    const files = nodes.filter((n) => n.kind === 'file');
    const index = new Map(files.map((f, i) => [f.file_path, i]));
    const links = new Map<string, { from: string; to: string; kinds: Map<EdgeKind, number> }>();
    for (const e of edges) {
      const from = byId.get(e.source_id)?.file_path;
      const to = byId.get(e.target_id)?.file_path;
      if (!from || !to || from === to || !index.has(from) || !index.has(to)) continue;
      const key = `${from}\n${to}`;
      const link = links.get(key) ?? { from, to, kinds: new Map() };
      link.kinds.set(e.kind, (link.kinds.get(e.kind) ?? 0) + 1);
      links.set(key, link);
    }
    const { column, columns } = layeredLayout(
      files.length,
      [...links.values()].map((l) => [index.get(l.from)!, index.get(l.to)!])
    );
    // Each layer is a row of boxes, wrapped so the picture fits the page width.
    const perRow = Math.max(1, Math.min(PER_ROW, Math.max(...columns.map((c) => c?.length ?? 0))));
    const width = 40 + perRow * (FILE_W + FILE_GAP_X) - FILE_GAP_X;
    const boxes = new Map<string, Box & { layer: number }>();
    let y = 20;
    columns.forEach((layer) => {
      if (!layer) return;
      for (let start = 0; start < layer.length; start += perRow) {
        const line = layer.slice(start, start + perRow);
        const lineWidth = line.length * (FILE_W + FILE_GAP_X) - FILE_GAP_X;
        line.forEach((n, i) => {
          const f = files[n];
          const label = Math.max(basename(f.file_path).length * 6.6, folderLabel(f.file_path).length * 5.3);
          boxes.set(f.file_path, {
            id: f.file_path,
            layer: column[n],
            x: (width - lineWidth) / 2 + i * (FILE_W + FILE_GAP_X) + FILE_W / 2,
            y: y + FILE_H / 2,
            w: Math.min(FILE_W, 22 + label),
            h: FILE_H,
          });
        });
        y += FILE_H + (start + perRow < layer.length ? FILE_GAP_WRAP : FILE_GAP_Y);
      }
    });
    const height = y - FILE_GAP_Y + 20;
    return { files, links: [...links.values()], boxes, width, height };
  }, [nodes, edges, byId]);

  const near = useMemo(() => {
    if (!hovered) return null;
    const set = new Set([hovered]);
    for (const l of picture.links) {
      if (l.from === hovered) set.add(l.to);
      if (l.to === hovered) set.add(l.from);
    }
    return set;
  }, [hovered, picture]);

  if (picture.files.length === 0) {
    return <p className={`${CARD} p-6 text-sm text-slate-300`}>This project has no Java or Python files in its graph.</p>;
  }

  return (
    <div className={`${CARD} p-4 space-y-2`}>
      <div className="flex items-center justify-between">
        <h3 className={HEADING}>Files and how they depend on each other</h3>
        <span className="flex items-center gap-3 text-[11px] text-slate-400">
          <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-sm border border-blue-500 bg-blue-950" /> Java</span>
          <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-sm border border-yellow-500 bg-yellow-950" /> Python</span>
          <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-sm border border-dashed border-slate-400" /> test</span>
        </span>
      </div>
      <div className="overflow-auto">
        <svg viewBox={`0 0 ${picture.width} ${picture.height}`} width={picture.width} height={picture.height} className="max-w-none" role="img" aria-label="File dependency graph">
          <Arrowheads />
          {picture.links.map((l) => {
            const a = picture.boxes.get(l.from)!;
            const b = picture.boxes.get(l.to)!;
            const forward = b.layer > a.layer;
            const start = forward ? { x: a.x, y: a.y + a.h / 2 } : border(a, b.x, b.y);
            const end = forward ? { x: b.x, y: b.y - b.h / 2 - 2 } : border(b, a.x, a.y);
            const bend = (start.y + end.y) / 2;
            const d = forward
              ? `M ${start.x} ${start.y} C ${start.x} ${bend}, ${end.x} ${bend}, ${end.x} ${end.y}`
              : `M ${start.x} ${start.y} L ${end.x} ${end.y}`;
            const only = l.kinds.size === 1 ? [...l.kinds.keys()][0] : null;
            const total = [...l.kinds.values()].reduce((s, v) => s + v, 0);
            const lit = !near || (near.has(l.from) && near.has(l.to) && (l.from === hovered || l.to === hovered));
            return (
              <path
                key={`${l.from}>${l.to}`}
                d={d}
                fill="none"
                stroke={only ? COLOR[only] : '#94a3b8'}
                strokeWidth={Math.min(1 + Math.log2(total), 4)}
                markerEnd={`url(#arrow-${only ?? 'mixed'})`}
                opacity={lit ? 0.85 : 0.08}
              >
                <title>
                  {`${basename(l.from)} → ${basename(l.to)}\n`}
                  {[...l.kinds].map(([k, n]) => `${KINDS.find((x) => x.kind === k)!.label}: ${n}`).join('\n')}
                </title>
              </path>
            );
          })}
          {picture.files.map((f) => {
            const b = picture.boxes.get(f.file_path)!;
            const dim = near && !near.has(f.file_path);
            return (
              <g
                key={f.id}
                transform={`translate(${b.x - b.w / 2}, ${b.y - b.h / 2})`}
                onMouseEnter={() => setHovered(f.file_path)}
                onMouseLeave={() => setHovered(null)}
                onClick={() => onSelect(f.file_path)}
                onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && onSelect(f.file_path)}
                tabIndex={0}
                role="button"
                aria-label={`Open ${f.file_path}`}
                className="cursor-pointer focus:outline-none"
                opacity={dim ? 0.25 : 1}
              >
                <title>{f.file_path}</title>
                <rect
                  width={b.w}
                  height={b.h}
                  rx={7}
                  fill={LANGUAGE_FILL[f.language] ?? '#1e293b'}
                  stroke={hovered === f.file_path ? '#c4b5fd' : LANGUAGE_STROKE[f.language] ?? '#64748b'}
                  strokeWidth={hovered === f.file_path ? 2 : 1}
                  strokeDasharray={f.is_test ? '4 3' : undefined}
                />
                <text x={b.w / 2} y={13} textAnchor="middle" fontSize={11} fontFamily="ui-monospace, monospace" fill="#f1f5f9">
                  {shorten(basename(f.file_path), 28)}
                </text>
                <text x={b.w / 2} y={25} textAnchor="middle" fontSize={8.5} fontFamily="ui-monospace, monospace" fill="#94a3b8">
                  {folderLabel(f.file_path)}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
};

const ROW = 30;
const EXT_ROW = 40;
const COL_W = 250;

/**
 * Inside one file: its classes and functions in the middle, the code elsewhere
 * that uses them on the left, and the code elsewhere they use on the right.
 */
const FileDetail = ({
  file,
  nodes,
  edges,
  byId,
  onBack,
  onSelectFile,
  onOpenSource,
}: {
  file: string;
  nodes: GraphNode[];
  edges: GraphEdge[];
  byId: Map<string, GraphNode>;
  onBack: () => void;
  onSelectFile: (file: string) => void;
  onOpenSource: (source: string) => void;
}) => {
  const [hovered, setHovered] = useState<string | null>(null);

  const picture = useMemo(() => {
    const inFile = (id: string) => byId.get(id)?.file_path === file;
    const touching = edges.filter((e) => inFile(e.source_id) || inFile(e.target_id));
    const fileNode = nodes.find((n) => n.kind === 'file' && n.file_path === file);
    // The file node stands for its top-level code; only show it when that code has dependencies.
    const middle = nodes.filter(
      (n) => n.file_path === file && (n.kind !== 'file' || touching.some((e) => e.source_id === n.id || e.target_id === n.id))
    );
    const order = (a: GraphNode, b: GraphNode) => a.file_path.localeCompare(b.file_path) || a.start_line - b.start_line;
    const unique = (ids: string[]) => [...new Set(ids)].map((id) => byId.get(id)!).filter(Boolean).sort(order);
    const left = unique(touching.filter((e) => !inFile(e.source_id)).map((e) => e.source_id));
    const right = unique(touching.filter((e) => !inFile(e.target_id)).map((e) => e.target_id));

    const xs = { left: 10, middle: COL_W + 130, right: 2 * COL_W + 260 };
    const top = 34;
    const boxes = new Map<string, Box & { side: 'left' | 'middle' | 'right' }>();
    left.forEach((n, i) => boxes.set(n.id, { id: n.id, side: 'left', x: xs.left + COL_W / 2, y: top + i * EXT_ROW + EXT_ROW / 2, w: COL_W, h: EXT_ROW - 8 }));
    middle.forEach((n, i) => {
      const indent = n.kind === 'method' && n.parent_id && byId.get(n.parent_id)?.kind === 'class' ? 16 : 0;
      boxes.set(n.id, { id: n.id, side: 'middle', x: xs.middle + indent + (COL_W - indent) / 2, y: top + i * ROW + ROW / 2, w: COL_W - indent, h: ROW - 6 });
    });
    right.forEach((n, i) => boxes.set(n.id, { id: n.id, side: 'right', x: xs.right + COL_W / 2, y: top + i * EXT_ROW + EXT_ROW / 2, w: COL_W, h: EXT_ROW - 8 }));
    const height = top + Math.max(left.length * EXT_ROW, middle.length * ROW, right.length * EXT_ROW, ROW) + 16;
    return { fileNode, touching, middle, left, right, boxes, xs, height, width: xs.right + COL_W + 10 };
  }, [file, nodes, edges, byId]);

  const lit = (e: GraphEdge) => !hovered || e.source_id === hovered || e.target_id === hovered;

  const path = (e: GraphEdge) => {
    const a = picture.boxes.get(e.source_id);
    const b = picture.boxes.get(e.target_id);
    if (!a || !b) return null;
    if (a.side === 'middle' && b.side === 'middle') {
      // Inside the file: a loop on the right-hand side of the middle column.
      const x = picture.xs.middle + COL_W;
      const bulge = 24 + Math.min(Math.abs(a.y - b.y) * 0.25, 70);
      return `M ${x} ${a.y} C ${x + bulge} ${a.y}, ${x + bulge} ${b.y}, ${x + 2} ${b.y}`;
    }
    const x1 = a.x + a.w / 2;
    const x2 = b.x - b.w / 2;
    const mid = (x1 + x2) / 2;
    return `M ${x1} ${a.y} C ${mid} ${a.y}, ${mid} ${b.y}, ${x2 - 2} ${b.y}`;
  };

  const box = (n: GraphNode) => {
    const b = picture.boxes.get(n.id)!;
    const outside = b.side !== 'middle';
    const open = () => (outside ? onSelectFile(n.file_path) : onOpenSource(`${n.file_path}:${n.start_line}-${n.end_line}`));
    const strong = hovered === n.id;
    return (
      <g
        key={n.id}
        transform={`translate(${b.x - b.w / 2}, ${b.y - b.h / 2})`}
        onMouseEnter={() => setHovered(n.id)}
        onMouseLeave={() => setHovered(null)}
        onClick={open}
        onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && open()}
        tabIndex={0}
        role="button"
        aria-label={outside ? `Go to ${n.file_path}` : `Open ${entityLabel(n, true)} in File Explorer`}
        className="cursor-pointer focus:outline-none"
      >
        <title>{`${n.kind} ${n.qualified_name}\n${n.file_path}:${n.start_line}-${n.end_line}\n${outside ? 'Click to go to this file' : 'Click to open the code in File Explorer'}`}</title>
        <rect
          width={b.w}
          height={b.h}
          rx={6}
          fill={n.kind === 'class' ? '#1e1b4b' : '#0f172a'}
          stroke={strong ? '#c4b5fd' : n.kind === 'class' ? '#6d28d9' : '#334155'}
          strokeWidth={strong ? 2 : 1}
          strokeDasharray={n.is_test ? '4 3' : undefined}
        />
        <text x={8} y={outside ? 14 : b.h / 2 + 4} fontSize={11} fontFamily="ui-monospace, monospace" fill="#f1f5f9" fontWeight={n.kind === 'class' ? 600 : 400}>
          {shorten(entityLabel(n, outside), 34)}
        </text>
        {outside && (
          <text x={8} y={27} fontSize={9} fontFamily="ui-monospace, monospace" fill="#94a3b8">
            {shorten(`${basename(n.file_path)}:${n.start_line}`, 38)}
          </text>
        )}
        {!outside && (
          <text x={b.w - 8} y={b.h / 2 + 4} textAnchor="end" fontSize={9} fontFamily="ui-monospace, monospace" fill="#64748b">
            {n.kind === 'file' ? '' : n.kind}
          </text>
        )}
      </g>
    );
  };

  return (
    <div className={`${CARD} p-4 space-y-3`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={onBack}
            className="px-2.5 py-1 rounded-md border border-slate-700 text-[11px] text-slate-200 hover:bg-slate-800 flex items-center gap-1 shrink-0"
          >
            <ArrowLeft className="w-3.5 h-3.5" /> All files
          </button>
          <span className="font-mono text-xs text-white truncate">{file}</span>
        </div>
        <button
          type="button"
          onClick={() => onOpenSource(file)}
          className="px-2.5 py-1 rounded-md border border-slate-700 text-[11px] text-slate-200 hover:bg-slate-800 flex items-center gap-1"
        >
          <FileCode2 className="w-3.5 h-3.5" /> Open file
        </button>
      </div>
      {picture.middle.length === 0 ? (
        <p className="text-sm text-slate-300">No classes or functions were found in this file.</p>
      ) : (
        <div className="overflow-auto">
          <svg viewBox={`0 0 ${picture.width} ${picture.height}`} width={picture.width} height={picture.height} className="max-w-none" role="img" aria-label={`Dependencies of ${file}`}>
            <Arrowheads />
            <text x={picture.xs.left} y={16} fontSize={10} fill="#94a3b8" fontWeight={600} letterSpacing="0.06em">
              USED BY ({picture.left.length})
            </text>
            <text x={picture.xs.middle} y={16} fontSize={10} fill="#94a3b8" fontWeight={600} letterSpacing="0.06em">
              IN {shorten(basename(file).toUpperCase(), 30)}
            </text>
            <text x={picture.xs.right} y={16} fontSize={10} fill="#94a3b8" fontWeight={600} letterSpacing="0.06em">
              USES ({picture.right.length})
            </text>
            {picture.touching.map((e) => {
              const d = path(e);
              if (!d) return null;
              return (
                <path
                  key={`${e.source_id}>${e.target_id}>${e.kind}`}
                  d={d}
                  fill="none"
                  stroke={COLOR[e.kind]}
                  strokeWidth={lit(e) && hovered ? 2 : 1.3}
                  opacity={lit(e) ? 0.85 : 0.07}
                  markerEnd={`url(#arrow-${e.kind})`}
                >
                  <title>
                    {`${entityLabel(byId.get(e.source_id)!, true)} ${KINDS.find((k) => k.kind === e.kind)!.label} ${entityLabel(byId.get(e.target_id)!, true)}`}
                    {e.lines.length ? `\nline ${e.lines.join(', ')}` : ''}
                  </title>
                </path>
              );
            })}
            {picture.left.map(box)}
            {picture.middle.map(box)}
            {picture.right.map(box)}
          </svg>
        </div>
      )}
    </div>
  );
};
