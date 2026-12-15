const fs = require("node:fs");
const path = require("node:path");
const { criarEstadoModo, atualizarModo, REGRAS_ESCOLTA } = require("./match-rules.cjs");

const maps = new Map();

function rayBrush(brush, origin, direction, maxDist) {
  const bounds = brush.bounds;
  for (let i = 0; i < 3; i++) {
    const end = origin[i] + direction[i] * maxDist;
    if (Math.max(origin[i], end) < bounds[i] || Math.min(origin[i], end) > bounds[i + 3]) return maxDist;
  }
  let entry = 0, exit = maxDist;
  const planes = brush.planes;
  for (let i = 0; i < planes.length; i += 4) {
    const from = planes[i + 3] - planes[i] * origin[0] - planes[i + 1] * origin[1] - planes[i + 2] * origin[2];
    const velocity = planes[i] * direction[0] + planes[i + 1] * direction[1] + planes[i + 2] * direction[2];
    if (Math.abs(velocity) < 1e-7) {
      if (from < -0.0001) return maxDist;
    } else if (velocity < 0) {
      entry = Math.max(entry, from / velocity);
    } else {
      exit = Math.min(exit, from / velocity);
    }
    if (entry > exit) return maxDist;
  }
  return entry > 0.001 ? entry : maxDist;
}

function buildMeshGrid(positionsArr, colIndicesArr, cellSize = 6.0) {
  const positions = Float32Array.from(positionsArr);
  const indices = Int32Array.from(colIndicesArr);
  const triCount = (indices.length / 3) | 0;
  let minX = Infinity, minY = Infinity, minZ = Infinity;
  let maxX = -Infinity, maxY = -Infinity, maxZ = -Infinity;
  for (let i = 0; i < indices.length; i++) {
    const p = indices[i] * 3;
    const x = positions[p], y = positions[p + 1], z = positions[p + 2];
    if (x < minX) minX = x; if (x > maxX) maxX = x;
    if (y < minY) minY = y; if (y > maxY) maxY = y;
    if (z < minZ) minZ = z; if (z > maxZ) maxZ = z;
  }
  minX -= 0.5; minZ -= 0.5; maxX += 0.5; maxZ += 0.5;
  const nx = Math.max(1, Math.ceil((maxX - minX) / cellSize));
  const nz = Math.max(1, Math.ceil((maxZ - minZ) / cellSize));
  const invCell = 1 / cellSize;
  const buckets = Array.from({ length: nx * nz }, () => []);

  for (let t = 0; t < triCount; t++) {
    const i0 = indices[t * 3] * 3;
    const i1 = indices[t * 3 + 1] * 3;
    const i2 = indices[t * 3 + 2] * 3;
    const tMinX = Math.min(positions[i0], positions[i1], positions[i2]);
    const tMaxX = Math.max(positions[i0], positions[i1], positions[i2]);
    const tMinZ = Math.min(positions[i0 + 2], positions[i1 + 2], positions[i2 + 2]);
    const tMaxZ = Math.max(positions[i0 + 2], positions[i1 + 2], positions[i2 + 2]);
    const x0 = Math.max(0, Math.min(nx - 1, Math.floor((tMinX - minX) * invCell)));
    const x1 = Math.max(0, Math.min(nx - 1, Math.floor((tMaxX - minX) * invCell)));
    const z0 = Math.max(0, Math.min(nz - 1, Math.floor((tMinZ - minZ) * invCell)));
    const z1 = Math.max(0, Math.min(nz - 1, Math.floor((tMaxZ - minZ) * invCell)));
    for (let cz = z0; cz <= z1; cz++) {
      const row = cz * nx;
      for (let cx = x0; cx <= x1; cx++) buckets[row + cx].push(t);
    }
  }
  const cells = buckets.map(b => (b.length ? Int32Array.from(b) : null));
  return {
    positions, indices, triCount,
    minX, minY, minZ, maxX, maxY, maxZ,
    cellSize, invCell, nx, nz, cells,
    stamps: new Uint32Array(triCount),
    stamp: 0,
  };
}

