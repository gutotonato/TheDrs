const http = require("node:http");
const fs = require("node:fs");
const path = require("node:path");
const zlib = require("node:zlib");
const { randomUUID, createHash } = require("node:crypto");
const world = require("./match-world.cjs");
const abilities = require("./hero-abilities.cjs");

const webRoot = path.resolve(__dirname, "../Builds/Web");
const catalogPath = path.resolve(__dirname, "../Assets/Resources/TheDrs/Weapons/Catalog.json");
const port = Number(process.argv[2] || 8767);
const host = process.argv[3] || "127.0.0.1";
const maxPlayers = 10;
const roomDefs = [
  ["treino", "treino", "padrao"],
  ["escolta", "escolta", "padrao"],
  ["controle", "controle", "padrao"],
  ["escolta:alpha", "escolta", "alpha"],
  ["controle:alpha", "controle", "alpha"],
];
const rooms = new Map(roomDefs.map(([key, mode, mapId]) => [key, world.createRoom(mode, Date.now(), mapId, key)]));

// Load all 17 weapons from Catalog.json (index 0 = unarmed)
function loadGuns() {
  const list = [null];
  try {
    const data = JSON.parse(fs.readFileSync(catalogPath, "utf8"));
    for (const w of data.weapons || []) {
      list.push({
        id: w.id,
        capacity: Number(w.magazineSize) || 30,
        reserve: Number(w.reserveSize) || 120,
        reload: Math.round((Number(w.reloadSeconds) || 2.0) * 1000),
        delay: Math.max(45, Math.round(60000 / Math.max(30, Number(w.rpm) || 300))),
        damage: Number(w.damage) || 25,
        hs: Number(w.headshotMultiplier) || 1.6,
        pellets: Math.max(1, Number(w.pellets) || 1),
        spreadDeg: Number(w.hipSpread) || 1.2,
        aimSpreadDeg: Number(w.aimSpread) || 0.3,
        range: Number(w.range) || 70,
        automatic: Boolean(w.automatic),
      });
    }
  } catch (err) {
    console.warn("Falha ao ler Catalog.json, usando fallback:", err.message);
  }
  return list;
}

const guns = loadGuns();
const maxWeapon = guns.length - 1;
const spawnPoints = [
  [0, 0, 0], [0, 10, 180], [-8, 5, 80], [8, 5, -80],
  [-8, -6, 45], [8, 16, -135], [-9, 15, 130], [9, -7, -45],
  [-13, 20, 120], [13, -12, -60],
];
const mime = {
  ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8", ".png": "image/png", ".ico": "image/x-icon",
  ".wasm": "application/wasm", ".data": "application/octet-stream",
};
const precompressed = new Map();

function warmBuildCache() {
  const buildDir = path.join(webRoot, "Build");
  if (!fs.existsSync(buildDir)) return;
  for (const name of fs.readdirSync(buildDir)) {
    const full = path.join(buildDir, name);
    const stat = fs.statSync(full);
    if (!stat.isFile()) continue;
    const raw = fs.readFileSync(full);
    const etag = '"' + createHash("sha1").update(raw).digest("hex").slice(0, 16) + '"';
    const br = zlib.brotliCompressSync(raw, { params: { [zlib.constants.BROTLI_PARAM_QUALITY]: 5 } });
    const gz = zlib.gzipSync(raw, { level: 6 });
    precompressed.set(full, {
      raw, br, gz, etag, mtime: stat.mtime.toUTCString(),
      type: mime[path.extname(full)] || "application/octet-stream",
    });
  }
}
warmBuildCache();

// Bind Unity's generated HTML to the same snapshot as the compressed files.
// A rebuild reuses Web.wasm, Web.data and both JS filenames.
const indexPath = path.join(webRoot, "index.html");
function versionedIndex() {
  if (!fs.existsSync(indexPath)) return null;
  let html = fs.readFileSync(indexPath, "utf8");
  for (const [file, asset] of precompressed) {
    const name = "/" + path.basename(file);
    html = html.replaceAll(JSON.stringify(name), JSON.stringify(name + "?v=" + asset.etag.slice(1, -1)));
  }
  return Buffer.from(html);
}
const indexBody = versionedIndex();
const serveMenu = require("./menu.cjs")({
  rooms, heroes: abilities.heroes, maxPlayers, catalogPath, precompressed, indexBody,
});

