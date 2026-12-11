import { ChatMessage } from '@/types';

/** One saved conversation. Its messages are stored separately under messagesKey(id). */
export interface ChatMeta {
  id: string;
  title: string;
  projectId: string;
  projectName: string;
  updatedAt: number;
  /** Messages at the last save; a change moves the chat to the top. */
  messageCount?: number;
}

const INDEX_KEY = 'devmind.chats';
const MESSAGES_PREFIX = 'devmind.chat.';
export const NEW_CHAT_TITLE = 'New chat';

export const messagesKey = (chatId: string) => `${MESSAGES_PREFIX}${chatId}`;

export function newChatId(): string {
  return `c-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}

/** A chat is named after its first question. */
export function titleFrom(messages: ChatMessage[]): string {
  const first = messages.find((m) => m.role === 'user')?.content.replace(/\s+/g, ' ').trim();
  if (!first) return NEW_CHAT_TITLE;
  return first.length > 48 ? `${first.slice(0, 47)}…` : first;
}

export function loadMessages(chatId: string): ChatMessage[] | null {
  try {
    const saved = JSON.parse(localStorage.getItem(messagesKey(chatId)) || 'null');
    return Array.isArray(saved) && saved.length > 0 ? (saved as ChatMessage[]) : null;
  } catch {
    return null;
  }
}

export function saveChats(chats: ChatMeta[]): void {
  try {
    localStorage.setItem(INDEX_KEY, JSON.stringify(chats));
  } catch {
    // storage full or disabled: chats still work for this visit
  }
}

/**
 * Reads the chat list. Conversations saved by the earlier one-chat-per-project version
 * (stored under the project id) are turned into named chats the first time.
 */
export function loadChats(projectNames: Record<string, string>): ChatMeta[] {
  let chats: ChatMeta[] = [];
  try {
    const saved = JSON.parse(localStorage.getItem(INDEX_KEY) || '[]');
    if (Array.isArray(saved)) chats = saved;
  } catch {
    chats = [];
  }
  const known = new Set(chats.map((c) => c.id));
  let migrated = false;
  for (let i = 0; i < localStorage.length; i++) {
    const key = localStorage.key(i);
    if (!key?.startsWith(MESSAGES_PREFIX)) continue;
    const id = key.slice(MESSAGES_PREFIX.length);
    if (known.has(id) || !(id in projectNames)) continue;
    const messages = loadMessages(id);
    if (!messages || !messages.some((m) => m.role === 'user')) continue;
    chats.push({ id, title: titleFrom(messages), projectId: id, projectName: projectNames[id], updatedAt: 0 });
    migrated = true;
  }
  // Drop chats whose project no longer exists.
  const kept = chats.filter((c) => c.projectId in projectNames);
  if (migrated || kept.length !== chats.length) saveChats(kept);
  return kept.sort((a, b) => b.updatedAt - a.updatedAt);
}

export function deleteChatMessages(chatId: string): void {
  localStorage.removeItem(messagesKey(chatId));
}