function rayTriangle(positions, indices, tri, ox, oy, oz, dx, dy, dz, bestDist) {
  const i0 = indices[tri * 3] * 3;
  const i1 = indices[tri * 3 + 1] * 3;
  const i2 = indices[tri * 3 + 2] * 3;
  const v0x = positions[i0], v0y = positions[i0 + 1], v0z = positions[i0 + 2];
  const e1x = positions[i1] - v0x, e1y = positions[i1 + 1] - v0y, e1z = positions[i1 + 2] - v0z;
  const e2x = positions[i2] - v0x, e2y = positions[i2 + 1] - v0y, e2z = positions[i2 + 2] - v0z;

  const px = dy * e2z - dz * e2y;
  const py = dz * e2x - dx * e2z;
  const pz = dx * e2y - dy * e2x;
  const det = e1x * px + e1y * py + e1z * pz;
  if (det < 1e-7) return bestDist; // Front-face culling matches Unity MeshCollider

  const invDet = 1 / det;
  const tx = ox - v0x, ty = oy - v0y, tz = oz - v0z;
  const u = (tx * px + ty * py + tz * pz) * invDet;
  if (u < -1e-4 || u > 1.0001) return bestDist;

  const qx = ty * e1z - tz * e1y;
  const qy = tz * e1x - tx * e1z;
  const qz = tx * e1y - ty * e1x;
  const v = (dx * qx + dy * qy + dz * qz) * invDet;
  if (v < -1e-4 || u + v > 1.0001) return bestDist;

  const t = (e2x * qx + e2y * qy + e2z * qz) * invDet;
  return t > 0.001 && t < bestDist ? t : bestDist;
}

function rayMeshGrid(grid, ox, oy, oz, dx, dy, dz, maxDist) {
  let tMin = 0, tMax = maxDist;
  const axes = [
    [ox, dx, grid.minX, grid.maxX],
    [oy, dy, grid.minY - 0.5, grid.maxY + 0.5],
    [oz, dz, grid.minZ, grid.maxZ],
  ];
  for (let i = 0; i < 3; i++) {
    const [o, d, lo, hi] = axes[i];
    if (Math.abs(d) < 1e-8) {
      if (o < lo || o > hi) return maxDist;
    } else {
      let t0 = (lo - o) / d;
      let t1 = (hi - o) / d;
      if (t0 > t1) { const tmp = t0; t0 = t1; t1 = tmp; }
      if (t0 > tMin) tMin = t0;
      if (t1 < tMax) tMax = t1;
      if (tMin > tMax) return maxDist;
    }
  }

  let best = maxDist;
  const { positions, indices, cells, nx, nz, minX, minZ, cellSize, invCell, stamps } = grid;

  // Fast O(1) path for vertical casts (e.g. groundY)
  if (Math.abs(dx) < 1e-6 && Math.abs(dz) < 1e-6) {
    const cx = Math.floor((ox - minX) * invCell);
    const cz = Math.floor((oz - minZ) * invCell);
    if (cx < 0 || cx >= nx || cz < 0 || cz >= nz) return maxDist;
    const cell = cells[cz * nx + cx];
    if (!cell) return maxDist;
    for (let i = 0; i < cell.length; i++) {
      best = rayTriangle(positions, indices, cell[i], ox, oy, oz, dx, dy, dz, best);
    }
    return best;
  }

  grid.stamp = (grid.stamp + 1) >>> 0;
  if (grid.stamp === 0) {
    stamps.fill(0);
    grid.stamp = 1;
  }
  const stamp = grid.stamp;

  const sx = ox + dx * tMin;
  const sz = oz + dz * tMin;
  let cx = Math.max(0, Math.min(nx - 1, Math.floor((sx - minX) * invCell)));
  let cz = Math.max(0, Math.min(nz - 1, Math.floor((sz - minZ) * invCell)));

  const stepX = dx > 1e-8 ? 1 : dx < -1e-8 ? -1 : 0;
  const stepZ = dz > 1e-8 ? 1 : dz < -1e-8 ? -1 : 0;
  const tDeltaX = stepX !== 0 ? Math.abs(cellSize / dx) : Infinity;
  const tDeltaZ = stepZ !== 0 ? Math.abs(cellSize / dz) : Infinity;
  let tMaxX = stepX > 0 ? tMin + (minX + (cx + 1) * cellSize - sx) / dx
    : stepX < 0 ? tMin + (minX + cx * cellSize - sx) / dx : Infinity;
  let tMaxZ = stepZ > 0 ? tMin + (minZ + (cz + 1) * cellSize - sz) / dz
    : stepZ < 0 ? tMin + (minZ + cz * cellSize - sz) / dz : Infinity;
  if (tMaxX < tMin) tMaxX = tMin;
  if (tMaxZ < tMin) tMaxZ = tMin;

  let tCurr = tMin;
  const maxSteps = nx + nz + 4;
  for (let s = 0; s < maxSteps; s++) {
    if (cx < 0 || cx >= nx || cz < 0 || cz >= nz || tCurr > best) break;
    const cell = cells[cz * nx + cx];
    if (cell) {
      for (let i = 0; i < cell.length; i++) {
        const tri = cell[i];
        if (stamps[tri] === stamp) continue;
        stamps[tri] = stamp;
        best = rayTriangle(positions, indices, tri, ox, oy, oz, dx, dy, dz, best);
      }
    }
    if (tMaxX < tMaxZ) {
      tCurr = tMaxX;
      tMaxX += tDeltaX;
      cx += stepX;
    } else {
      tCurr = tMaxZ;
      tMaxZ += tDeltaZ;
      cz += stepZ;
    }
  }
  return best;
}

