import type { GraphEdgeData, GraphNodeData, QuickFilter } from '../types/graph';

export interface HighlightResult {
  highlightedNodeIds: Set<number>;
  highlightedEdgeIds: Set<number>;
  corePaths: number[][];
}

/**
 * Filter nodes and automatically prune any dangling edges whose endpoints
 * were excluded, ensuring React Flow never receives orphaned edges.
 */
export function filterGraph(
  nodes: GraphNodeData[],
  edges: GraphEdgeData[],
  filter: QuickFilter,
  coreEntityId: number | null,
): { nodes: GraphNodeData[]; edges: GraphEdgeData[] } {
  if (filter === 'ALL') {
    return { nodes, edges };
  }

  const keptNodes = nodes.filter((node) => {
    if (node.entity_type === 'CORE_ANCHOR' || node.entity_id === coreEntityId) {
      return true;
    }
    if (filter === 'CORE_ONLY') {
      return node.status_tier === 'CORE_LEADER' && node.entity_type === 'A_SHARE';
    }
    if (filter === 'DIRECT_ONLY') {
      return node.relation_tier === 'DIRECT';
    }
    if (filter === 'A_SHARE_ONLY') {
      return node.entity_type === 'A_SHARE';
    }
    return true;
  });

  const keptIds = new Set(keptNodes.map((n) => n.entity_id));
  const keptEdges = edges.filter(
    (edge) => keptIds.has(edge.source_entity_id) && keptIds.has(edge.target_entity_id),
  );

  return { nodes: keptNodes, edges: keptEdges };
}

/**
 * Cycle-safe supply-chain path penetration & bidirectional highlighting.
 *
 * Rules:
 * 1. If the core anchor itself is selected, highlight its 1-hop neighborhood.
 * 2. Otherwise:
 *    - Traverse directed UPSTREAM (incoming edges) stopping at coreEntityId so
 *      unrelated branches never bleed through the central hub.
 *    - Traverse directed DOWNSTREAM (outgoing edges) stopping at coreEntityId.
 *    - Compute all shortest simple undirected bridge paths from selectedEntityId
 *      to coreEntityId (critical for indirect/equity paths through unlisted relays
 *      such as Sichuan Changhong -> Huakun Relay <- Huawei Ascend).
 */
