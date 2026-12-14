"use client";

import { useMemo } from "react";
import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";

import type { GraphData } from "@/lib/importGraph";

type ArchitectureFlowProps = {
  data: GraphData;
  repoName: string | null;
};

function nodeStyle(accent: "primary" | "secondary" | "tertiary", directory = false) {
  const colors = {
    primary: { border: "#c0c1ff", glow: "rgba(192,193,255,0.35)", bg: "rgba(128,131,255,0.12)" },
    secondary: { border: "#4edea3", glow: "rgba(78,222,163,0.35)", bg: "rgba(78,222,163,0.1)" },
    tertiary: { border: "#ffb2b7", glow: "rgba(255,178,183,0.3)", bg: "rgba(255,81,106,0.1)" },
  };
  const color = colors[accent];

  return {
    padding: directory ? "12px 18px" : "10px 16px",
    borderRadius: directory ? 12 : 999,
    border: `1px solid ${color.border}`,
    background: `linear-gradient(145deg, ${color.bg}, rgba(20,20,20,0.92))`,
    color: "#e5e2e1",
    fontSize: directory ? 13 : 12,
    fontFamily: "var(--font-mono)",
    boxShadow: `0 0 22px ${color.glow}, 0 4px 16px rgba(0,0,0,0.36)`,
  };
}

function accentForLanguage(language: string): "primary" | "secondary" | "tertiary" {
  const lang = language.toLowerCase();
  if (["java", "go", "rust", "python"].includes(lang)) return "secondary";
  if (["c", "cpp", "c++"].includes(lang)) return "tertiary";
  return "primary";
}

const ROOT_NODE = "dir:/"; // files at the repository root hang off the repo node

function buildGraph(data: GraphData, repoName: string | null) {
  const nodes: Node[] = [];
  const edges: Edge[] = [];

  nodes.push({
    id: ROOT_NODE,
    position: { x: 80, y: -120 },
    data: { label: repoName ?? "repository" },
    style: nodeStyle("primary", true),
  });
  // A wide grid suits the wide canvas: about twice as many columns as rows.
  const columns = Math.max(6, Math.ceil(Math.sqrt(data.files.length * 2)));
  const dirColumns = Math.max(5, Math.ceil(columns * 0.8));
  const dirRows = Math.ceil(data.directories.length / dirColumns);
  const fileTop = 40 + Math.max(dirRows, 1) * 160;

  data.directories.forEach((directory, index) => {
    nodes.push({
      id: `dir:${directory}`,
      position: { x: 80 + (index % dirColumns) * 260, y: 40 + Math.floor(index / dirColumns) * 160 },
      data: { label: `${directory}/` },
      style: nodeStyle("secondary", true),
    });
  });

  data.files.forEach((file, index) => {
    const id = `file:${file.path}`;
    const col = index % columns;
    const row = Math.floor(index / columns);
    nodes.push({
      id,
      position: { x: 120 + col * 210, y: fileTop + row * 120 },
      data: { label: file.name },
      style: nodeStyle(accentForLanguage(file.language)),
    });
    const parent = file.directory ? `dir:${file.directory}` : ROOT_NODE;
    edges.push({
      id: `${parent}->${id}`,
      source: parent,
      target: id,
      style: { stroke: "#4edea3", strokeWidth: 1.3, opacity: 0.45 },
    });
  });

  for (const edge of data.edges) {
    edges.push({
      id: `import:${edge.from}->${edge.to}`,
      source: `file:${edge.from}`,
      target: `file:${edge.to}`,
      animated: true,
      style: { stroke: "#c0c1ff", strokeWidth: 1.6, opacity: 0.72 },
    });
  }

  return { nodes, edges };
}

export default function ArchitectureFlow({ data, repoName }: ArchitectureFlowProps) {
  const { nodes, edges } = useMemo(() => buildGraph(data, repoName), [data, repoName]);

  return (
    <div className="relative h-full w-full">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_30%_40%,rgba(192,193,255,0.08),transparent_50%),radial-gradient(ellipse_at_70%_60%,rgba(78,222,163,0.06),transparent_50%)]"
      />

      {data.files.length > 0 && (
        <ReactFlow
          key={repoName ?? ""}
          nodes={nodes}
          edges={edges}
          fitView
          minZoom={0.1}
          // Keep nodes clear of the page's corner panels (CM-098).
          fitViewOptions={{ padding: { top: "60px", right: "340px", bottom: "120px", left: "340px" } }}
          defaultEdgeOptions={{ type: "smoothstep", style: { strokeWidth: 1.5 } }}
          proOptions={{ hideAttribution: true }}
          colorMode="dark"
          className="bg-transparent"
        >
          <Background gap={28} size={1} color="rgba(255,255,255,0.035)" />
          <Controls position="bottom-center" orientation="horizontal" />
          <MiniMap
            position="bottom-right"
            bgColor="#131313"
            nodeColor={(node) => {
              const style = node.style as { border?: string } | undefined;
              if (style?.border?.includes("#ffb2b7")) return "#ffb2b7";
              if (style?.border?.includes("#4edea3")) return "#4edea3";
              return "#c0c1ff";
            }}
            maskColor="rgba(10, 10, 10, 0.7)"
            className="!rounded-lg !border !border-outline-variant/80 !shadow-[0_0_24px_rgba(0,0,0,0.5)]"
          />
        </ReactFlow>
      )}
    </div>
  );
}
