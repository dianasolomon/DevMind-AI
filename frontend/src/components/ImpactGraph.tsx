import React from 'react';
import { AffectedEntity, CodeEntity, ImpactLevel } from '@/types';

const NODE_W = 210;
const NODE_H = 44;
const GAP_X = 70;
const GAP_Y = 14;
const HEADER = 26;
const MAX_PER_COLUMN = 8;

const STROKE: Record<ImpactLevel, string> = { HIGH: '#fb7185', MEDIUM: '#fbbf24', LOW: '#64748b' };

const shorten = (text: string, max: number) => (text.length > max ? `${text.slice(0, max - 1)}…` : text);

interface Node {
  x: number;
  y: number;
  title: string;
  subtitle: string;
  stroke: string;
}

/** The changed code on the left, and one column of dependents per step to the right. */
export const ImpactGraph = ({ target, affected }: { target: CodeEntity; affected: AffectedEntity[] }) => {
  const lastHop = Math.max(...affected.map((a) => a.hops));
  const columns = Array.from({ length: lastHop }, (_, i) => affected.filter((a) => a.hops === i + 1));
  const rows = Math.max(...columns.map((c) => Math.min(c.length, MAX_PER_COLUMN)));
  const hasOverflow = columns.some((c) => c.length > MAX_PER_COLUMN);

  const bodyHeight = rows * (NODE_H + GAP_Y) - GAP_Y;
  const width = (lastHop + 1) * NODE_W + lastHop * GAP_X + 2;
  const height = HEADER + bodyHeight + (hasOverflow ? 24 : 4);
  const columnX = (hop: number) => 1 + hop * (NODE_W + GAP_X);

  const fileName = (e: CodeEntity) => `${e.file_path.split('/').pop()}:${e.start_line}`;
  const root: Node = {
    x: columnX(0),
    y: HEADER + (bodyHeight - NODE_H) / 2,
    title: target.name,
    subtitle: fileName(target),
    stroke: '#a78bfa',
  };
  const nodes = new Map<string, Node>();
  columns.forEach((column, i) => {
    const shown = column.slice(0, MAX_PER_COLUMN);
    const top = HEADER + (bodyHeight - (shown.length * (NODE_H + GAP_Y) - GAP_Y)) / 2;
    shown.forEach((a, row) =>
      nodes.set(a.id, {
        x: columnX(i + 1),
        y: top + row * (NODE_H + GAP_Y),
        title: a.qualified_name,
        subtitle: fileName(a),
        stroke: STROKE[a.level],
      })
    );
  });

  return (
    <div className="overflow-x-auto">
      <svg
        width={width}
        height={height}
        role="img"
        aria-label={`Dependency graph: ${affected.length} code entities depend on ${target.qualified_name}`}
      >
        {columns.map((column, i) => (
          <g key={i} className="fill-slate-400 text-[11px]">
            <text x={columnX(i + 1)} y={14}>{i === 0 ? 'Direct' : `Indirect, ${i + 1} steps`}</text>
            {column.length > MAX_PER_COLUMN && (
              <text x={columnX(i + 1)} y={height - 6}>and {column.length - MAX_PER_COLUMN} more in the list below</text>
            )}
          </g>
        ))}
        <text x={columnX(0)} y={14} className="fill-slate-400 text-[11px]">Change</text>

        {affected.map((a) => {
          const to = nodes.get(a.id);
          // Direct dependents may point at a member of the selected class or file.
          const from = a.hops === 1 ? root : nodes.get(a.path[0].to_id);
          if (!to || !from) return null;
          const [x1, y1, x2, y2] = [from.x + NODE_W, from.y + NODE_H / 2, to.x, to.y + NODE_H / 2];
          const mid = (x1 + x2) / 2;
          return (
            <path
              key={a.id}
              d={`M${x1},${y1} C${mid},${y1} ${mid},${y2} ${x2},${y2}`}
              fill="none"
              stroke="#64748b"
              strokeWidth={1.5}
              strokeDasharray={a.path[0].confidence < 0.6 ? '4 4' : undefined}
            />
          );
        })}

        {[root, ...nodes.values()].map((n, i) => (
          <g key={i}>
            <title>{`${n.title} (${n.subtitle})`}</title>
            <rect x={n.x} y={n.y} width={NODE_W} height={NODE_H} rx={8} fill="#111827" stroke={n.stroke} />
            <text x={n.x + 10} y={n.y + 18} className="fill-slate-100 font-mono text-[11px]">{shorten(n.title, 28)}</text>
            <text x={n.x + 10} y={n.y + 33} className="fill-slate-400 font-mono text-[10px]">{shorten(n.subtitle, 31)}</text>
          </g>
        ))}
      </svg>
    </div>
  );
};
