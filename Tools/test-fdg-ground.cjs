// Run with node --test Tools/test-fdg-ground.cjs after exporting the map.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createRoom, groundY, worldRay } = require("../Server/match-world.cjs");

const room = createRoom("controle", Date.now(), "alpha");

test("children's pool has a continuous bed and dry deck around the narrow end", () => {
  const angle = -38 * Math.PI / 180;
  const cos = Math.cos(angle), sin = Math.sin(angle);
  function surface(u, v) {
    const p = { x: -30.5 + cos*u - sin*v, y: 1.3, z: 27 + sin*u + cos*v };
    const h = groundY(room, p, 6, null);
    assert.notEqual(h, null);
    return h;
  }
  for (let u = 1.5; u <= 11; u += 0.5) {
    for (let v = -25; v <= -17; v += 0.5) {
      assert.ok(Math.abs(surface(u, v) - 0.15) < 0.05, `Unexpected floor at (${u}, ${v})`);
    }
    for (const v of [-26, -16]) assert.ok(surface(u, v) > 0.95);
  }
  assert.ok(surface(-1, -17.5) > 0.95);
  assert.ok(surface(-1, -21) < 0.25);
});

test("west pool fence leaves the entrance clear", () => {
  function across(z) {
    const h = groundY(room, { x: -81, y: 1.3, z }, 6, null);
    return worldRay(room, -83, h + 0.55, z, 1, 0, 0, 4);
  }
  for (let z = 19.5; z <= 21.5; z += 0.25) assert.equal(across(z), 4);
  for (const z of [17.5, 22.5]) assert.ok(across(z) < 3);
});
const yaw = 2 * Math.PI / 180;
const c = Math.cos(yaw), s = Math.sin(yaw);

function fieldPoint(u, v) {
  return { x: 31.5 + c*u - s*v, y: 3.5, z: -38.5 + s*u + c*v };
}

function floor(u, v) {
  const h = groundY(room, fieldPoint(u, v), 10, null);
  assert.notEqual(h, null, `Missing ground at (${u}, ${v})`);
  return h;
}

test("society entrance is open from the pavilion to the far touchline", () => {
  const turf = floor(0, 0);
  for (let v = -1; v <= 1; v += 0.5) {
    const p = fieldPoint(-16, v);
    for (const height of [0.25, 0.7, 1.2, 1.8, 2.1]) {
      assert.equal(worldRay(room, p.x, turf + height, p.z, c, 0, s, 24), 24);
    }
    for (let u = -16; u <= 8; u += 0.1) {
      assert.ok(Math.abs(floor(u, v) - turf) < 0.12, `Step at (${u}, ${v})`);
    }
  }
});

test("the skate deck meets the surrounding lawn without an outer trench", () => {
  for (let degree = 0; degree < 360; degree += 2) {
    const a = degree * Math.PI / 180;
    const lip = (4.95 - 0.65*Math.sin(a)) * (1 - 0.44*Math.abs(Math.cos(a))**2.7);
    const height = r => floor(14.5 + r*Math.cos(a), -3.5 + r*Math.sin(a));
    const deck = height(lip + 1);
    for (const offset of [1.9, 2.2, 2.5, 3, 3.5]) {
      const r = lip + offset;
      if (14.5 + r*Math.cos(a) <= 10) continue; // hedge and field fence
      assert.ok(Math.abs(height(r) - deck) < 0.1, `Uneven edge at ${degree} degrees`);
    }
  }
});

test("outdoor pool beds support players across adjacent triangles", () => {
  for (const [x, z, expected] of [[-50.32,25.99,-0.45],[-55,26,-0.45],[-39.49,7.37,0.15]]) {
    for (let dx = -0.6; dx <= 0.6; dx += 0.1) {
      const h = groundY(room, {x:x+dx,y:1.25,z}, 6, null);
      assert.ok(h !== null && Math.abs(h-expected) < 0.01, `Missing bed at ${x+dx}, ${z}`);
    }
  }
});

test("club terrace, gym and pool gate have clear pedestrian routes", () => {
  const angle = -38*Math.PI/180;
  const a = Math.cos(angle), b = Math.sin(angle);
  for (const [u,v,len] of [[-13,-3,9],[7.76,-8,15],[7,-31,4]]) {
    for (const y of [1.34,1.8,2.5,3.04]) {
      assert.equal(worldRay(room,-30.5+a*u-b*v,y,27+b*u+a*v,-b,0,a,len),len);
    }
  }
});

test("the circular pool deck carries players across the former bar pit", () => {
  for (let x = -57; x <= -51; x += 0.1) {
    const h = groundY(room, {x, y:1.3, z:14.45}, 6, null);
    assert.ok(h !== null && Math.abs(h - 1.044) < .01, `Missing deck at x=${x}`);
  }
});
