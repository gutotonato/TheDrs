const { clearLine, groundY, worldRay } = require("./match-world.cjs");

// Values from DoutoresGame/client/src/game/heroes/{bauru,kinho,lucas-sorro}.ts.
const heroes = [
  { hp: 450, cost: 1600, e: 20, f: 12 },
  { hp: 200, cost: 1600, e: 6, f: 12 },
  { hp: 500, cost: 1500, e: 10, f: 8 },
];

function resetHero(p, clearCharge = false) {
  p.maxHp = heroes[p.character].hp;
  p.hp = p.maxHp;
  p.shield = 0;
  p.eReady = p.fReady = p.effectUntil = p.ultimateUntil = p.shieldUntil = p.rollUntil = 0;
  p.markBlue = p.markRed = 0;
  p.dodgeUntil = 0;
  p.moveX = p.moveZ = 0;
  p.car = null;
  p.effect = "";
  p.charge = clearCharge ? 0 : p.charge || 0;
}

function gain(p, amount) {
  if (p.ultimateUntil > 0) return;
  p.charge = Math.min(heroes[p.character].cost, p.charge + amount);
}

function heal(p, amount, charge = false) {
  if (p.hp <= 0) return;
  const amountHealed = Math.min(amount, p.maxHp - p.hp);
  p.hp += amountHealed;
  if (charge) gain(p, amountHealed);
}

function enemy(p, target) {
  return target !== p && target.hp > 0 && (p.room.mode === "treino" || target.team !== p.team);
}

function at(p, height = 0) {
  return { x: p.x, y: p.y + height, z: p.z };
}

function impulse(target, from, distance, now) {
  if (!target.room || target.hp <= 0) return;
  const dx = target.x - from.x, dz = target.z - from.z;
  const length = Math.hypot(dx, dz);
  if (length < 0.01) return;
  target.rollX = dx / length * distance / 0.25;
  target.rollZ = dz / length * distance / 0.25;
  target.rollLast = now;
  target.rollUntil = now + 250;
}

function addObject(p, type, start, velocity, until) {
  const object = {
    ...start, ...velocity, type, until, owner: p, room: p.room,
    id: "effect-" + p.room.nextObject++, team: p.team, hp: type === "car" ? 100 : 1,
  };
  p.room.objects.push(object);
  return object;
}

function use(p, input, targets, now, api) {
  const bits = input.abilities | 0;
  const hero = heroes[p.character];
  if (p.car) {
    if (input.fire && p.car.until - now < 9850) p.car.detonate = true;
    if (input.jump) p.car.jump = true;
    return;
  }
  if (p.ultimateUntil > now) return;
  const heading = api.aim(p, input);
  if ((bits & 1) && p.charge >= hero.cost) {
    p.charge = 0;
    p.ultimateUntil = now + [4000, 10000, 15000][p.character];
    p.reloadingUntil = 0;
    if (p.character === 1) {
      p.car = addObject(p, "car", { x: p.x + heading.dx * 0.65, y: p.y + 0.15, z: p.z + heading.dz * 0.65 },
        { vx: 0, vy: 0, vz: 0 }, p.ultimateUntil);
    } else if (p.character === 2) {
      p.effect = "";
      p.effectUntil = 0;
      p.nextShot = now;
      p.shield = 300;
      p.shieldUntil = p.ultimateUntil;
    }
    return;
  }
  if ((bits & 2) && p.eReady <= now) {
    if (p.character === 0) {
      const eye = Math.hypot(input.ox - p.x, input.oy - p.y, input.oz - p.z) < 4.5
        ? { x: input.ox, y: input.oy, z: input.oz } : at(p, 1.5);
      const { x, y, z } = eye;
      const { hit } = api.traceRay(p, x, y, z, heading.dx, heading.dy, heading.dz, targets, { range: 30, damage: 0, hs: 1 });
      if (hit && hit.target.type !== "car") {
        if (p.team === 0 || p.room.mode === "treino") hit.target.markBlue = now + 15000;
        else hit.target.markRed = now + 15000;
        if (p.room.mode === "treino") hit.target.markRed = now + 15000;
        p.eReady = now + 35000;
      } else {
        p.eReady = now + 20000;
      }
    } else if (p.character === 1) {
      const length = Math.hypot(p.moveX, p.moveZ);
      const yaw = p.yaw * Math.PI / 180;
      p.rollX = 15 * (length > 0.1 ? p.moveX / length : Math.sin(yaw));
      p.rollZ = 15 * (length > 0.1 ? p.moveZ / length : Math.cos(yaw));
      p.rollUntil = now + 400;
      p.rollLast = now;
      p.dodgeUntil = p.rollUntil;
      p.dodgeYaw = Math.atan2(p.rollX, p.rollZ) * 180 / Math.PI;
      const gun = api.guns[p.weapon];
      if (gun) {
        const amount = gun.capacity - p.magazines[p.weapon];
        p.magazines[p.weapon] = gun.capacity;
        p.reserves[p.weapon] = Math.max(0, p.reserves[p.weapon] - amount);
        p.reloadingUntil = 0;
        p.ammoRevision++;
      }
      p.eReady = now + hero.e * 1000;
    } else {
      p.effect = "drink";
      p.effectUntil = now + 2000;
      p.eReady = now + hero.e * 1000;
      p.reloadingUntil = 0;
    }
  }
  if ((bits & 4) && p.fReady <= now) {
    p.fReady = now + hero.f * 1000;
    if (p.character === 0) {
      p.shield = 150;
      p.shieldUntil = now + 6000;
    } else if (p.character === 1) {
      p.effect = "rapid";
      p.effectUntil = now + 5000;
    } else {
      const from = at(p, p.crouching ? 1.0 : 1.45);
      addObject(p, "can", from, { vx: heading.dx * 16, vy: heading.dy * 16 + 4.8, vz: heading.dz * 16 }, now + 5000);
    }
  }
}