// 3 Training Range Targets: Close (8m), Mid Strafing (18m), Far Sniper Target (34m)
const practiceTargets = [
  { id: "target-close", character: 1, weapon: 1, holster: 9, baseX: -2.2, x: -2.2, y: 0, z: 8, yaw: 180, pitch: 0, hp: 100, spawn: 1, strafe: 0, speed: 0, crouching: false, aiming: false },
  { id: "target-mid", character: 2, weapon: 9, holster: 1, baseX: 2.8, x: 2.8, y: 0, z: 18, yaw: 180, pitch: 0, hp: 100, spawn: 1, strafe: 3.4, speed: 1.05, crouching: false, aiming: true },
  { id: "target-far", character: 0, weapon: Math.min(17, maxWeapon), holster: 1, baseX: 0, x: 0, y: 0, z: 34, yaw: 180, pitch: 0, hp: 100, spawn: 1, strafe: 2.2, speed: 0.72, crouching: true, aiming: true },
];

function number(value, min, max, fallback = 0) {
  return Number.isFinite(value) ? Math.max(min, Math.min(max, value)) : fallback;
}

function spawn(player, clearCharge = false) {
  if (player.room.map) {
    const teamSpawns = world.spawnsFor(player.room, player.team);
    const { pos, yaw } = teamSpawns[Math.floor(player.slot / 2) % teamSpawns.length];
    Object.assign(player, pos, { yaw });
    player.y = world.groundY(player.room, player, 6, pos.y);
  } else {
    [player.x, player.z, player.yaw] = spawnPoints[player.slot];
    player.y = 0;
  }
  player.pitch = 0;
  abilities.resetHero(player, clearCharge);
  player.deadUntil = 0;
  player.spawn = (player.spawn || 0) + 1;
  player.magazines = guns.map(gun => gun?.capacity || 0);
  player.reserves = guns.map(gun => gun?.reserve || 0);
  player.reloadingUntil = 0;
  player.nextShot = 0;
  player.crouching = false;
  player.aiming = false;
  player.grounded = true;
}

function addPlayer(room, now, character, member) {
  const players = room.players;
  const occupied = new Set([...players.values()].map(player => player.slot));
  const slot = member?.slot ?? spawnPoints.findIndex((_, index) => !occupied.has(index));
  if (slot < 0) return null;
  const startWeapon = maxWeapon >= 9 ? 9 : Math.min(1, maxWeapon);
  const player = {
    id: member?.id ?? randomUUID(), room, slot, team: slot % 2, stamp: now, character, weapon: startWeapon, holster: Math.min(1, maxWeapon),
    automatic: true, aiming: false, crouching: false, shots: 0, swings: 0, hits: 0, hurt: 0, dry: 0,
    kills: 0, deaths: 0, damage: 0, headshot: 0, range: 0, y: 0, pitch: 0,
    ammoRevision: 0, motionRevision: 0,
  };
  spawn(player);
  players.set(player.id, player);
  return player;
}

function tickPractice(now) {
  const sec = now / 1000;
  for (const t of practiceTargets) {
    if (t.hp <= 0 && now >= (t.deadUntil || 0)) {
      t.hp = 100;
      t.markBlue = t.markRed = 0;
      t.spawn++;
    }
    if (t.hp > 0 && t.strafe > 0) {
      t.x = t.baseX + Math.sin(sec * t.speed) * t.strafe;
    }
  }
}

