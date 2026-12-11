import { BackendFileEntry, FileNode } from '@/types';

const LANGUAGES: Record<string, string> = {
  java: 'java', py: 'python', ts: 'typescript', tsx: 'typescript', js: 'javascript',
  jsx: 'javascript', json: 'json', md: 'markdown', xml: 'xml', yml: 'yaml', yaml: 'yaml',
  sh: 'bash', html: 'html', css: 'css', sql: 'sql', properties: 'properties',
};

/** Turns the backend's flat file list into the nested tree FileExplorer shows. */
export function buildFileTree(projectName: string, entries: BackendFileEntry[]): FileNode {
  const root: FileNode = { id: 'root', name: projectName, path: '', type: 'directory', children: [] };
  const folders = new Map<string, FileNode>([['', root]]);

  const folderFor = (path: string): FileNode => {
    const existing = folders.get(path);
    if (existing) return existing;
    const slash = path.lastIndexOf('/');
    const parent = folderFor(slash === -1 ? '' : path.slice(0, slash));
    const node: FileNode = { id: path, name: path.slice(slash + 1), path, type: 'directory', children: [] };
    parent.children!.push(node);
    folders.set(path, node);
    return node;
  };

  for (const entry of entries) {
    if (entry.directory) {
      folderFor(entry.path);
      continue;
    }
    const slash = entry.path.lastIndexOf('/');
    folderFor(slash === -1 ? '' : entry.path.slice(0, slash)).children!.push({
      id: entry.path,
      name: entry.name,
      path: entry.path,
      type: 'file',
      size: entry.sizeBytes,
      language: LANGUAGES[entry.extension.toLowerCase()] ?? entry.extension,
    });
  }

  const sort = (node: FileNode) => {
    node.children?.sort((a, b) =>
      a.type === b.type ? a.name.localeCompare(b.name) : a.type === 'directory' ? -1 : 1);
    node.children?.forEach(sort);
  };
  sort(root);

  // A ZIP of a folder has that folder as its only top-level entry. Show its contents
  // directly instead of shop-demo › shop-demo. File paths stay unchanged.
  let top = root;
  if (top.children?.length === 1 && top.children[0].type === 'directory') {
    top = top.children[0];
  }
  return top === root ? root : { ...top, id: 'root', name: projectName };
}