export function computeHighlightState(
  selectedEntityId: number | null,
  nodes: GraphNodeData[],
  edges: GraphEdgeData[],
  coreEntityId: number | null,
): HighlightResult {
  const highlightedNodeIds = new Set<number>();
  const highlightedEdgeIds = new Set<number>();
  const corePaths: number[][] = [];

  if (selectedEntityId === null) {
    return { highlightedNodeIds, highlightedEdgeIds, corePaths };
  }

  const validNodeIds = new Set(nodes.map((n) => n.entity_id));
  if (!validNodeIds.has(selectedEntityId)) {
    return { highlightedNodeIds, highlightedEdgeIds, corePaths };
  }

  highlightedNodeIds.add(selectedEntityId);

  // Special case: clicking core anchor highlights direct 1-hop ecosystem
  if (coreEntityId !== null && selectedEntityId === coreEntityId) {
    for (const edge of edges) {
      if (edge.source_entity_id === coreEntityId || edge.target_entity_id === coreEntityId) {
        highlightedEdgeIds.add(edge.id);
        highlightedNodeIds.add(edge.source_entity_id);
        highlightedNodeIds.add(edge.target_entity_id);
      }
    }
    return { highlightedNodeIds, highlightedEdgeIds, corePaths: [[coreEntityId]] };
  }

  const incoming = new Map<number, GraphEdgeData[]>();
  const outgoing = new Map<number, GraphEdgeData[]>();
  const undirected = new Map<number, Array<{ neighbor: number; edge: GraphEdgeData }>>();

  for (const edge of edges) {
    if (!validNodeIds.has(edge.source_entity_id) || !validNodeIds.has(edge.target_entity_id)) {
      continue;
    }
    const outList = outgoing.get(edge.source_entity_id) ?? [];
    outList.push(edge);
    outgoing.set(edge.source_entity_id, outList);

    const inList = incoming.get(edge.target_entity_id) ?? [];
    inList.push(edge);
    incoming.set(edge.target_entity_id, inList);

    const uSrc = undirected.get(edge.source_entity_id) ?? [];
    uSrc.push({ neighbor: edge.target_entity_id, edge });
    undirected.set(edge.source_entity_id, uSrc);

    const uTgt = undirected.get(edge.target_entity_id) ?? [];
    uTgt.push({ neighbor: edge.source_entity_id, edge });
    undirected.set(edge.target_entity_id, uTgt);
  }

  // 1. Cycle-safe directed UPSTREAM traversal (stopping at coreEntityId)
  const visitedUp = new Set<number>([selectedEntityId]);
  const queueUp: number[] = [selectedEntityId];
  while (queueUp.length > 0) {
    const curr = queueUp.shift()!;
    for (const edge of incoming.get(curr) ?? []) {
      highlightedEdgeIds.add(edge.id);
      highlightedNodeIds.add(edge.source_entity_id);
      if (!visitedUp.has(edge.source_entity_id)) {
        visitedUp.add(edge.source_entity_id);
        if (edge.source_entity_id !== coreEntityId) {
          queueUp.push(edge.source_entity_id);
        }
      }
    }
  }

  // 2. Cycle-safe directed DOWNSTREAM traversal (stopping at coreEntityId)
  const visitedDown = new Set<number>([selectedEntityId]);
  const queueDown: number[] = [selectedEntityId];
  while (queueDown.length > 0) {
    const curr = queueDown.shift()!;
    for (const edge of outgoing.get(curr) ?? []) {
      highlightedEdgeIds.add(edge.id);
      highlightedNodeIds.add(edge.target_entity_id);
      if (!visitedDown.has(edge.target_entity_id)) {
        visitedDown.add(edge.target_entity_id);
        if (edge.target_entity_id !== coreEntityId) {
          queueDown.push(edge.target_entity_id);
        }
      }
    }
  }

  // 3. Shortest simple undirected bridge paths to coreEntityId (for relay colliders)
  if (coreEntityId !== null && validNodeIds.has(coreEntityId)) {
    const dist = new Map<number, number>([[selectedEntityId, 0]]);
    const bfsQueue: number[] = [selectedEntityId];
    let targetDist: number | null = null;

    while (bfsQueue.length > 0) {
      const curr = bfsQueue.shift()!;
      const currDist = dist.get(curr)!;
      if (targetDist !== null && currDist >= targetDist) {
        continue;
      }
      if (curr === coreEntityId) {
        targetDist = currDist;
        continue;
      }
      for (const { neighbor } of undirected.get(curr) ?? []) {
        if (!dist.has(neighbor)) {
          dist.set(neighbor, currDist + 1);
          bfsQueue.push(neighbor);
        }
      }
    }

    if (dist.has(coreEntityId)) {
      const shortestLen = dist.get(coreEntityId)!;
      const seenPathKeys = new Set<string>();
      const MAX_CORE_PATHS = 20;
      // Reconstruct shortest paths without cycles (capped for dense multi-hop graphs)
      const pathStack: Array<{ node: number; path: number[]; edgeIds: number[] }> = [
        { node: selectedEntityId, path: [selectedEntityId], edgeIds: [] },
      ];
      while (pathStack.length > 0 && corePaths.length < MAX_CORE_PATHS) {
        const frame = pathStack.pop()!;
        if (frame.node === coreEntityId) {
          const key = frame.path.join('-');
          if (!seenPathKeys.has(key)) {
            seenPathKeys.add(key);
            corePaths.push(frame.path);
          }
          for (const nid of frame.path) highlightedNodeIds.add(nid);
          for (const eid of frame.edgeIds) highlightedEdgeIds.add(eid);
          continue;
        }
        const currDist = dist.get(frame.node)!;
        if (currDist >= shortestLen) continue;
        for (const { neighbor, edge } of undirected.get(frame.node) ?? []) {
          if (dist.get(neighbor) === currDist + 1 && !frame.path.includes(neighbor)) {
            pathStack.push({
              node: neighbor,
              path: [...frame.path, neighbor],
              edgeIds: [...frame.edgeIds, edge.id],
            });
          }
        }
      }
    }
  }

  return { highlightedNodeIds, highlightedEdgeIds, corePaths };
}