function view(player, now, viewer, own = false) {
  const record = {
    id: player.id,
    character: player.character || 0,
    weapon: player.character === 2 && player.ultimateUntil > now ? 0 : player.weapon || 0,
    holster: player.holster || 0,
    x: player.x || 0,
    y: player.y || 0,
    z: player.z || 0,
    yaw: player.yaw || 0,
    pitch: player.pitch || 0,
    hp: Math.ceil((player.hp ?? 100) + (player.shield || 0)),
    maxHp: player.maxHp || 100,
    shield: Math.ceil(player.shield || 0),
    team: player.team ?? -1,
    marked: (viewer.team === 0 ? player.markBlue : player.markRed) > now,
    goat: player.character === 2 && player.ultimateUntil > now,
    drink: player.effect === "drink" && player.effectUntil > now,
    reflux: player.character === 0 && player.ultimateUntil > now,
    dodge: Math.max(0, (player.dodgeUntil || 0) - now) / 400,
    dodgeYaw: player.dodgeYaw || 0,
    spawn: player.spawn || 1,
    aiming: Boolean(player.aiming),
    crouching: Boolean(player.crouching),
    grounded: player.grounded !== false,
    automatic: Boolean(player.automatic),
    shots: player.shots || 0,
    swings: player.swings || 0,
    hits: player.hits || 0,
    hurt: player.hurt || 0,
    dry: player.dry || 0,
    kills: player.kills || 0,
    deaths: player.deaths || 0,
    damage: player.damage || 0,
    headshot: player.headshot || 0,
    range: player.range || 0,
    reload: Math.max(0, (player.reloadingUntil || 0) - now) / 1000,
  };
  if (own) {
    const hero = abilities.heroes[player.character];
    record.ammo = player.magazines[player.weapon] || 0;
    record.reserve = player.reserves[player.weapon] || 0;
    record.respawn = Math.max(0, (player.deadUntil || 0) - now) / 1000;
    record.charge = player.charge / hero.cost;
    record.cooldownE = Math.max(0, player.eReady - now) / 1000;
    record.cooldownF = Math.max(0, player.fReady - now) / 1000;
    record.speed = abilities.movement(player, now);
    record.rapid = player.effect === "rapid" && player.effectUntil > now;
    record.carId = player.car?.id || "";
    record.ammoRevision = player.ammoRevision;
    record.motionRevision = player.motionRevision;
  }
  return record;
}

function updateMovement(player, input, elapsed, now) {
  if (player.car || player.rollUntil > now) return;
  const targetX = number(input.x, -235, 235, player.x);
  const targetZ = number(input.z, -235, 235, player.z);
  const dx = targetX - player.x;
  const dz = targetZ - player.z;
  const distance = Math.hypot(dx, dz);
  // Do not award a fresh displacement allowance for every incoming packet.
  const fraction = Math.min(1, (elapsed * 9.5 + (player.room.custom ? 0 : 0.25)) / Math.max(distance, 0.001));
  const travel = distance * fraction;
  let targetY = player.room.map ? number(input.y, -100, 100, player.y) : number(input.y, 0, 4.5, 0);
  if (player.room.custom) {
    const rise=elapsed*12, fall=elapsed*38;
    targetY=Math.min(player.y+rise,Math.max(player.y-fall,targetY));
    const floor=player.room.map ? world.groundY(player.room,player,6,player.y-3) : 0;
    targetY=Math.max(floor,Math.min(floor+3,targetY));
  }
  const blocked = travel > 0.001 && player.room.map && !world.clearLine(player.room,
    { x: player.x, y: player.y + 0.65, z: player.z },
    { x: player.x + dx * fraction, y: targetY + 0.65, z: player.z + dz * fraction });
  if (!blocked) {
    player.x += dx * fraction;
    player.z += dz * fraction;
  }
  player.y = targetY;
  player.grounded = input.grounded !== false;
  player.yaw = number(input.yaw, -360, 360, player.yaw);
  player.pitch = number(input.pitch, -65, 65, player.pitch);
}

function finishReload(player, now) {
  if (!player.reloadingUntil || now < player.reloadingUntil) return;
  const index = player.weapon;
  const gun = guns[index];
  if (gun) {
    if (player.reserves[index] <= 0) player.reserves[index] = gun.reserve;
    const loaded = Math.min(gun.capacity - player.magazines[index], player.reserves[index]);
    player.magazines[index] += loaded;
    player.reserves[index] -= loaded;
  }
  player.reloadingUntil = 0;
}

