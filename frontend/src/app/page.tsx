'use client';

import React, { useState, useEffect, useCallback } from 'react';
import { Sidebar } from '@/components/Sidebar';
import { Header } from '@/components/Header';
import { StatsGrid } from '@/components/StatsGrid';
import { UploadZone } from '@/components/UploadZone';
import { FileExplorer } from '@/components/FileExplorer';
import { AIChat } from '@/components/AIChat';
import { ChatList } from '@/components/ChatList';
import { ProjectSwitcher } from '@/components/ProjectSwitcher';
import {
  ChatMeta,
  NEW_CHAT_TITLE,
  deleteChatMessages,
  loadChats,
  newChatId,
  saveChats,
  titleFrom,
} from '@/services/chatStore';
import { ImpactView } from '@/components/ImpactView';
import { GraphView } from '@/components/GraphView';
import { RecentProjects } from '@/components/RecentProjects';
import { SettingsView } from '@/components/SettingsView';
import { apiService, ApiServiceError } from '@/services/api';
import { buildFileTree } from '@/services/fileTree';
import { 
  SAMPLE_PROJECT, 
  SAMPLE_FILE_TREE, 
  SAMPLE_PROJECT_STATS, 
  SAMPLE_RECENT_PROJECTS
} from '@/data/sampleCodebase';

const ACTIVE_PROJECT_KEY = 'devmind.activeProjectId';
const ACTIVE_CHAT_KEY = 'devmind.activeChatId';

const STATUS: Record<BackendProject['status'], ProjectSummary['status']> = {
  READY: 'indexed', UPLOADED: 'indexing', INDEXING: 'indexing', FAILED: 'error',
};

/** A project from GET /api/projects, in the shape the dashboard lists. */
function toProjectSummary(p: BackendProject): ProjectSummary {
  return {
    id: p.projectId,
    name: p.name,
    description: p.errorMessage || 'Uploaded codebase archive processed by DevMind backend',
    uploadedAt: p.createdAt ? p.createdAt.replace('T', ' ').slice(0, 16) : '',
    fileCount: p.fileCount ?? 0,
    totalSize: '',
    status: STATUS[p.status] ?? 'indexed',
    primaryLanguage: 'Codebase',
    tags: [],
  };
}

const EMPTY_STATS: ProjectStats = {
  totalProjects: 0,
  indexedFiles: 0,
  aiQueriesAnswered: 0,
  tokensProcessed: '0',
  storageUsed: '0 KB',
};
import { 
  BackendHealth,
  BackendProject,
  ChatMessage,
  FileNode, 
  ProjectStats, 
  ProjectSummary, 
  SourceFocus,
  ViewMode 
} from '@/types';
import { 
  Sparkles, 
  ArrowRight, 
  FolderGit2, 
  Code2, 
  MessageSquareCode, 
  ShieldCheck, 
  UploadCloud,
  CheckCircle2
} from 'lucide-react';

