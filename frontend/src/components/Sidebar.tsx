'use client';

import React from 'react';
import {
  LayoutDashboard,
  FolderGit2,
  MessageSquareCode,
  Cpu,
  Workflow,
  Network,
  WifiOff,
  RotateCw,
} from 'lucide-react';
import { BackendHealth, ViewMode } from '@/types';

interface SidebarProps {
  currentView: ViewMode;
  onViewChange: (view: ViewMode) => void;
  backendHealth: BackendHealth;
  onRefreshHealth: () => void;
  projectCount: number;
}

export const Sidebar: React.FC<SidebarProps> = ({
  currentView,
  onViewChange,
  backendHealth,
  onRefreshHealth,
  projectCount,
}) => {
  const navItems = [
    {
      id: 'dashboard' as ViewMode,
      label: 'Dashboard',
      icon: LayoutDashboard,
      badge: null,
    },
    {
      id: 'explorer' as ViewMode,
      label: 'Projects & Files',
      icon: FolderGit2,
      badge: projectCount.toString(),
    },
    {
      id: 'chat' as ViewMode,
      label: 'AI Assistant',
      icon: MessageSquareCode,
      badge: 'Q&A',
    },
    {
      id: 'graph' as ViewMode,
      label: 'Dependency Graph',
      icon: Network,
      badge: null,
    },
    {
      id: 'impact' as ViewMode,
      label: 'Impact Analysis',
      icon: Workflow,
      badge: null,
    },
  ];

  return (
    <aside className="w-64 bg-[#0d1322] border-r border-slate-800/80 flex flex-col h-screen shrink-0 select-none">
      {/* Brand Header */}
      <div className="p-5 border-b border-slate-800/80">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-violet-600 to-blue-600 flex items-center justify-center shadow-md shadow-violet-900/30 text-white">
            <Cpu className="w-5 h-5 text-white" />
          </div>
          <div>
            <div className="flex items-center gap-1.5">
              <span className="font-bold text-base tracking-tight text-white">DevMind</span>
              <span className="text-violet-400 font-extrabold text-base">AI</span>
              <span className="text-[10px] uppercase font-semibold px-1.5 py-0.5 rounded bg-violet-950/80 border border-violet-800/50 text-violet-300">
                v1.0
              </span>
            </div>
            <p className="text-[11px] text-slate-400 font-medium">Codebase Intelligence</p>
          </div>
        </div>
      </div>

      {/* Navigation Links */}
      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        <div className="px-3 mb-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
          Navigation
        </div>
        {navItems.map((item) => {
          const Icon = item.icon;
          const isActive = currentView === item.id;
          return (
            <button
              key={item.id}
              onClick={() => onViewChange(item.id)}
              className={`w-full flex items-center justify-between px-3 py-2.5 rounded-lg text-sm font-medium ${
                isActive
                  ? 'bg-violet-600/15 text-violet-300 border border-violet-500/30 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/50'
              }`}
            >
              <div className="flex items-center gap-3">
                <Icon className={`w-4 h-4 ${isActive ? 'text-violet-400' : 'text-slate-400'}`} />
                <span>{item.label}</span>
              </div>
              {item.badge && (
                <span
                  className={`text-[11px] px-2 py-0.5 rounded-full font-medium ${
                    isActive
                      ? 'bg-violet-500/20 text-violet-300'
                      : 'bg-slate-800 text-slate-400'
                  }`}
                >
                  {item.badge}
                </span>
              )}
            </button>
          );
        })}

      </nav>

      {/* Only shown when the app cannot reach its server, so the user knows why nothing loads. */}
      {!backendHealth.connected && (
        <div className="p-3 border-t border-slate-800/80">
          <div className="rounded-lg bg-amber-950/40 border border-amber-800/50 p-2.5 space-y-1.5">
            <div className="flex items-center gap-2 text-xs font-medium text-amber-300">
              <WifiOff className="w-3.5 h-3.5 shrink-0" />
              <span>Can&apos;t reach the server</span>
            </div>
            <button
              type="button"
              onClick={onRefreshHealth}
              className="flex items-center gap-1.5 text-[11px] text-amber-200/80 hover:text-amber-100"
            >
              <RotateCw className="w-3 h-3" />
              <span>Try again</span>
            </button>
          </div>
        </div>
      )}
    </aside>
  );
};