function aim(player, input) {
  const yaw = (player.yaw * Math.PI) / 180;
  const fallbackX = Math.sin(yaw), fallbackZ = Math.cos(yaw);
  let dx = number(input.dx, -1, 1, fallbackX);
  let dy = number(input.dy, -1, 1, 0);
  let dz = number(input.dz, -1, 1, fallbackZ);
  const length = Math.hypot(dx, dy, dz);
  if (length < 0.001) [dx, dy, dz] = [fallbackX, 0, fallbackZ];
  else [dx, dy, dz] = [dx / length, dy / length, dz / length];
  return { dx, dy, dz };
}

function traceRay(player, ox, oy, oz, dx, dy, dz, targets, gun) {
  const start = Math.max(0, (player.x - ox) * dx + (player.z - oz) * dz - 0.7);
  let best = null;
  let end = world.worldRay(player.room, ox, oy, oz, dx, dy, dz, gun.range);
  const volumes = [
    [0.38, 0.29, 1.0, false],
    [0.81, 0.33, 1.0, false],
    [1.21, 0.36, 1.0, false],
    [1.60, 0.24, gun.hs, true],
  ];
  for (const target of targets) {
    if (!abilities.enemy(player, target)) continue;
    const ty = target.y || 0;
    const cs = target.crouching ? 0.68 : 1.0;
    const body = target.type === "car" ? [[0.12, 0.39, 1, false]] : volumes;
    for (const [height, radius, multiplier, isHead] of body) {
      const rx = target.x - ox;
      const ry = ty + height * cs - oy;
      const rz = target.z - oz;
      const center = rx * dx + ry * dy + rz * dz;
      const remainder = radius * radius - (rx * rx + ry * ry + rz * rz - center * center);
      if (remainder < 0) continue;
      const entry = center - Math.sqrt(remainder);
      if (entry < start || entry >= end) continue;
      best = { target, damage: Math.round(gun.damage * multiplier), headshot: isHead };
      end = entry;
    }
  }
  return { hit: best, end };
}

function shoot(player, input, targets, gun) {
  const base = aim(player, input);
  let ox = number(input.ox, -245, 245, player.x);
  let oy = number(input.oy, player.y - 1.5, player.y + 4, (player.y || 0) + 1.45);
  let oz = number(input.oz, -245, 245, player.z);
  if (Math.hypot(ox - player.x, oz - player.z) > 8) [ox, oy, oz] = [player.x, (player.y || 0) + 1.45, player.z];

  if (player.room.custom && (Math.hypot(ox-player.x,oz-player.z)>5 ||
      (player.room.map && !world.clearLine(player.room,{x:player.x,y:player.y+1.4,z:player.z},{x:ox,y:oy,z:oz})))) {
    [ox,oy,oz]=[player.x,player.y+(player.crouching?1:1.45),player.z];
  }

  // Build orthonormal basis for shotgun pellet spread
  const rightLen = Math.hypot(base.dz, base.dx);
  const rx = rightLen > 0.001 ? base.dz / rightLen : 1;
  const rz = rightLen > 0.001 ? -base.dx / rightLen : 0;
  const ux = -base.dy * rz;
  const uy = base.dz * rx - base.dx * rz;
  const uz = base.dy * rx;

  const spreadRad = ((player.aiming ? gun.aimSpreadDeg : gun.spreadDeg) * (player.crouching ? 0.7 : 1.0) * Math.PI) / 180;
  const hitsByTarget = new Map();
  let shortest = gun.range;

  for (let p = 0; p < gun.pellets; p++) {
    let dx = base.dx, dy = base.dy, dz = base.dz;
    if (gun.pellets > 1 && p > 0) {
      const a = Math.random() * Math.PI * 2;
      const r = Math.sqrt(Math.random()) * spreadRad;
      const sx = Math.cos(a) * r, sy = Math.sin(a) * r;
      dx += rx * sx + ux * sy;
      dy += uy * sy;
      dz += rz * sx + uz * sy;
      const len = Math.hypot(dx, dy, dz) || 1;
      dx /= len; dy /= len; dz /= len;
    }
    const { hit, end } = traceRay(player, ox, oy, oz, dx, dy, dz, targets, gun);
    if (end < shortest) shortest = end;
    if (hit) {
      const prev = hitsByTarget.get(hit.target) || { target: hit.target, damage: 0, headshot: false };
      prev.damage += hit.damage;
      prev.headshot = prev.headshot || hit.headshot;
      hitsByTarget.set(hit.target, prev);
    }
  }
  player.range = shortest;
  return [...hitsByTarget.values()];
}