function readMap(mode, mapId = "padrao") {
  const assetName = mapId === "alpha" ? "reconstruido" : mode;
  if (!maps.has(assetName)) {
    const file = path.join(__dirname, "../Assets/Resources/TheDrs/Maps", assetName + ".json");
    const data = JSON.parse(fs.readFileSync(file, "utf8"));
    if (data.positions && data.colIndices) {
      data.meshGrid = buildMeshGrid(data.positions, data.colIndices, 6.0);
      delete data.positions;
      delete data.visIndices;
      delete data.visTiles;
      delete data.colIndices;
      delete data.tiles;
      delete data.tileSurfaces;
      delete data.tileColors;
    } else {
      // Geometry for rendering stays in the Unity resource. The server keeps the collision planes.
      delete data.vertices;
      delete data.colors;
      delete data.tiles;
    }
    maps.set(assetName, data);
  }
  return maps.get(assetName);
}

function worldRay(room, ox, oy, oz, dx, dy, dz, maxDist) {
  if (!room?.map) return maxDist;
  let distance = maxDist;
  if (room.map.meshGrid) {
    distance = rayMeshGrid(room.map.meshGrid, ox, oy, oz, dx, dy, dz, distance);
  } else if (room.map.solids) {
    const origin = [ox, oy, oz];
    const direction = [dx, dy, dz];
    for (const brush of room.map.solids) distance = rayBrush(brush, origin, direction, distance);
  }
  const state = room.state;
  if (state.tipo === "escolta" && distance > 0.001) {
    const { posicao: p, direcao: forward } = state;
    const flat = Math.hypot(forward.x, forward.z) || 1;
    const side = { x: forward.z / flat, y: 0, z: -forward.x / flat };
    const up = {
      x: forward.y * side.z,
      y: forward.z * side.x - forward.x * side.z,
      z: -forward.y * side.x,
    };
    const rx = ox - p.x, ry = oy - p.y, rz = oz - p.z;
    const localOrigin = [
      rx * side.x + rz * side.z,
      rx * up.x + ry * up.y + rz * up.z,
      rx * forward.x + ry * forward.y + rz * forward.z,
    ];
    const localDirection = [
      dx * side.x + dz * side.z,
      dx * up.x + dy * up.y + dz * up.z,
      dx * forward.x + dy * forward.y + dz * forward.z,
    ];
    const payload = {
      bounds: [-1.4, 0, -2.4, 1.4, 2.55, 2.4],
      planes: [1, 0, 0, 1.4, -1, 0, 0, 1.4, 0, 1, 0, 2.55, 0, -1, 0, 0, 0, 0, 1, 2.4, 0, 0, -1, 2.4],
    };
    distance = rayBrush(payload, localOrigin, localDirection, distance);
  }
  return distance;
}

function groundY(room, point, maxDrop = 5, fallback = point.y) {
  const castFrom = point.y + 0.65;
  const distance = worldRay(room, point.x, castFrom, point.z, 0, -1, 0, maxDrop);
  return distance < maxDrop ? castFrom - distance : fallback;
}

