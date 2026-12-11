'use client';

import React from 'react';
import { FolderGit2, Loader2, Trash2, Upload } from 'lucide-react';
import { ProjectSummary } from '@/types';

interface ProjectSwitcherProps {
  title: string;
  projects: ProjectSummary[];
  activeProjectId: string | null;
  onSelect: (project: ProjectSummary) => void;
  /** Second line under each project name, e.g. the last chat message. */
  describe?: (project: ProjectSummary) => string;
  onDelete?: (project: ProjectSummary) => Promise<void>;
  onUploadNew: () => void;
}

/** Compact project list for the left side of the Projects & Files and AI Assistant pages. */
export const ProjectSwitcher: React.FC<ProjectSwitcherProps> = ({
  title,
  projects,
  activeProjectId,
  onSelect,
  describe,
  onDelete,
  onUploadNew,
}) => {
  const [deletingId, setDeletingId] = React.useState<string | null>(null);

  const handleDelete = async (project: ProjectSummary) => {
    if (!onDelete) return;
    const ok = window.confirm(
      `Delete "${project.name}"?\n\nThis permanently removes its uploaded files, search index, dependency graph and chat history. This cannot be undone.`
    );
    if (!ok) return;
    setDeletingId(project.id);
    try {
      await onDelete(project);
    } catch (err) {
      window.alert(`Could not delete "${project.name}": ${err instanceof Error ? err.message : 'unknown error'}`);
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="rounded-xl bg-[#0d1322] border border-slate-800/90 flex flex-col overflow-hidden shadow-sm lg:max-h-[calc(100vh-9rem)]">
      <div className="p-3 border-b border-slate-800/80 flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
          <FolderGit2 className="w-3.5 h-3.5 text-violet-400" />
          <span>{title}</span>
        </span>
        <span className="text-[11px] font-mono text-slate-400">{projects.length}</span>
      </div>

      <div className="flex-1 overflow-y-auto p-2 space-y-1">
        {projects.length === 0 && (
          <p className="px-2 py-6 text-center text-xs text-slate-400">No projects yet.</p>
        )}
        {projects.map((project) => {
          const active = project.id === activeProjectId;
          const subtitle = describe ? describe(project) : `${project.fileCount} files`;
          return (
            <div
              key={project.id}
              className={`group flex items-start gap-2 rounded-lg border px-2.5 py-2 ${
                active
                  ? 'bg-violet-600/15 border-violet-500/40'
                  : 'border-transparent hover:bg-slate-800/50'
              }`}
            >
              <button
                type="button"
                onClick={() => onSelect(project)}
                aria-current={active ? 'true' : undefined}
                className="flex-1 min-w-0 text-left"
              >
                <span className={`block truncate font-mono text-xs font-semibold ${active ? 'text-violet-200' : 'text-slate-200'}`}>
                  {project.name}
                </span>
                <span className="block truncate text-[11px] text-slate-400 mt-0.5">{subtitle}</span>
              </button>
              {onDelete && project.status !== 'sample' && (
                <button
                  type="button"
                  onClick={() => handleDelete(project)}
                  disabled={deletingId === project.id}
                  title={`Delete ${project.name}`}
                  aria-label={`Delete ${project.name}`}
                  className="shrink-0 p-1 rounded text-slate-500 opacity-0 group-hover:opacity-100 focus:opacity-100 hover:text-red-300 hover:bg-red-950/50 disabled:opacity-50"
                >
                  {deletingId === project.id ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Trash2 className="w-3.5 h-3.5" />}
                </button>
              )}
            </div>
          );
        })}
      </div>

      <div className="p-2 border-t border-slate-800/80">
        <button
          type="button"
          onClick={onUploadNew}
          className="w-full flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-slate-300 hover:text-white bg-slate-900 hover:bg-slate-800 border border-slate-800"
        >
          <Upload className="w-3.5 h-3.5" />
          <span>Upload new project</span>
        </button>
      </div>
    </div>
  );
};