function melee(player, input, targets, goat = false) {
  const heading = aim(player, input);
  let closest = goat ? 1.29 : 2.25;
  let hit = null;
  for (const target of targets) {
    if (!abilities.enemy(player, target)) continue;
    const dx = target.x - player.x, dz = target.z - player.z;
    const distance = Math.hypot(dx, dz);
    const alignment = dx * heading.dx + dz * heading.dz;
    if (distance < closest && Math.abs(target.y - player.y) < 1.5 && alignment >= distance * 0.30
      && world.clearLine(player.room, { x: player.x, y: player.y + 1, z: player.z }, { x: target.x, y: target.y + 1, z: target.z })) {
      hit = { target, damage: goat ? 45 : 38, headshot: false };
      closest = distance;
    }
  }
  return hit ? [hit] : [];
}

function applyHits(player, results, now) {
  if (!results || results.length === 0) return;
  let totalApplied = 0;
  let anyHead = false;
  for (const { target, damage, headshot } of results) {
    if (target.hp <= 0) continue;
    const shieldDamage = Math.min(damage, target.shield || 0);
    target.shield = (target.shield || 0) - shieldDamage;
    const dealt = shieldDamage + Math.min(damage - shieldDamage, target.hp);
    totalApplied += dealt;
    anyHead = anyHead || headshot;
    target.hurt = (target.hurt || 0) + 1;
    target.hp = Math.max(0, target.hp - (damage - shieldDamage));
    if (target.hp <= 0) {
      if (target.type === "car") continue;
      target.deadUntil = now + (target.room?.map ? 8000 + (target.room.state.prorrogacao ? 3000 : 0) : 2600);
      target.deaths = (target.deaths || 0) + 1;
      target.reloadingUntil = 0;
      player.kills++;
    }
  }
  if (totalApplied > 0) {
    abilities.gain(player, totalApplied);
    player.damage = Math.max(1, Math.round(totalApplied));
    player.headshot = anyHead ? 1 : 0;
    player.hits++;
  }
}

function processAction(player, input, elapsed, targets, now) {
  if (player.room.finishedAt || player.room.state.intervaloRodada > 0) return;
  if (!player.room.custom && input.switchTeam === true && player.room.mode !== "treino" && now >= (player.nextTeamSwitch || 0)) {
    player.team = player.team === 0 ? 1 : 0;
    player.nextTeamSwitch = now + 1500;
    spawn(player, false);
    return;
  }
  const character = Math.round(number(input.character, 0, 2, player.character));
  if (character !== player.character) {
    player.character = character;
    spawn(player, true);
    return;
  }
  if (player.hp <= 0) {
    if (now >= player.deadUntil) spawn(player);
    return;
  }
  updateMovement(player, input, elapsed, now);
  if (player.room.map && player.y < -43) {
    player.hp = 0;
    player.shield = 0;
    player.deadUntil = now + 8000 + (player.room.state.prorrogacao ? 3000 : 0);
    player.deaths++;
    return;
  }
  player.moveX = number(input.moveX, -1, 1);
  player.moveZ = number(input.moveZ, -1, 1);
  player.look = aim(player, input);
  const weapon = Math.round(number(input.weapon, 0, maxWeapon, player.weapon));
  player.holster = Math.round(number(input.holster, 0, maxWeapon, player.holster));
  if (player.weapon !== weapon) {
    player.reloadingUntil = 0;
    player.weapon = weapon;
    player.nextShot = Math.max(player.nextShot, now + 100);
  }
  player.aiming = input.aiming === true;
  player.crouching = input.crouching === true;
  const gun = guns[weapon];
  player.automatic = Boolean(gun && gun.automatic && input.automatic === true);

  finishReload(player, now);
  abilities.use(player, input, targets, now, abilityApi);
  const ultimate = player.ultimateUntil > now;
  if (player.car || player.dodgeUntil > now || (player.character === 0 && ultimate) ||
      (player.effect === "drink" && player.effectUntil > now)) return;
  if (ultimate && player.character === 2) {
    if ((input.melee || input.fire) && now >= player.nextShot) {
      player.nextShot = now + 500;
      player.swings++;
      const hits = melee(player, input, targets, true);
      applyHits(player, hits, now);
      if (hits.length) abilities.impulse(hits[0].target, player, 0.62, now);
    }
    return;
  }
  if (gun && input.reload === true && !player.reloadingUntil && player.magazines[weapon] < gun.capacity) {
    if (player.reserves[weapon] <= 0) player.reserves[weapon] = gun.reserve;
    player.reloadingUntil = now + gun.reload;
  }

  if (player.reloadingUntil || now < player.nextShot) return;

  if (input.melee === true) {
    player.nextShot = now + 450;
    player.swings++;
    applyHits(player, melee(player, input, targets), now);
  } else if (gun && input.fire === true) {
    const delay = player.effect === "rapid" && player.effectUntil > now
      ? Math.min(gun.delay, Math.max(gun.delay / 1.5, 1000 / 12)) : gun.delay;
    player.nextShot = now + Math.max(35, delay - 20);
    if (player.magazines[weapon] <= 0) {
      player.dry++;
      return;
    }
    player.magazines[weapon]--;
    player.shots++;
    applyHits(player, shoot(player, input, targets, gun), now);
  }
}