export default function Home() {
  const [currentView, setCurrentView] = useState<ViewMode>('dashboard');
  // Start empty: only real uploads are shown. Sample data appears only after "Load Demo".
  const [activeProject, setActiveProject] = useState<ProjectSummary | null>(null);
  const [fileTree, setFileTree] = useState<FileNode | null>(null);
  const [isDemoData, setIsDemoData] = useState<boolean>(false);
  const [stats, setStats] = useState<ProjectStats>(EMPTY_STATS);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [chatInitialQuery, setChatInitialQuery] = useState<string>('');
  const [resetKey, setResetKey] = useState<number>(0);
  const [hasSelectedFile, setHasSelectedFile] = useState<boolean>(false);
  const [sourceFocus, setSourceFocus] = useState<SourceFocus | null>(null);
  // Saved chats (newest first) and the one shown in AI Assistant.
  const [chats, setChats] = useState<ChatMeta[]>([]);
  const [activeChatId, setActiveChatId] = useState<string | null>(null);
  const [chatsLoaded, setChatsLoaded] = useState(false);
  
  const [backendHealth, setBackendHealth] = useState<BackendHealth>({
    connected: false,
    endpoint: apiService.getBaseUrl(),
    message: 'Checking connectivity...',
  });

  const checkHealth = useCallback(async () => {
    const health = await apiService.checkHealth();
    setBackendHealth(health);
  }, []);

  useEffect(() => {
    checkHealth();
  }, [checkHealth]);

  /** Shows the uploaded project's real files in the explorer. */
  const loadFileTree = async (project: ProjectSummary) => {
    setFileTree(null);
    try {
      const { files } = await apiService.listFiles(project.id);
      setFileTree(buildFileTree(project.name, files));
    } catch {
      setFileTree(null);
    }
  };

  // After a page reload, show the projects the backend already has and reopen the
  // project that was open before.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      let backendProjects: BackendProject[];
      try {
        backendProjects = await apiService.listProjects();
      } catch {
        return; // backend offline: keep the empty start screen
      }
      if (cancelled || backendProjects.length === 0) return;
      const restored = backendProjects
        .map(toProjectSummary)
        .sort((a, b) => (b.uploadedAt > a.uploadedAt ? 1 : -1));
      setProjects(restored);
      const savedChats = loadChats(Object.fromEntries(restored.map((p) => [p.id, p.name])));
      setChats(savedChats);
      setChatsLoaded(true);
      const lastId = localStorage.getItem(ACTIVE_PROJECT_KEY);
      const last = restored.find((p) => p.id === lastId);
      if (last) {
        await loadFileTree(last);
        if (cancelled) return;
        setActiveProject(last);
        setIsDemoData(false);
        const lastChatId = localStorage.getItem(ACTIVE_CHAT_KEY);
        const lastChat =
          savedChats.find((c) => c.id === lastChatId && c.projectId === last.id) ??
          savedChats.find((c) => c.projectId === last.id);
        if (lastChat) setActiveChatId(lastChat.id);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []); // runs once on page load

  // Remember the open project so a reload can reopen it. It is only forgotten when the
  // user clears it (handleClearProject), not during the empty first render after a reload.
  useEffect(() => {
    if (activeProject && !isDemoData) {
      localStorage.setItem(ACTIVE_PROJECT_KEY, activeProject.id);
    }
  }, [activeProject, isDemoData]);

  // Keep the chat list and the open chat saved.
  useEffect(() => {
    if (chatsLoaded) saveChats(chats);
  }, [chats, chatsLoaded]);
  useEffect(() => {
    if (activeChatId) localStorage.setItem(ACTIVE_CHAT_KEY, activeChatId);
  }, [activeChatId]);

  /** Starts a chat about a project, reusing an unused "New chat" for it if there is one. */
  const startChat = (project: ProjectSummary) => {
    const unused = chats.find((c) => c.projectId === project.id && c.title === NEW_CHAT_TITLE);
    if (unused) {
      setActiveChatId(unused.id);
      return;
    }
    const chat: ChatMeta = {
      id: newChatId(),
      title: NEW_CHAT_TITLE,
      projectId: project.id,
      projectName: project.name,
      updatedAt: Date.now(),
    };
    setChats((prev) => [chat, ...prev]);
    setActiveChatId(chat.id);
  };

  /** Makes sure the open chat is about this project: its latest chat, or a new one. */
  const openChatFor = (project: ProjectSummary) => {
    if (project.status === 'sample') return;
    const current = chats.find((c) => c.id === activeChatId);
    if (current?.projectId === project.id) return;
    const latest = chats.find((c) => c.projectId === project.id);
    if (latest) setActiveChatId(latest.id);
    else startChat(project);
  };

  /** Called by AIChat after each save: names the chat after its first question. */
  const handleMessagesSaved = useCallback((chatId: string, messages: ChatMessage[]) => {
    if (!messages.some((m) => m.role === 'user')) return;
    const title = titleFrom(messages);
    setChats((prev) => {
      const chat = prev.find((c) => c.id === chatId);
      if (!chat) return prev;
      if (chat.title === title && chat.messageCount === messages.length) return prev;
      const updated = { ...chat, title, updatedAt: Date.now(), messageCount: messages.length };
      return [updated, ...prev.filter((c) => c.id !== chatId)];
    });
  }, []);

  const handleSelectChat = (chat: ChatMeta) => {
    setActiveChatId(chat.id);
    if (activeProject?.id !== chat.projectId) {
      const project = projects.find((p) => p.id === chat.projectId);
      if (project) selectProject(project);
    }
  };

  const handleDeleteChat = (chat: ChatMeta) => {
    deleteChatMessages(chat.id);
    const rest = chats.filter((c) => c.id !== chat.id);
    setChats(rest);
    if (activeChatId === chat.id) {
      const next = rest.find((c) => c.projectId === chat.projectId);
      setActiveChatId(next ? next.id : null);
      if (!next) localStorage.removeItem(ACTIVE_CHAT_KEY);
    }
  };

  const handleLoadDemo = () => {
    setActiveProject(SAMPLE_PROJECT);
    setFileTree(SAMPLE_FILE_TREE);
    setIsDemoData(true);
    setProjects(SAMPLE_RECENT_PROJECTS);
    setStats(SAMPLE_PROJECT_STATS);
    setChatInitialQuery('');
    setHasSelectedFile(false);
    setResetKey((prev) => prev + 1);
  };

  const handleClearProject = () => {
    localStorage.removeItem(ACTIVE_PROJECT_KEY);
    setActiveProject(null);
    setFileTree(null);
    setIsDemoData(false);
    setChatInitialQuery('');
    setHasSelectedFile(false);
    setResetKey((prev) => prev + 1);
  };

  const handleProjectUploaded = async (newProject: ProjectSummary) => {
    // Load the files first, then switch view once, so the explorer never flashes empty.
    await loadFileTree(newProject);
    setActiveProject(newProject);
    setProjects((prev) => [newProject, ...prev]);
    setIsDemoData(false);
    setHasSelectedFile(false);
    setCurrentView('explorer');
  };

  const handleDeleteProject = async (project: ProjectSummary) => {
    try {
      await apiService.deleteProject(project.id);
    } catch (err) {
      // Sample projects only exist in the browser, so the backend does not know them.
      if (!(err instanceof ApiServiceError && err.statusCode === 404)) throw err;
    }
    const gone = chats.filter((c) => c.projectId === project.id);
    gone.forEach((c) => deleteChatMessages(c.id));
    setChats((prev) => prev.filter((c) => c.projectId !== project.id));
    if (gone.some((c) => c.id === activeChatId)) setActiveChatId(null);
    setProjects((prev) => prev.filter((p) => p.id !== project.id));
    if (activeProject?.id === project.id) handleClearProject();
  };

  /** Opens a chat source such as "shop-demo/src/A.java:14-16" in File Explorer. */
  const handleOpenSource = (source: string) => {
    const match = source.match(/^(.*):(\d+)-(\d+)$/);
    setSourceFocus({
      path: match ? match[1] : source,
      startLine: match ? Number(match[2]) : 0,
      endLine: match ? Number(match[3]) : 0,
      nonce: Date.now(),
    });
    setCurrentView('explorer');
  };

  const handleAskAboutProject = () => {
    if (activeProject) openChatFor(activeProject);
    setChatInitialQuery('');
    setCurrentView('chat');
  };

  const handleAskAboutFile = (filePath: string) => {
    if (activeProject) openChatFor(activeProject);
    setChatInitialQuery(`Explain the logic and architecture of ${filePath}`);
    setCurrentView('chat');
  };

  const handleSelectRecentProject = (project: ProjectSummary, targetView: 'explorer' | 'chat' | 'graph') => {
    selectProject(project);
    if (targetView === 'chat') openChatFor(project);
    setCurrentView(targetView);
  };

  /** Opens a project (its files, and the project chats are asked about). */
  const selectProject = (project: ProjectSummary) => {
    setActiveProject(project);
    if (project.id === SAMPLE_PROJECT.id) {
      setFileTree(SAMPLE_FILE_TREE);
      setIsDemoData(true);
    } else if (project.status !== 'sample') {
      setIsDemoData(false);
      loadFileTree(project);
    }
  };

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[#090d16] text-slate-100 font-sans">
      {/* Fixed Sidebar */}
      <Sidebar
        currentView={currentView}
        onViewChange={(view) => {
          if (view !== 'chat') setChatInitialQuery('');
          if (view === 'chat' && activeProject) openChatFor(activeProject);
          setCurrentView(view);
        }}
        backendHealth={backendHealth}
        onRefreshHealth={checkHealth}
        projectCount={projects.length}
      />

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col h-screen overflow-hidden bg-[#090d16]">
        {/* Top Navbar */}
        <Header
          currentView={currentView}
          activeProject={activeProject}
          backendHealth={backendHealth}
          onLoadDemoProject={handleLoadDemo}
          onClearProject={handleClearProject}
          onOpenSettings={() => setCurrentView('settings')}
          canReset={Boolean(activeProject || hasSelectedFile || isDemoData)}
        />

        {/* Scrollable View Container */}
        <main className="flex-1 overflow-y-auto p-6 md:p-8 space-y-6">
          {/* VIEW: DASHBOARD */}
          {currentView === 'dashboard' && (
            <div className="space-y-6 max-w-7xl mx-auto">
              {/* Welcome Banner */}
              <div className="rounded-2xl bg-gradient-to-r from-violet-950/40 via-blue-950/20 to-slate-900 border border-violet-800/40 p-6 md:p-8 relative overflow-hidden shadow-sm">
                <div className="relative z-10 max-w-2xl space-y-2">
                  <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full bg-violet-600/20 border border-violet-500/40 text-violet-300 text-xs font-semibold">
                    <Sparkles className="w-3.5 h-3.5 text-violet-400" />
                    <span>DevMind AI • College Mini Project Prototype</span>
                  </div>
                  <h1 className="text-2xl md:text-3xl font-bold tracking-tight text-white">
                    Understand Complex Codebases in Seconds
                  </h1>
                  <p className="text-xs md:text-sm text-slate-300 leading-relaxed">
                    Upload any zipped software repository to extract file hierarchies, map architectural dependencies, and query codebase logic with contextual intelligence.
                  </p>
                  
                  <div className="pt-2 flex flex-wrap gap-3">
                    <button
                      onClick={() => setCurrentView('explorer')}
                      className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold bg-violet-600 hover:bg-violet-500 text-white transition-all shadow-md shadow-violet-900/30"
                    >
                      <Code2 className="w-4 h-4" />
                      <span>Explore Active Codebase</span>
                      <ArrowRight className="w-3.5 h-3.5" />
                    </button>
                    <button
                      onClick={() => setCurrentView('chat')}
                      className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold bg-slate-900 hover:bg-slate-800 border border-slate-700/80 text-slate-200 transition-all"
                    >
                      <MessageSquareCode className="w-4 h-4 text-violet-400" />
                      <span>Ask AI Assistant</span>
                    </button>
                  </div>
                </div>

                {/* Subtle decorative background graphic */}
                <div className="absolute right-0 top-0 bottom-0 w-1/3 opacity-10 bg-gradient-to-l from-violet-500 to-transparent pointer-events-none" />
              </div>

              {/* Statistics Grid */}
              <div className="space-y-2">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400 px-1">
                  System Metrics & Vectors
                </h2>
                <StatsGrid stats={stats} />
              </div>

              {/* Upload Zone */}
              <UploadZone
                key={`upload-${resetKey}`}
                resetSignal={resetKey}
                onFileChange={setHasSelectedFile}
                onProjectUploaded={handleProjectUploaded}
                onLoadDemoRequested={handleLoadDemo}
              />

              {/* Recent Projects Table */}
              <RecentProjects
                projects={projects}
                onSelectProject={handleSelectRecentProject}
                onLoadDemoProject={handleLoadDemo}
                onDeleteProject={handleDeleteProject}
              />
            </div>
          )}

          {/* VIEW: PROJECTS & FILES (project list + file explorer on one page) */}
          {(currentView === 'explorer' || currentView === 'projects') && (
            <div className="max-w-[1500px] mx-auto grid grid-cols-1 lg:grid-cols-[250px_1fr] gap-4 items-start">
              <ProjectSwitcher
                title="Projects"
                projects={projects}
                activeProjectId={activeProject?.id ?? null}
                onSelect={(project) => handleSelectRecentProject(project, 'explorer')}
                onDelete={handleDeleteProject}
                onUploadNew={() => setCurrentView('dashboard')}
              />
              <FileExplorer
                key={`explorer-${resetKey}-${activeProject?.id ?? 'none'}-${sourceFocus?.nonce ?? 0}`}
                resetSignal={resetKey}
                focus={sourceFocus}
                project={activeProject}
                fileTree={fileTree}
                isDemoData={isDemoData}
                onAskAboutFile={handleAskAboutFile}
                onAskAboutProject={handleAskAboutProject}
                onViewGraph={() => setCurrentView('graph')}
                onLoadDemoProject={handleLoadDemo}
              />
            </div>
          )}

          {/* VIEW: AI ASSISTANT CHAT */}
          {/* Kept mounted while hidden, so the conversation survives opening a cited
              source in File Explorer. Each chat is saved and listed on the left. */}
          {(
            <div className={`max-w-[1400px] mx-auto grid grid-cols-1 lg:grid-cols-[250px_1fr] gap-4 items-start ${currentView === 'chat' ? '' : 'hidden'}`}>
              <ChatList
                chats={chats.filter((c) => c.title !== NEW_CHAT_TITLE || c.id === activeChatId)}
                activeChatId={activeChatId}
                onSelect={handleSelectChat}
                onNewChat={() => activeProject && startChat(activeProject)}
                onDelete={handleDeleteChat}
                newChatProjectName={activeProject && !isDemoData ? activeProject.name : null}
              />
              <AIChat
                key={`chat-${resetKey}-${activeChatId ?? 'none'}`}
                resetSignal={resetKey}
                activeProject={activeProject}
                chatId={activeChatId}
                onSelectFile={handleOpenSource}
                onMessagesSaved={handleMessagesSaved}
                initialQuery={chatInitialQuery}
              />
            </div>
          )}

          {/* VIEW: WHOLE-PROJECT DEPENDENCY GRAPH */}
          {currentView === 'graph' && (
            <div className="max-w-[1500px] mx-auto">
              <GraphView
                project={isDemoData ? null : activeProject}
                projects={projects}
                onSelectProject={(project) => handleSelectRecentProject(project, 'graph')}
                onOpenSource={handleOpenSource}
              />
            </div>
          )}

          {/* VIEW: CHANGE IMPACT ANALYSIS */}
          {currentView === 'impact' && (
            <div className="max-w-7xl mx-auto">
              <ImpactView activeProjectId={activeProject?.id ?? null} />
            </div>
          )}

          {/* VIEW: SETTINGS */}
          {currentView === 'settings' && (
            <SettingsView
              backendHealth={backendHealth}
              onRefreshHealth={checkHealth}
            />
          )}
        </main>
      </div>
    </div>
  );
}