function movement(p, now) {
  if (p.car) return 0;
  if (p.effect === "drink" && p.effectUntil > now) return 0.5;
  if (p.ultimateUntil > now) return p.character === 2 ? 1.4 : 0.5;
  return 1;
}

function explode(object, now, targets, api) {
  const car = object.type === "car";
  const radius = car ? 5 : 4;
  const peak = car ? 400 : 90;
  for (const target of targets) {
    if (!enemy(object.owner, target)) continue;
    const body = at(target, 0.9);
    const distance = Math.hypot(body.x - object.x, body.y - object.y, body.z - object.z);
    if (distance > radius || !clearLine(object.room, object, body)) continue;
    api.applyHits(object.owner, [{ target, damage: peak * (1 - 0.75 * distance / radius) }], now);
    impulse(target, object, car ? 1.7 : 0.95, now);
  }
  if (car) {
    object.owner.car = null;
    object.owner.ultimateUntil = 0;
  }
  object.type = "blast";
  object.size = radius;
  object.until = now + 440;
}

function step(room, now, dt, targets, api) {
  for (const p of room.players.values()) {
    if (p.hp <= 0) continue;
    if (p.shieldUntil <= now) p.shield = 0;
    const rollStep = (Math.min(now, p.rollUntil) - (p.rollLast || 0)) / 1000;
    if (p.rollUntil && rollStep > 0) {
      p.rollLast = Math.min(now, p.rollUntil);
      const distance = Math.hypot(p.rollX, p.rollZ) * rollStep;
      if (distance > 0.001) {
        const dx = p.rollX * rollStep / distance, dz = p.rollZ * rollStep / distance;
        const allowed = Math.max(0, worldRay(room, p.x, p.y + 0.68, p.z, dx, 0, dz, distance + 0.31) - 0.31);
        p.x += dx * allowed;
        p.z += dz * allowed;
        p.y = groundY(room, p, 1.15);
        p.motionRevision++;
      }
    }
    if (p.ultimateUntil && p.ultimateUntil <= now) p.ultimateUntil = 0;
    if (p.effect === "drink" && p.effectUntil > now) heal(p, 75 * dt, true);
    if (p.character !== 0 || p.ultimateUntil <= now) continue;
    const heading = p.look || { dx: 0, dy: 0, dz: 1 };
    const source = at(p, 1.25);
    for (const target of targets) {
      if (!enemy(p, target)) continue;
      const chest = at(target, 1.05);
      const dx = chest.x - source.x, dy = chest.y - source.y, dz = chest.z - source.z;
      const range = Math.hypot(dx, dy, dz);
      if (range > 10 || dx * heading.dx + dy * heading.dy + dz * heading.dz < range * 0.78 ||
          !clearLine(room, source, chest)) continue;
      api.applyHits(p, [{ target, damage: 50 * dt }], now);
      if (target.rollUntil <= now) impulse(target, p, 1.2, now);
    }
  }

  for (const o of room.objects) {
    if (o.type === "blast") continue;
    if (o.type === "car" && (o.hp <= 0 || o.owner.hp <= 0 || o.owner.car !== o)) {
      if (o.owner.car === o) {
        o.owner.car = null;
        o.owner.ultimateUntil = 0;
      }
      o.until = 0;
      continue;
    }
    if (o.detonate || o.until <= now) {
      explode(o, now, targets, api);
      continue;
    }
    if (o.type === "car") {
      o.vx = o.owner.moveX * 8;
      o.vz = o.owner.moveZ * 8;
      if (o.jump && o.grounded) o.vy = 5.5;
      o.jump = false;
    }
    o.vy -= 13 * dt;
    const distance = Math.hypot(o.vx, o.vy, o.vz) * dt;
    if (distance <= 0.0001) continue;
    const d = [o.vx, o.vy, o.vz].map(v => v * dt / distance);
    const hit = worldRay(room, o.x, o.y, o.z, ...d, distance);
    if (o.type === "can") {
      const touched = targets.some(target => enemy(o.owner, target) &&
        Math.hypot(o.x + d[0] * hit - target.x, o.y + d[1] * hit - target.y - 0.9, o.z + d[2] * hit - target.z) < 0.55 &&
        clearLine(room, o, at(target, 0.9)));
      o.x += d[0] * hit;
      o.y += d[1] * hit;
      o.z += d[2] * hit;
      if (hit < distance || o.y < (room.map ? -40 : 0) || touched) explode(o, now, targets, api);
    } else {
      const horizontal = Math.hypot(o.vx, o.vz) * dt;
      if (horizontal > 0.0001) {
        const nx = o.vx * dt / horizontal, nz = o.vz * dt / horizontal;
        const step = Math.max(0, worldRay(room, o.x, o.y + 0.14, o.z, nx, 0, nz, horizontal + 0.25) - 0.25);
        o.x += nx * step;
        o.z += nz * step;
        o.yaw = Math.atan2(nx, nz) * 180 / Math.PI;
      }
      const floor = room.map ? groundY(room, o, 5, -40) : 0;
      o.y = Math.max(o.y + o.vy * dt, floor + 0.12);
      o.grounded = o.y <= floor + 0.135;
      if (o.grounded) o.vy = 0;
    }
  }
  room.objects = room.objects.filter(o => o.until > now);
}

module.exports = { heroes, resetHero, gain, heal, enemy, use, movement, step, impulse };
