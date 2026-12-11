'use client';

import React from 'react';
import { MessagesSquare, Plus, Trash2 } from 'lucide-react';
import { ChatMeta } from '@/services/chatStore';

interface ChatListProps {
  chats: ChatMeta[];
  activeChatId: string | null;
  onSelect: (chat: ChatMeta) => void;
  onNewChat: () => void;
  onDelete: (chat: ChatMeta) => void;
  /** Project a new chat will be about; null disables the button. */
  newChatProjectName: string | null;
}

/** Saved conversations, newest first, each named after its first question. */
export const ChatList: React.FC<ChatListProps> = ({
  chats,
  activeChatId,
  onSelect,
  onNewChat,
  onDelete,
  newChatProjectName,
}) => (
  <div className="rounded-xl bg-[#0d1322] border border-slate-800/90 flex flex-col overflow-hidden shadow-sm lg:max-h-[calc(100vh-9rem)]">
    <div className="p-3 border-b border-slate-800/80 space-y-2.5">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
          <MessagesSquare className="w-3.5 h-3.5 text-violet-400" />
          <span>Chats</span>
        </span>
        <span className="text-[11px] font-mono text-slate-400">{chats.length}</span>
      </div>
      <button
        type="button"
        onClick={onNewChat}
        disabled={!newChatProjectName}
        title={newChatProjectName ? `New chat about ${newChatProjectName}` : 'Open a project first'}
        className="w-full flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-violet-600 hover:bg-violet-500 text-white disabled:opacity-40 disabled:hover:bg-violet-600"
      >
        <Plus className="w-3.5 h-3.5" />
        <span>New chat</span>
      </button>
      {newChatProjectName && (
        <p className="text-[11px] text-slate-400 text-center truncate">
          about <span className="font-mono text-slate-300">{newChatProjectName}</span>
        </p>
      )}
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
              <span className="block truncate font-mono text-[11px] text-slate-400 mt-0.5">{chat.projectName}</span>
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
