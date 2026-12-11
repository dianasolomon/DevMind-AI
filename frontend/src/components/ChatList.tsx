'use client';

import React, { useEffect, useRef, useState } from 'react';
import { ChevronDown, FolderGit2, MessagesSquare, Plus, Trash2 } from 'lucide-react';
import { ChatMeta } from '@/services/chatStore';
import { ProjectSummary } from '@/types';

interface ChatListProps {
  chats: ChatMeta[];
  activeChatId: string | null;
  onSelect: (chat: ChatMeta) => void;
  /** Starts a chat about the chosen project. */
  onNewChat: (project: ProjectSummary) => void;
  onDelete: (chat: ChatMeta) => void;
  /** Projects a new chat can be about. */
  projects: ProjectSummary[];
}

/** Saved conversations, newest first, each named after its first question. */
export const ChatList: React.FC<ChatListProps> = ({
  chats,
  activeChatId,
  onSelect,
  onNewChat,
  onDelete,
  projects,
}) => {
  // "New chat" asks which project the chat is about (straight away when there is only one).
  const [picking, setPicking] = useState(false);
  const pickerRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!picking) return;
    const close = (e: MouseEvent) => {
      if (!pickerRef.current?.contains(e.target as Node)) setPicking(false);
    };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [picking]);

  const handleNewChat = () => {
    if (projects.length === 1) onNewChat(projects[0]);
    else setPicking((open) => !open);
  };

  return (
  <div className="rounded-xl bg-[#0d1322] border border-slate-800/90 flex flex-col shadow-sm lg:max-h-[calc(100vh-9rem)]">
    <div className="p-3 border-b border-slate-800/80 space-y-2.5">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
          <MessagesSquare className="w-3.5 h-3.5 text-violet-400" />
          <span>Chats</span>
        </span>
        <span className="text-[11px] font-mono text-slate-400">{chats.length}</span>
      </div>
      <div ref={pickerRef} className="relative">
        <button
          type="button"
          onClick={handleNewChat}
          disabled={projects.length === 0}
          title={projects.length === 0 ? 'Upload a project first' : 'Start a new chat'}
          aria-expanded={projects.length > 1 ? picking : undefined}
          className="w-full flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-violet-600 hover:bg-violet-500 text-white disabled:opacity-40 disabled:hover:bg-violet-600"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>New chat</span>
          {projects.length > 1 && <ChevronDown className={`w-3.5 h-3.5 transition-transform ${picking ? 'rotate-180' : ''}`} />}
        </button>
        {picking && (
          <div className="absolute z-20 mt-1 w-full rounded-lg bg-[#111a2e] border border-slate-700 shadow-lg p-1">
            <p className="px-2 pt-1 pb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">About which project?</p>
            {projects.map((project) => (
              <button
                key={project.id}
                type="button"
                onClick={() => {
                  setPicking(false);
                  onNewChat(project);
                }}
                className="w-full flex items-center gap-2 px-2 py-1.5 rounded-md text-left text-xs text-slate-200 hover:bg-violet-600/20 hover:text-white"
              >
                <FolderGit2 className="w-3.5 h-3.5 text-violet-400 shrink-0" />
                <span className="truncate font-mono">{project.name}</span>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>

    <div className="flex-1 overflow-y-auto p-2 space-y-1">
      {chats.length === 0 && <p className="px-2 py-6 text-center text-xs text-slate-400">No chats yet.</p>}
      {chats.map((chat) => {
        const active = chat.id === activeChatId;
        return (
          <div
            key={chat.id}
            className={`group flex items-start gap-2 rounded-lg border px-2.5 py-2 ${
              active ? 'bg-violet-600/15 border-violet-500/40' : 'border-transparent hover:bg-slate-800/50'
            }`}
          >
            <button
              type="button"
              onClick={() => onSelect(chat)}
              aria-current={active ? 'true' : undefined}
              className="flex-1 min-w-0 text-left"
            >
              <span className={`block truncate text-xs font-medium ${active ? 'text-violet-200' : 'text-slate-200'}`}>
                {chat.title}
              </span>
              <span className="mt-1 inline-flex max-w-full items-center gap-1 rounded-full border border-slate-700/80 bg-slate-800/70 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                <FolderGit2 className="w-2.5 h-2.5 text-violet-400 shrink-0" />
                <span className="truncate">{chat.projectName}</span>
              </span>
            </button>
            <button
              type="button"
              onClick={() => {
                if (window.confirm(`Delete the chat "${chat.title}"?`)) onDelete(chat);
              }}
              title="Delete chat"
              aria-label={`Delete chat ${chat.title}`}
              className="shrink-0 p-1 rounded text-slate-500 opacity-0 group-hover:opacity-100 focus:opacity-100 hover:text-red-300 hover:bg-red-950/50"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  </div>
);
};