function reply(response, status, value) {
  response.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store" });
  response.end(JSON.stringify(value));
}

const abilityApi = { aim, traceRay, applyHits, guns };

function targetsFor(room) {
  const targets = !room.custom && room.mode === "treino" && room.players.size === 1 ? [...practiceTargets] : [...room.players.values()];
  return targets.concat(room.objects.filter(o => o.type === "car"));
}

const lobby = require("./lobby.cjs")({createRoom:world.createRoom,reply});
const hz = Math.max(30, Math.min(60, Number(process.env.THEDRS_TICK_HZ) || 30));
function simulate(room,now) {
  const dt = world.stepRoom(room, now, spawn, (player, amount) => abilities.heal(player, amount, true));
  if (!room.finishedAt && !(room.state.intervaloRodada > 0)) abilities.step(room, now, dt, targetsFor(room), abilityApi);
}

setInterval(() => {
  const now = Date.now();
  lobby.step(now,simulate);
  tickPractice(now);
  for (const room of rooms.values()) {
    for (const [id, player] of room.players) {
      if (now - player.stamp > 12000) room.players.delete(id);
    }
    if (room.players.size === 0) {
      if (room.time > 0) rooms.set(room.key, world.createRoom(room.mode, now, room.mapId, room.key));
      continue;
    }
    simulate(room,now);
  }
}, Math.round(1000/hz)).unref();

async function tick(request, response, room) {
  let input;
  try {
    let size = 0;
    const chunks = [];
    for await (const chunk of request) {
      size += chunk.length;
      if (size > 4096) { reply(response, 413, { error: "Mensagem grande demais" }); return; }
      chunks.push(chunk);
    }
    input = JSON.parse(Buffer.concat(chunks).toString("utf8"));
    if (!input || typeof input !== "object" || Array.isArray(input)) throw new Error("Formato inválido");
  } catch {
    reply(response, 400, { error: "Mensagem inválida" });
    return;
  }
  const now = Date.now();
  let member;
  if (input.ticket || input.round) {
    const auth=lobby.authorize(input,now);
    if (!auth) return reply(response,403,{error:"Sessão ou rodada inválida."});
    ({room,member}=auth);
    input.initial=!input.id;
    input.id=member.id;
    input.character=member.hero;
    input.leave=false;
  }
  const players = room.players;
  let player = players.get(input.id);
  if (input.leave === true) {
    if (player) players.delete(player.id);
    reply(response, 200, {});
    return;
  }
  const joined = !player;
  if (!player) {
    if (players.size >= maxPlayers) { reply(response, 503, { error: "Sala cheia" }); return; }
    player = addPlayer(room, now, Math.round(number(input.character, 0, 2)),member);
  }
  const targets = targetsFor(room);
  if (!joined && (!member || (!input.initial && room.players.size===room.expected))) processAction(player, input, Math.min(0.35, (now - player.stamp) / 1000), targets, now);
  player.stamp = now;
  reply(response, 200, {
    self: view(player, now, player, true),
    others: targets.filter(other => other !== player && other.type !== "car").map(other => view(other, now, player)),
    objective: world.objective(room),
    objects: room.objects.map(o => ({
      id: o.id, type: o.type, x: o.x, y: o.y, z: o.z, yaw: o.yaw || 0,
      size: o.size || 0, team: o.team, hp: Math.ceil(o.hp),
    })),
    online: players.size,
  });
}

