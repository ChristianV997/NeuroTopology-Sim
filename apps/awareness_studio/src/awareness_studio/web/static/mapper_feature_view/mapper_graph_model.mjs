import {
  TOPOLOGY_LIMITS,
  adaptMapperGraph,
  mapperMemberKey,
} from '../native_topology/adapter.mjs';

/**
 * Mapper Feature-Space Model, Validation Enrichment & Deterministic Layout Engine.
 *
 * Reuses `adaptMapperGraph` and `mapperMemberKey` from `native_topology/adapter.mjs`
 * without inventing another estimator, fabricating edges, or attributing anatomical
 * coordinates to feature-space projections.
 *
 * Governance: HOLD / CONDITIONAL | scientific_pass=false |
 *   asankhata_firewall_intact=true | DIAGNOSTIC_FLOAT_ONLY
 */

export const GOVERNANCE_ENVELOPE = Object.freeze({
  standing: 'HOLD / CONDITIONAL',
  scientific_pass: false,
  asankhata_firewall_intact: true,
  numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY',
  clinical_claim_allowed: false,
});

export const MAPPER_VIEW_LIMITS = Object.freeze({
  ...TOPOLOGY_LIMITS,
  largeGraphNodeThreshold: 48,
  maxVisibleLabels: 32,
  maxInteractiveSvgNodes: 400,
  maxInteractiveSvgEdges: 1200,
  fastStructuralIterations: 90,
  structuralCapForAllPairs: 220,
});

export const NODE_RADIUS_RANGE = Object.freeze({
  min: 7,
  max: 24,
  singleSize: 13,
});

const nonEmptyText = (v) => typeof v === 'string' && v.trim().length > 0 && v.length <= TOPOLOGY_LIMITS.text;
const isFiniteNumber = (v) => typeof v === 'number' && Number.isFinite(v);
const isDenseArray = (a) => Array.isArray(a) && Array.from(a).every((x) => x !== undefined && x !== null);
const cmpText = (a, b) => (a < b ? -1 : a > b ? 1 : 0);

