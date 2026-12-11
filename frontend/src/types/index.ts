export type ViewMode = 'dashboard' | 'projects' | 'explorer' | 'chat' | 'impact' | 'graph' | 'settings';

export interface FileNode {
  id: string;
  name: string;
  path: string;
  type: 'file' | 'directory';
  size?: number;
  language?: string;
  children?: FileNode[];
  content?: string;
  lineCount?: number;
}

export interface ProjectSummary {
  id: string;
  name: string;
  description: string;
  uploadedAt: string;
  fileCount: number;
  totalSize: string;
  status: 'indexed' | 'indexing' | 'error' | 'sample';
  primaryLanguage: string;
  branch?: string;
  gitCommit?: string;
  tags: string[];
}

export interface ProjectStats {
  totalProjects: number;
  indexedFiles: number;
  aiQueriesAnswered: number;
  tokensProcessed: string;
  storageUsed: string;
}

/** A cited source, opened in File Explorer with its lines highlighted. */
export interface SourceFocus {
  path: string;
  startLine: number;
  endLine: number;
  /** Changes on every click, so clicking the same source again re-opens it. */
  nonce: number;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  timestamp: string;
  isDemoSimulation?: boolean;
  relatedFiles?: string[];
  latencyMs?: number;
}

export interface UploadProgressState {
  file: File | null;
  status: 'idle' | 'validating' | 'uploading' | 'completed' | 'error';
  progress: number;
  error?: string;
  uploadedProjectId?: string;
}

export interface BackendHealth {
  connected: boolean;
  endpoint: string;
  latency?: number;
  checkedAt?: string;
  message?: string;
}

/** One file or folder from GET /api/projects/{id}/files. */
export interface BackendFileEntry {
  path: string;
  name: string;
  extension: string;
  sizeBytes: number;
  directory: boolean;
}

/** A project as returned by Spring Boot. */
export interface BackendProject {
  projectId: string;
  name: string;
  status: 'UPLOADED' | 'INDEXING' | 'READY' | 'FAILED';
  errorMessage: string | null;
  fileCount?: number;
  createdAt?: string;
}

// Change impact analysis. Field names match impact_analyzer.py.

export interface CodeEntity {
  id: string;
  kind: 'file' | 'class' | 'function' | 'method';
  name: string;
  qualified_name: string;
  class_name: string | null;
  file_path: string;
  language: string;
  start_line: number;
  end_line: number;
  signature: string;
  is_test: boolean;
}

export type EdgeKind = 'CALLS' | 'REFERENCES' | 'INSTANTIATES' | 'INHERITS' | 'OVERRIDES' | 'IMPORTS';

/** One node of the whole-project graph (GET /api/projects/{id}/graph). */
export interface GraphNode extends CodeEntity {
  parent_id: string | null;
}

/** "source depends on target", with the source lines that prove it. */
export interface GraphEdge {
  source_id: string;
  target_id: string;
  kind: EdgeKind;
  confidence: number;
  lines: number[];
}

export interface ProjectGraph {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export type ImpactLevel = 'HIGH' | 'MEDIUM' | 'LOW';

/** One dependency on the way from an affected entity back to the changed code. */
export interface ImpactStep {
  from: string;
  from_id: string;
  to: string;
  to_id: string;
  kind: string;
  file_path: string;
  lines: number[];
  reason: string;
  confidence: number;
}

export interface AffectedEntity extends CodeEntity {
  rank: number;
  relation: 'direct' | 'indirect';
  hops: number;
  confidence: number;
  score: number;
  level: ImpactLevel;
  dependents: number;
  reason: string;
  path: ImpactStep[];
  usages: { line: number; text: string }[];
}

export interface AffectedFile {
  file_path: string;
  score: number;
  level: ImpactLevel;
  direct: number;
  indirect: number;
  is_test: boolean;
  note: string | null;
}

export interface ImpactResult {
  status: 'ok';
  target: CodeEntity & { code: string };
  affected: AffectedEntity[];
  affected_files: AffectedFile[];
  summary: {
    direct: number;
    indirect: number;
    files: number;
    tests: number;
    max_depth: number;
    truncated: boolean;
  };
  assumption: string | null;
  explanation: string;
  explanation_source: 'llm' | 'rules';
  explanation_note: string | null;
  disclaimer: string;
}

export type ImpactResponse =
  | ImpactResult
  | { status: 'ambiguous' | 'not_found'; candidates: CodeEntity[]; message: string };
