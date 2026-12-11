'use client';

import React from 'react';
import { FolderGit2 } from 'lucide-react';
import { ProjectSummary, ViewMode } from '@/types';

interface HeaderProps {
  currentView: ViewMode;
  activeProject: ProjectSummary | null;
}

export const Header: React.FC<HeaderProps> = ({
  currentView,
  activeProject,
}) => {
  const getViewTitle = () => {
    switch (currentView) {
      case 'dashboard':
        return { title: 'Dashboard Overview', subtitle: 'Monitor codebase metrics and ingest new project repositories' };
      case 'projects':
        return { title: 'Indexed Repositories', subtitle: 'Manage software codebases and vector indexes' };
      case 'explorer':
        return { title: 'Projects & Files', subtitle: 'Switch projects and browse their files and code' };
      case 'chat':
        return { title: 'AI Codebase Assistant', subtitle: 'Ask architectural questions and query codebase logic' };
      case 'graph':
        return { title: 'Dependency Graph', subtitle: 'How the files, classes and functions of a project depend on each other' };
      case 'impact':
        return { title: 'Change Impact Analysis', subtitle: 'See what could be affected before you modify a function' };
      default:
        return { title: 'DevMind AI', subtitle: 'AI Codebase Understanding Assistant' };
    }
  };

  const viewInfo = getViewTitle();

  return (
    <header className="h-16 border-b border-slate-800/80 bg-[#0b101c]/90 backdrop-blur-md px-6 flex items-center justify-between shrink-0 sticky top-0 z-20">
      {/* Title & Breadcrumbs */}
      <div>
        <div className="flex items-center gap-2">
          <h1 className="text-base font-semibold text-white tracking-tight">
            {viewInfo.title}
          </h1>
          {activeProject && (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-violet-950/80 border border-violet-800/60 text-violet-300">
              <FolderGit2 className="w-3 h-3 text-violet-400" />
              <span>{activeProject.name}</span>
              {activeProject.status === 'sample' && (
                <span className="text-[10px] uppercase font-bold text-amber-400 bg-amber-950/80 px-1 rounded">
                  Demo
                </span>
              )}
            </span>
          )}
        </div>
        <p className="text-xs text-slate-400 hidden sm:block">
          {viewInfo.subtitle}
        </p>
      </div>

    </header>
  );
};