function fnv1aHash(str) {
  let h = 2166136261;
  for (let i = 0; i < str.length; i += 1) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

function round4(v) {
  return Math.round(v * 10000) / 10000;
}

function normalizeBinding(payload, binding) {
  if (!binding || typeof binding !== 'object') return null;
  if (!nonEmptyText(binding.sourceId) || binding.source !== payload?.source) return null;
  if (binding.frame?.kind !== 'feature-space' || !nonEmptyText(binding.frame.id)) return null;
  return binding;
}

/**
 * Validate and enrich an exported KeplerMapper / feature-space graph payload,
 * delegating core structural & shared-member validation to `adaptMapperGraph`
 * while cleanly supporting empty valid exports (`status: 'EMPTY'`).
 */
export function prepareMapperFeatureGraph(payload, binding, options = {}) {
  try {
    if (!payload || typeof payload !== 'object') {
      return {
        status: 'UNAVAILABLE',
        reason: 'Mapper export payload is missing.',
        nodes: [],
        edges: [],
        features: [],
        governance: GOVERNANCE_ENVELOPE,
      };
    }

    if (payload.status !== 'available') {
      return {
        status: 'UNAVAILABLE',
        reason: nonEmptyText(payload.reason)
          ? payload.reason
          : 'Mapper graph export reported status unavailable.',
        nodes: [],
        edges: [],
        features: [],
        governance: GOVERNANCE_ENVELOPE,
      };
    }

    const validBinding = normalizeBinding(payload, binding);
    if (!validBinding) {
      return {
        status: 'UNAVAILABLE',
        reason: 'Declared feature-space binding (source, sourceId, frame.kind="feature-space") is required.',
        nodes: [],
        edges: [],
        features: [],
        governance: GOVERNANCE_ENVELOPE,
      };
    }

    // Handle well-formed empty Mapper exports gracefully (0 clusters produced)
    // before calling adaptMapperGraph (which treats empty nodes as unavailable).
    if (
      Array.isArray(payload.nodes) &&
      payload.nodes.length === 0 &&
      Array.isArray(payload.edges) &&
      payload.edges.length === 0 &&
      Array.isArray(payload.features) &&
      payload.features.length > 0 &&
      payload.features.length <= TOPOLOGY_LIMITS.features &&
      isDenseArray(payload.features) &&
      payload.features.every(nonEmptyText) &&
      new Set(payload.features).size === payload.features.length
    ) {
      return {
        status: 'EMPTY',
        kind: 'feature-mapper',
        sourceId: validBinding.sourceId,
        source: payload.source,
        frame: { kind: 'feature-space', id: validBinding.frame.id },
        features: [...payload.features],
        params: payload.params && typeof payload.params === 'object' ? { ...payload.params } : null,
        nodes: [],
        edges: [],
        summary: {
          nodeCount: 0,
          edgeCount: 0,
          uniqueMemberCount: 0,
          subjects: [],
          conditions: [],
          minSize: 0,
          maxSize: 0,
          featureRanges: Object.fromEntries(
            payload.features.map((f) => [f, { finiteCount: 0, min: null, max: null, span: 0 }])
          ),
          axisCandidates: [],
          isLargeGraph: false,
        },
        reason: 'Mapper graph is valid but empty (0 nodes, 0 edges).',
        governance: GOVERNANCE_ENVELOPE,
      };
    }

    // Delegate strict graph validation to #760's adaptMapperGraph (zero duplicate validation).
    const adapted = adaptMapperGraph(payload, validBinding);
    if (adapted.status !== 'AVAILABLE') {
      return {
        status: 'UNAVAILABLE',
        reason: adapted.reason || 'Invalid or over-budget Mapper export.',
        nodes: [],
        edges: [],
        features: [],
        governance: GOVERNANCE_ENVELOPE,
      };
    }

    const rawNodeById = new Map();
    for (const rawNode of payload.nodes) {
      rawNodeById.set(rawNode.id, rawNode);
    }

    const memberSetByNode = new Map();
    const memberObjByNode = new Map();
    const uniqueSubjects = new Set();
    const uniqueConditions = new Set();
    const uniqueMembersAll = new Set();
    const degreeByNode = new Map();
    const neighborsByNode = new Map();
    for (const n of adapted.nodes) {
      degreeByNode.set(n.id, 0);
      neighborsByNode.set(n.id, []);
    }

    for (const e of adapted.edges) {
      degreeByNode.set(e.source, (degreeByNode.get(e.source) || 0) + 1);
      degreeByNode.set(e.target, (degreeByNode.get(e.target) || 0) + 1);
      neighborsByNode.get(e.source).push(e.target);
      neighborsByNode.get(e.target).push(e.source);
    }

    const sizes = adapted.nodes.map((n) => n.size);
    const minSize = Math.min(...sizes);
    const maxSize = Math.max(...sizes);
    const sqrtMin = Math.sqrt(minSize);
    const sqrtMax = Math.sqrt(maxSize);

    const featureRanges = Object.create(null);
    for (const f of adapted.features) {
      featureRanges[f] = { finiteCount: 0, min: Infinity, max: -Infinity, span: 0 };
    }

    const enrichedNodes = adapted.nodes.map((node) => {
      const raw = rawNodeById.get(node.id);
      const memberKeys = new Set();
      const memberKeyMap = new Map();
      let awakeCount = 0;
      let sedatedCount = 0;

      const membersWithKey = node.members.map((m) => {
        const key = mapperMemberKey(m);
        memberKeys.add(key);
        const enrichedM = { ...m, memberKey: key };
        memberKeyMap.set(key, enrichedM);
        uniqueSubjects.add(m.subject);
        uniqueConditions.add(m.condition);
        uniqueMembersAll.add(key);
        if (m.condition === 'awake') awakeCount += 1;
        else if (m.condition === 'sedated') sedatedCount += 1;
        return enrichedM;
      });

      memberSetByNode.set(node.id, memberKeys);
      memberKeyMap && memberObjByNode.set(node.id, memberKeyMap);

      const observedAwakeFraction = awakeCount / node.size;
      const declaredAwakeFraction =
        raw && isFiniteNumber(raw.awake_fraction) && raw.awake_fraction >= 0 && raw.awake_fraction <= 1
          ? raw.awake_fraction
          : null;
      const awakeFractionMismatch =
        declaredAwakeFraction !== null && Math.abs(declaredAwakeFraction - observedAwakeFraction) > 0.02;

      const featureMean = Object.create(null);
      for (const feat of adapted.features) {
        const rawVal = raw?.feature_mean && Object.hasOwn(raw.feature_mean, feat) ? raw.feature_mean[feat] : null;
        if (isFiniteNumber(rawVal)) {
          featureMean[feat] = rawVal;
          const stats = featureRanges[feat];
          stats.finiteCount += 1;
          if (rawVal < stats.min) stats.min = rawVal;
          if (rawVal > stats.max) stats.max = rawVal;
        } else {
          featureMean[feat] = null;
        }
      }

      const radiusPx =
        sqrtMax > sqrtMin
          ? round4(
              NODE_RADIUS_RANGE.min +
                ((NODE_RADIUS_RANGE.max - NODE_RADIUS_RANGE.min) * (Math.sqrt(node.size) - sqrtMin)) /
                  (sqrtMax - sqrtMin)
            )
          : NODE_RADIUS_RANGE.singleSize;

      const degree = degreeByNode.get(node.id) || 0;
      const sortedNeighbors = [...neighborsByNode.get(node.id)].sort(cmpText);

      return {
        id: node.id,
        size: node.size,
        radiusPx,
        degree,
        neighborIds: sortedNeighbors,
        awakeCount,
        sedatedCount,
        observedAwakeFraction,
        declaredAwakeFraction,
        awakeFractionMismatch,
        featureMean,
        members: membersWithKey,
      };
    });

    const axisCandidates = [];
    for (const f of adapted.features) {
      const stats = featureRanges[f];
      if (stats.finiteCount === 0) {
        featureRanges[f] = { finiteCount: 0, min: null, max: null, span: 0 };
      } else {
        const span = stats.max - stats.min;
        featureRanges[f] = {
          finiteCount: stats.finiteCount,
          min: stats.min,
          max: stats.max,
          span,
        };
        if (stats.finiteCount >= 2 && span > 1e-12) {
          axisCandidates.push(f);
        }
      }
    }

    const enrichedEdges = adapted.edges.map((edge) => {
      const keysA = memberSetByNode.get(edge.source);
      const keysB = memberSetByNode.get(edge.target);
      const mapA = memberObjByNode.get(edge.source);
      const sharedMembers = [];
      const smaller = keysA.size <= keysB.size ? keysA : keysB;
      const larger = keysA.size <= keysB.size ? keysB : keysA;
      for (const k of smaller) {
        if (larger.has(k)) {
          sharedMembers.push(mapA.get(k));
        }
      }
      sharedMembers.sort((a, b) => cmpText(a.memberKey, b.memberKey));
      const sharedCount = sharedMembers.length;
      const unionSize = keysA.size + keysB.size - sharedCount;
      const jaccardOverlap = unionSize > 0 ? round4(sharedCount / unionSize) : 0;

      return {
        key: `${edge.source}::${edge.target}`,
        source: edge.source,
        target: edge.target,
        sharedCount,
        jaccardOverlap,
        sharedMembers,
        provenance: 'shared_exported_window_membership',
      };
    });

    const largeThreshold =
      Number.isInteger(options.largeGraphNodeThreshold) && options.largeGraphNodeThreshold > 0
        ? options.largeGraphNodeThreshold
        : MAPPER_VIEW_LIMITS.largeGraphNodeThreshold;

    return {
      status: 'AVAILABLE',
      kind: adapted.kind,
      sourceId: adapted.sourceId,
      source: adapted.source,
      frame: { ...adapted.frame },
      features: [...adapted.features],
      params: payload.params && typeof payload.params === 'object' ? { ...payload.params } : null,
      declaredTotalWindows: Number.isSafeInteger(payload.n_windows) ? payload.n_windows : null,
      declaredTotalSubjects: Number.isSafeInteger(payload.n_subjects) ? payload.n_subjects : null,
      nodes: enrichedNodes,
      edges: enrichedEdges,
      summary: {
        nodeCount: enrichedNodes.length,
        edgeCount: enrichedEdges.length,
        uniqueMemberCount: uniqueMembersAll.size,
        subjects: [...uniqueSubjects].sort(cmpText),
        conditions: [...uniqueConditions].sort(cmpText),
        minSize,
        maxSize,
        featureRanges,
        axisCandidates,
        isLargeGraph: enrichedNodes.length > largeThreshold,
      },
      governance: GOVERNANCE_ENVELOPE,
    };
  } catch (_) {
    return {
      status: 'UNAVAILABLE',
      reason: 'Unexpected error adapting Mapper feature graph.',
      nodes: [],
      edges: [],
      features: [],
      governance: GOVERNANCE_ENVELOPE,
    };
  }
}

/**
 * Filter prepared Mapper nodes and incident edges without altering raw
 * memberships or fabricating new connections.
 */
export function filterMapperGraph(prepared, filter = {}) {
  if (!prepared || (prepared.status !== 'AVAILABLE' && prepared.status !== 'EMPTY')) {
    return { nodes: [], edges: [], isFiltered: false };
  }
  if (prepared.status === 'EMPTY' || prepared.nodes.length === 0) {
    return { nodes: [], edges: [], isFiltered: false };
  }

  const query = typeof filter.query === 'string' ? filter.query.trim().toLowerCase() : '';
  const subject = typeof filter.subject === 'string' && filter.subject ? filter.subject : null;
  const condition = typeof filter.condition === 'string' && filter.condition ? filter.condition : null;
  const minSize = Number.isSafeInteger(filter.minSize) && filter.minSize > 1 ? filter.minSize : 1;

  const isFiltered = Boolean(query || subject || condition || minSize > 1);
  if (!isFiltered) {
    return { nodes: prepared.nodes, edges: prepared.edges, isFiltered: false };
  }

  const keptIds = new Set();
  const nodes = prepared.nodes.filter((n) => {
    if (n.size < minSize) return false;
    if (condition === 'awake' && n.awakeCount === 0) return false;
    if (condition === 'sedated' && n.sedatedCount === 0) return false;
    if (subject && !n.members.some((m) => m.subject === subject)) return false;
    if (query) {
      const hitNode = n.id.toLowerCase().includes(query);
      const hitMember = n.members.some(
        (m) =>
          m.subject.toLowerCase().includes(query) ||
          m.condition.toLowerCase().includes(query) ||
          `w${m.window}`.includes(query)
      );
      if (!hitNode && !hitMember) return false;
    }
    keptIds.add(n.id);
    return true;
  });

  const edges = prepared.edges.filter((e) => keptIds.has(e.source) && keptIds.has(e.target));
  return { nodes, edges, isFiltered };
}

function buildTicks(minVal, maxVal, count = 4) {
  if (!isFiniteNumber(minVal) || !isFiniteNumber(maxVal)) return [];
  if (Math.abs(maxVal - minVal) <= 1e-12) {
    return [{ t: 0.5, value: minVal, label: Number(minVal.toPrecision(3)).toString() }];
  }
  const ticks = [];
  for (let i = 0; i <= count; i += 1) {
    const t = i / count;
    const v = minVal + (maxVal - minVal) * t;
    ticks.push({ t, value: v, label: Number(v.toPrecision(3)).toString() });
  }
  return ticks;
}

function buildConnectedComponents(nodes, edges) {
  const adj = new Map(nodes.map((n) => [n.id, []]));
  for (const e of edges) {
    adj.get(e.source)?.push(e.target);
    adj.get(e.target)?.push(e.source);
  }
  for (const list of adj.values()) list.sort(cmpText);

  const visited = new Set();
  const components = [];
  for (const n of nodes) {
    if (visited.has(n.id)) continue;
    const comp = [];
    const queue = [n.id];
    visited.add(n.id);
    while (queue.length > 0) {
      const id = queue.shift();
      comp.push(id);
      for (const nb of adj.get(id) || []) {
        if (!visited.has(nb)) {
          visited.add(nb);
          queue.push(nb);
        }
      }
    }
    components.push(comp);
  }
  components.sort((a, b) => b.length - a.length || cmpText(a[0], b[0]));
  return components;
}

/**
 * Deterministic 2D feature-space or non-spatial structural layout.
 * Zero Math.random() calls: identical inputs always produce identical geometry.
 */
export function computeMapperLayout(preparedOrSubset, options = {}) {
  const width = isFiniteNumber(options.width) && options.width >= 240 ? options.width : 760;
  const height = isFiniteNumber(options.height) && options.height >= 200 ? options.height : 460;
  const nodes = preparedOrSubset?.nodes || [];
  const edges = preparedOrSubset?.edges || [];
  const features = preparedOrSubset?.features || [];
  const requestedMode = options.mode || 'auto';

  const pad = { left: 82, right: 48, top: 38, bottom: 56 };
  const plotW = Math.max(80, width - pad.left - pad.right);
  const plotH = Math.max(80, height - pad.top - pad.bottom);

  if (nodes.length === 0) {
    return {
      mode: requestedMode === 'feature-axes' ? 'feature-axes' : 'structural',
      axesAreSpatial: false,
      width,
      height,
      pad,
      xAxis: null,
      yAxis: null,
      missingFeatureCount: 0,
      positions: new Map(),
      axisDisclaimer: 'Empty graph: 0 nodes, 0 edges.',
    };
  }

  // Evaluate feature-axis eligibility cleanly.
  const ranges = Object.create(null);
  const candidates = [];
  for (const f of features) {
    let finiteCount = 0;
    let min = Infinity;
    let max = -Infinity;
    for (const n of nodes) {
      const v = n.featureMean?.[f];
      if (isFiniteNumber(v)) {
        finiteCount += 1;
        if (v < min) min = v;
        if (v > max) max = v;
      }
    }
    if (finiteCount >= 2 && max - min > 1e-12) {
      candidates.push(f);
    }
    ranges[f] = {
      finiteCount,
      min: finiteCount > 0 ? min : null,
      max: finiteCount > 0 ? max : null,
      span: finiteCount > 0 ? max - min : 0,
    };
  }

  let xFeature =
    options.xFeature && features.includes(options.xFeature)
      ? options.xFeature
      : candidates[0] || features[0] || null;
  let yFeature =
    options.yFeature && features.includes(options.yFeature)
      ? options.yFeature
      : candidates.find((f) => f !== xFeature) || features.find((f) => f !== xFeature) || null;

  const canPlotFeatureAxes =
    Boolean(xFeature && yFeature && xFeature !== yFeature) &&
    nodes.some((n) => isFiniteNumber(n.featureMean?.[xFeature]) && isFiniteNumber(n.featureMean?.[yFeature])) &&
    (ranges[xFeature]?.span > 1e-12 || ranges[yFeature]?.span > 1e-12);

  let mode = requestedMode;
  let fallbackReason = null;
  if (mode === 'auto') {
    mode = canPlotFeatureAxes ? 'feature-axes' : 'structural';
  } else if (mode === 'feature-axes' && !canPlotFeatureAxes) {
    mode = 'structural';
    fallbackReason =
      'Feature-axis projection requires at least two exported features with finite variation; showing deterministic structural overlap layout.';
  }

  const positions = new Map();

  if (mode === 'feature-axes') {
    const xStats = ranges[xFeature];
    const yStats = ranges[yFeature];
    const completeNodes = [];
    const incompleteNodes = [];
    for (const n of nodes) {
      const xv = n.featureMean?.[xFeature];
      const yv = n.featureMean?.[yFeature];
      if (isFiniteNumber(xv) && isFiniteNumber(yv)) completeNodes.push(n);
      else incompleteNodes.push(n);
    }

    const innerRight = incompleteNodes.length > 0 ? width - pad.right - 92 : width - pad.right;
    const innerW = Math.max(80, innerRight - pad.left);

    for (const n of completeNodes) {
      const xv = n.featureMean[xFeature];
      const yv = n.featureMean[yFeature];
      const nx = xStats.span > 1e-12 ? (xv - xStats.min) / xStats.span : 0.5;
      const ny = yStats.span > 1e-12 ? (yv - yStats.min) / yStats.span : 0.5;
      positions.set(n.id, {
        x: round4(pad.left + nx * innerW),
        y: round4(pad.top + (1 - ny) * plotH),
        isMissingFeaturePoint: false,
      });
    }

    // Park incomplete-feature nodes in a dedicated labeled margin strip (never at numeric 0!).
    incompleteNodes.forEach((n, idx) => {
      const t = (idx + 0.5) / incompleteNodes.length;
      positions.set(n.id, {
        x: round4(innerRight + 48),
        y: round4(pad.top + t * plotH),
        isMissingFeaturePoint: true,
      });
    });

    return {
      mode: 'feature-axes',
      axesAreSpatial: false,
      fallbackReason,
      width,
      height,
      pad: { ...pad, right: incompleteNodes.length > 0 ? pad.right + 92 : pad.right },
      xAxis: {
        feature: xFeature,
        min: xStats.min,
        max: xStats.max,
        ticks: buildTicks(xStats.min, xStats.max, 4).map((t) => ({
          ...t,
          px: round4(pad.left + t.t * innerW),
        })),
      },
      yAxis: {
        feature: yFeature,
        min: yStats.min,
        max: yStats.max,
        ticks: buildTicks(yStats.min, yStats.max, 4).map((t) => ({
          ...t,
          px: round4(pad.top + (1 - t.t) * plotH),
        })),
      },
      missingFeatureCount: incompleteNodes.length,
      missingStripX: incompleteNodes.length > 0 ? round4(innerRight + 48) : null,
      positions,
      axisDisclaimer:
        'Axes plot exported feature means (non-anatomical coordinates). Distance in feature space is not cortical distance.',
    };
  }

  // Deterministic structural overlap layout: component-grouped seeding + bounded stress passes.
  const components = buildConnectedComponents(nodes, edges);
  const nodeById = new Map(nodes.map((n) => [n.id, n]));
  const coord = new Map();

  const cols = Math.max(1, Math.ceil(Math.sqrt(components.length)));
  const rows = Math.max(1, Math.ceil(components.length / cols));
  const cellW = plotW / cols;
  const cellH = plotH / rows;

  components.forEach((compIds, compIdx) => {
    const col = compIdx % cols;
    const row = Math.floor(compIdx / cols);
    const cx = pad.left + (col + 0.5) * cellW;
    const cy = pad.top + (row + 0.5) * cellH;
    const ringR = Math.min(cellW, cellH) * 0.34;

    if (compIds.length === 1) {
      coord.set(compIds[0], { x: cx, y: cy });
      return;
    }

    // Order by awakeFraction descending then id so awake & sedated poles separate deterministically.
    const sorted = [...compIds].sort((a, b) => {
      const na = nodeById.get(a);
      const nb = nodeById.get(b);
      return (nb?.observedAwakeFraction ?? 0) - (na?.observedAwakeFraction ?? 0) || cmpText(a, b);
    });

    sorted.forEach((id, i) => {
      const jitter = ((fnv1aHash(id) % 100) / 100 - 0.5) * 0.14;
      const angle = (2 * Math.PI * i) / sorted.length - Math.PI / 2 + jitter;
      const radialFactor = 0.68 + 0.25 * (((i % 3) - 1) / 2);
      coord.set(id, {
        x: cx + Math.cos(angle) * ringR * radialFactor,
        y: cy + Math.sin(angle) * ringR * radialFactor,
      });
    });
  });

  if (nodes.length <= MAPPER_VIEW_LIMITS.structuralCapForAllPairs && nodes.length > 1) {
    const area = plotW * plotH;
    const k = Math.max(24, Math.sqrt(area / nodes.length) * 0.72);
    const iterations = MAPPER_VIEW_LIMITS.fastStructuralIterations;
    const disp = new Map(nodes.map((n) => [n.id, { x: 0, y: 0 }]));

    for (let iter = 0; iter < iterations; iter += 1) {
      for (const d of disp.values()) {
        d.x = 0;
        d.y = 0;
      }
      // Pairwise repulsion.
      for (let i = 0; i < nodes.length; i += 1) {
        const u = nodes[i];
        const pu = coord.get(u.id);
        for (let j = i + 1; j < nodes.length; j += 1) {
          const v = nodes[j];
          const pv = coord.get(v.id);
          let dx = pu.x - pv.x;
          let dy = pu.y - pv.y;
          let dist = Math.hypot(dx, dy);
          if (dist < 1e-4) {
            dx = (fnv1aHash(u.id) % 2 === 0 ? 1 : -1) * 0.5;
            dy = (fnv1aHash(v.id) % 2 === 0 ? 1 : -1) * 0.5;
            dist = Math.hypot(dx, dy);
          }
          const minSep = u.radiusPx + v.radiusPx + 14;
          const rep = (k * k) / Math.max(dist, minSep * 0.5);
          const extraOverlap = dist < minSep ? (minSep - dist) * 0.45 : 0;
          const fx = (dx / dist) * (rep * 0.08 + extraOverlap);
          const fy = (dy / dist) * (rep * 0.08 + extraOverlap);
          disp.get(u.id).x += fx;
          disp.get(u.id).y += fy;
          disp.get(v.id).x -= fx;
          disp.get(v.id).y -= fy;
        }
      }
      // Edge spring attraction (weighted slightly by sharedCount).
      for (const e of edges) {
        const ps = coord.get(e.source);
        const pt = coord.get(e.target);
        if (!ps || !pt) continue;
        const dx = ps.x - pt.x;
        const dy = ps.y - pt.y;
        const dist = Math.max(1e-4, Math.hypot(dx, dy));
        const attr = ((dist * dist) / k) * (0.045 + Math.min(0.04, e.sharedCount * 0.005));
        const fx = (dx / dist) * attr;
        const fy = (dy / dist) * attr;
        disp.get(e.source).x -= fx;
        disp.get(e.source).y -= fy;
        disp.get(e.target).x += fx;
        disp.get(e.target).y += fy;
      }

      const temp = Math.max(1.5, (1 - iter / iterations) * 18);
      for (const n of nodes) {
        const p = coord.get(n.id);
        const d = disp.get(n.id);
        const len = Math.hypot(d.x, d.y);
        if (len > 0) {
          const step = Math.min(len, temp);
          p.x += (d.x / len) * step;
          p.y += (d.y / len) * step;
        }
      }
    }
  }

  // Normalize bounded coordinates cleanly inside viewport with radius margin.
  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
  for (const p of coord.values()) {
    if (p.x < minX) minX = p.x;
    if (p.x > maxX) maxX = p.x;
    if (p.y < minY) minY = p.y;
    if (p.y > maxY) maxY = p.y;
  }
  const spanX = Math.max(1e-6, maxX - minX);
  const spanY = Math.max(1e-6, maxY - minY);
  const margin = 28;
  const targetW = Math.max(60, plotW - margin * 2);
  const targetH = Math.max(60, plotH - margin * 2);

  for (const n of nodes) {
    const p = coord.get(n.id);
    const nx = nodes.length === 1 || spanX <= 1e-5 ? 0.5 : (p.x - minX) / spanX;
    const ny = nodes.length === 1 || spanY <= 1e-5 ? 0.5 : (p.y - minY) / spanY;
    positions.set(n.id, {
      x: round4(pad.left + margin + nx * targetW),
      y: round4(pad.top + margin + ny * targetH),
      isMissingFeaturePoint: false,
    });
  }

  return {
    mode: 'structural',
    axesAreSpatial: false,
    fallbackReason,
    width,
    height,
    pad,
    xAxis: null,
    yAxis: null,
    missingFeatureCount: 0,
    positions,
    axisDisclaimer:
      'Non-spatial topological overlap layout; edges denote shared window memberships, not anatomical tracts or cortical distance.',
  };
}

/**
 * Ticketed selection controller ensuring stale tickets after graph replacement
 * or view disposal never resolve to stale member/node selections.
 */
export function createMapperSelectionState() {
  let ticket = 0;
  let graph = null;
  let nodeById = new Map();
  let edgeByKey = new Map();
  let selectedNodeId = null;
  let selectedEdgeKey = null;
  let disposed = false;

  return {
    replaceGraph(preparedGraph) {
      if (disposed) return null;
      ticket += 1;
      selectedNodeId = null;
      selectedEdgeKey = null;
      nodeById = new Map();
      edgeByKey = new Map();
      graph = preparedGraph?.status === 'AVAILABLE' ? preparedGraph : null;
      if (graph) {
        for (const n of graph.nodes) nodeById.set(n.id, n);
        for (const e of graph.edges) edgeByKey.set(e.key, e);
      }
      return ticket;
    },

    getTicket() {
      return ticket;
    },

    getSelectedNode() {
      return selectedNodeId ? nodeById.get(selectedNodeId) || null : null;
    },

    getSelectedEdge() {
      return selectedEdgeKey ? edgeByKey.get(selectedEdgeKey) || null : null;
    },

    selectNode(nodeId, suppliedTicket = ticket) {
      if (disposed) return { ok: false, reason: 'DISPOSED', node: null };
      if (suppliedTicket !== ticket) return { ok: false, reason: 'STALE_SELECTION', node: null };
      if (nodeId === null || nodeId === '') {
        selectedNodeId = null;
        selectedEdgeKey = null;
        return { ok: true, cleared: true, node: null, ticket };
      }
      const node = nodeById.get(nodeId);
      if (!node) return { ok: false, reason: 'NODE_NOT_FOUND', node: null };
      selectedNodeId = node.id;
      selectedEdgeKey = null;
      return {
        ok: true,
        cleared: false,
        node,
        sourceId: graph.sourceId,
        frame: graph.frame,
        ticket,
      };
    },

    selectEdge(edgeKey, suppliedTicket = ticket) {
      if (disposed) return { ok: false, reason: 'DISPOSED', edge: null };
      if (suppliedTicket !== ticket) return { ok: false, reason: 'STALE_SELECTION', edge: null };
      if (!edgeKey) {
        selectedEdgeKey = null;
        return { ok: true, cleared: true, edge: null, ticket };
      }
      const edge = edgeByKey.get(edgeKey);
      if (!edge) return { ok: false, reason: 'EDGE_NOT_FOUND', edge: null };
      selectedEdgeKey = edge.key;
      return {
        ok: true,
        edge,
        sourceId: graph.sourceId,
        frame: graph.frame,
        ticket,
      };
    },

    selectMember(nodeId, memberOrKey, suppliedTicket = ticket) {
      if (disposed) return { ok: false, reason: 'DISPOSED' };
      if (suppliedTicket !== ticket) return { ok: false, reason: 'STALE_SELECTION' };
      const node = nodeById.get(nodeId);
      if (!node) return { ok: false, reason: 'NODE_NOT_FOUND' };
      const key =
        typeof memberOrKey === 'string'
          ? memberOrKey
          : memberOrKey && typeof memberOrKey === 'object'
            ? mapperMemberKey(memberOrKey)
            : null;
      if (!key) return { ok: false, reason: 'INVALID_MEMBER' };
      const match = node.members.find((m) => m.memberKey === key);
      if (!match) return { ok: false, reason: 'MEMBER_NOT_IN_NODE' };
      selectedNodeId = node.id;
      selectedEdgeKey = null;
      return {
        ok: true,
        nodeId: node.id,
        memberKey: match.memberKey,
        member: {
          subject: match.subject,
          condition: match.condition,
          window: match.window,
          start_s: match.start_s,
        },
        sourceId: graph.sourceId,
        frame: graph.frame,
        ticket,
      };
    },

    destroy() {
      disposed = true;
      ticket += 1;
      graph = null;
      nodeById.clear();
      edgeByKey.clear();
      selectedNodeId = null;
      selectedEdgeKey = null;
    },
  };
}

/**
 * Deterministic color blending awake (#3b9dff) to sedated (#ff636b) without
 * any external dependencies or non-deterministic rounding.
 */
export function mapperAwakeFractionColor(fraction) {
  const t = isFiniteNumber(fraction) ? Math.max(0, Math.min(1, fraction)) : 0.5;
  // fraction = 1 -> all awake (#3b9dff); fraction = 0 -> all sedated (#ff636b).
  const r = Math.round(255 * (1 - t) + 59 * t);
  const g = Math.round(99 * (1 - t) + 157 * t);
  const b = Math.round(107 * (1 - t) + 255 * t);
  return `rgb(${r}, ${g}, ${b})`;
}

export { mapperMemberKey, TOPOLOGY_LIMITS };
