// Turn the flat /scan-repo file list into the File Explorer tree (CM-088).
// Each file node keeps its repo-relative path and content, so a click can open
// exactly that file even when several files share a name.

export type ExplorerFile = {
  name: string;
  path: string; // relative to the repository root, "/" separators
  language: string;
  content?: string;
};

export type FileNode = {
  name: string;
  type: "folder" | "file";
  children?: FileNode[];
  file?: ExplorerFile;
};

type ScanEntry = { file_name: string; path: string; language: string; content?: string; size?: number };

/** "repositories/<repo>\\src\\a.py" -> "src/a.py" (backend paths mix separators). */
export function relativeRepoPath(path: string): string {
  const parts = path.replace(/\\/g, "/").split("/").filter(Boolean);
  const repoIdx = parts.findIndex((p) => p === "repositories");
  return (repoIdx >= 0 ? parts.slice(repoIdx + 2) : parts).join("/");
}

export function buildTree(files: ScanEntry[]): FileNode[] {
  const root: FileNode[] = [];
  const dirMap: Record<string, FileNode> = {};

  for (const f of files) {
    const rel = relativeRepoPath(f.path);
    const parts = rel.split("/").filter(Boolean);
    if (parts.length === 0) continue;

    let level = root;
    let dirPath = "";
    parts.forEach((part, i) => {
      if (i === parts.length - 1) {
        level.push({
          name: f.file_name,
          type: "file",
          file: { name: f.file_name, path: rel, language: f.language, content: f.content },
        });
        return;
      }
      dirPath += "/" + part;
      let dir = dirMap[dirPath];
      if (!dir) {
        dir = { name: part, type: "folder", children: [] };
        dirMap[dirPath] = dir;
        level.push(dir);
      }
      level = dir.children!;
    });
  }

  return root;
}