const server = http.createServer((request, response) => {
  const uri = new URL(request.url, "http://localhost");
  if (uri.pathname === "/lobby") { void lobby.handle(request,response); return; }
  if (uri.pathname === "/pvp/tick" && request.method === "POST") {
    const modo = uri.searchParams.get("modo") || "treino";
    const mapa = uri.searchParams.get("mapa") || "padrao";
    const key = modo === "treino" ? "treino" : mapa === "alpha" ? `${modo}:alpha` : modo;
    const room = rooms.get(key);
    if (!room) { reply(response, 400, { error: "Modo desconhecido" }); return; }
    void tick(request, response, room);
    return;
  }
  if (request.method !== "GET" && request.method !== "HEAD") { response.writeHead(405).end(); return; }
  if (serveMenu(request,response,uri)) return;
  let filename;
  try {
    filename = path.resolve(webRoot, "." + decodeURIComponent(uri.pathname === "/" ? "/index.html" : uri.pathname));
  } catch { response.writeHead(400).end(); return; }
  if (!filename.startsWith(webRoot + path.sep)) { response.writeHead(404).end(); return; }
  if (filename === indexPath && indexBody) {
    response.writeHead(200, {
      "Content-Type": mime[".html"],
      "Cache-Control": "no-store",
      "Content-Length": indexBody.length,
    });
    response.end(request.method === "HEAD" ? undefined : indexBody);
    return;
  }
  const cached = precompressed.get(filename);
  if (cached) {
    const accept = String(request.headers["accept-encoding"] || "");
    const enc = /\bbr\b/.test(accept) ? "br" : /\bgzip\b/.test(accept) ? "gzip" : null;
    const body = enc === "br" ? cached.br : enc === "gzip" ? cached.gz : cached.raw;
    const etag = enc ? cached.etag.slice(0, -1) + "-" + enc + '"' : cached.etag;
    const headers = {
      "Content-Type": cached.type,
      "ETag": etag,
      "Last-Modified": cached.mtime,
      "Cache-Control": uri.searchParams.get("v") === cached.etag.slice(1, -1)
        ? "public, max-age=3600, immutable" : "no-cache",
      "Vary": "Accept-Encoding",
    };
    if (enc) headers["Content-Encoding"] = enc;
    if (request.headers["if-none-match"] === etag) {
      response.writeHead(304, headers).end();
      return;
    }
    headers["Content-Length"] = body.length;
    response.writeHead(200, headers);
    if (request.method === "HEAD") { response.end(); return; }
    response.end(body);
    return;
  }
  fs.stat(filename, (error, info) => {
    if (error || !info.isFile()) { response.writeHead(404).end(); return; }
    const etag = `"${info.size.toString(16)}-${Math.floor(info.mtimeMs).toString(16)}"`;
    const isHtml = path.extname(filename) === ".html";
    const headers = {
      "Content-Type": mime[path.extname(filename)] || "application/octet-stream",
      "Content-Length": info.size,
      "ETag": etag,
      "Last-Modified": info.mtime.toUTCString(),
      "Cache-Control": isHtml ? "no-cache" : "public, max-age=3600",
    };
    if (request.headers["if-none-match"] === etag) {
      response.writeHead(304, headers).end();
      return;
    }
    response.writeHead(200, headers);
    if (request.method === "HEAD") { response.end(); return; }
    fs.createReadStream(filename).on("error", () => response.destroy()).pipe(response);
  });
});

server.listen(port, host, () => console.log(`TheDrs PvP (${guns.length - 1} armas) em http://${host}:${server.address().port}/`));