function clearLine(room, a, b) {
  const dx = b.x - a.x, dy = b.y - a.y, dz = b.z - a.z;
  const distance = Math.hypot(dx, dy, dz);
  if (distance < 0.001) return true;
  return worldRay(room, a.x, a.y, a.z, dx / distance, dy / distance, dz / distance, distance) >= distance - 0.015;
}

function spawnsFor(room, team) {
  const map = room.map;
  if (!map) return null;
  if (room.mode === "controle") {
    const custom = team === 0 ? map.blueControle : map.redControle;
    if (custom && custom.length) return custom;
  }
  if (room.mode === "escolta") {
    const stages = team === 0 ? map.blueStages : map.redStages;
    if (stages && stages.length) {
      const stage = Math.max(0, Math.min(stages.length - 1, room.state.checkpointsCapturados || 0));
      if (stages[stage] && stages[stage].length) return stages[stage];
    }
  }
  return team === 0 ? map.blue : map.red;
}

function createRoom(mode, now, mapId = "padrao", key = mode) {
  const effectiveMapId = mode === "treino" ? "padrao" : mapId;
  const map = mode === "treino" ? null : readMap(mode, effectiveMapId);
  const opts = map ? {
    pontoCentral: { ...map.zone, raio: map.zoneRadius || 6 },
    rotaCarga: { pontos: map.route, checkpoints: map.checkpoints },
  } : null;
  const room = {
    key, mode, mapId: effectiveMapId, map, opts, players: new Map(), objects: [], nextObject: 1,
    state: criarEstadoModo(mode, opts), time: 0, last: now, finishedAt: 0,
  };
  return room;
}

function stepRoom(room, now, spawn, heal) {
  const dt = Math.max(0, Math.min(0.25, (now - room.last) / 1000));
  room.last = now;
  if (!room.players.size) return dt;
  if (room.finishedAt && now - room.finishedAt >= 12000) {
    room.state = criarEstadoModo(room.mode, room.opts);
    room.finishedAt = 0;
    room.objects = [];
    for (const player of room.players.values()) spawn(player, true);
  }
  if (room.finishedAt) return dt;
  room.time += dt;
  const presence = [...room.players.values()].map(player => ({
    id: player.id, team: player.team, alive: player.hp > 0, pos: player,
  }));
  const result = atualizarModo(room.state, presence, room.time, dt);
  for (const id of result.curarDaCarga) heal(room.players.get(id), REGRAS_ESCOLTA.curaPorSegundo * dt);
  if (result.reiniciarRodada) {
    room.objects = [];
    for (const player of room.players.values()) spawn(player);
  }
  if (room.state.vencedor != null) room.finishedAt = now;
  return dt;
}

function objective(room) {
  const s = room.state;
  if (s.tipo === "treino") return { mode: room.mode, mapId: room.mapId, winner: -1 };
  const shared = {
    mode: room.mode, mapId: room.mapId, alpha: Boolean(room.map?.alpha),
    winner: s.vencedor ?? -1, overtime: s.prorrogacao, fuse: s.pavioProrrogacao, contested: s.contestado,
  };
  if (s.tipo === "escolta") return {
    ...shared, position: s.posicao, forward: s.direcao, clock: s.tempoRestante,
    checkpoints: s.checkpointsCapturados, distance: s.distancia / s.comprimentoTotal,
    objectiveState: s.estadoCarga, blue: s.atacantesNoRaio, red: s.defensoresNoRaio,
    speedLevel: s.nivelVelocidade, totalLength: s.comprimentoTotal, traveled: s.distancia,
  };
  return {
    ...shared, position: room.map.zone, clock: s.desbloqueioRestante, owner: s.dono ?? -1,
    round: s.rodada, scoreBlue: s.rodadas[0], scoreRed: s.rodadas[1], capture: s.progressoCaptura,
    progressBlue: s.progresso[0], progressRed: s.progresso[1], interval: s.intervaloRodada,
    blue: s.jogadoresNoPonto[0], red: s.jogadoresNoPonto[1], zoneRadius: room.map.zoneRadius || 6,
  };
}

module.exports = { createRoom, worldRay, clearLine, groundY, spawnsFor, stepRoom, objective };
