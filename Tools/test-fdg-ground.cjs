// Run with node --test Tools/test-fdg-ground.cjs after exporting the map.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createRoom, groundY, worldRay } = require("../Server/match-world.cjs");

const room = createRoom("controle", Date.now(), "alpha");

const clubAngle = -38 * Math.PI / 180;
function clubPoint(u,v) {
  const a = Math.cos(clubAngle), b = Math.sin(clubAngle);
  return {x:-30.5+a*u-b*v, y:1.3, z:27+b*u+a*v};
}

function clubFloor(u,v) {
  const height = groundY(room,clubPoint(u,v),6,null);
  assert.notEqual(height,null,`Missing ground at (${u}, ${v})`);
  return height;
}

test("children's pool has a continuous bed and a dry timber apron", () => {
  for (let u = 1; u <= 10; u += .5) {
    for (let v = -22.5; v <= -16; v += .5) {
      assert.ok(Math.abs(clubFloor(u,v)-.15)<.01,`Unexpected floor at (${u}, ${v})`);
    }
    for (const v of [-24,-15]) assert.ok(clubFloor(u,v) > .95);
  }
});

test("both pool gates leave a clear path through the railing", () => {
  for (const [u,v,dx,dz] of [[-29,2,1,0],[10.2,-31.1,-.6,.8]]) {
    for (const offset of [-.85,0,.85]) {
      const start = clubPoint(u-dx*2-dz*offset,v-dz*2+dx*offset);
      const end = clubPoint(u+dx*2-dz*offset,v+dz*2+dx*offset);
      for (const height of [1.45,1.95,2.6]) {
        assert.equal(worldRay(room,start.x,height,start.z,(end.x-start.x)/4,0,(end.z-start.z)/4,4),4);
      }
    }
  }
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

test("wading shelf, deep pool and island follow the new waterline", () => {
  for (const [u,v,expected] of [[-20,-8,.46],[-10,-12,.46],[-20,-12,-.45],
    [-28,-26,-.45],[-10,-32,-.45],[-13,-23,1.055],[-24,-16,1.055]]) {
    for (let dx = -.5; dx <= .5; dx += .1) {
      assert.ok(Math.abs(clubFloor(u+dx,v)-expected)<.01,`Unexpected depth at (${u+dx}, ${v})`);
    }
  }
});

test("stairs, bridge, ramp and gate connect to their landings", () => {
  for (const path of [
    [[-28,2],[-42,2],[-53.2,4.8]],
    [[-12.8,17],[-12.8,21.4],[-21,22.7],[-40.8,22.7]],
    [[15,11.78],[18,11.78],[21,15.3],[29,15.1]],
    [[9,-29.5],[18.1,-41.45]],
    [[15.43,-10.1],[19.5,-13.5]],
    [[-9.9,-20.2],[.2,-31.2]]
  ]) {
    let previous=clubFloor(...path[0]);
    for (let i=1;i<path.length;i++) {
      const [x,y]=path[i-1], [u,v]=path[i];
      const n=Math.ceil(Math.hypot(u-x,v-y)/.08);
      for(let j=1;j<=n;j++) {
        const a=x+(u-x)*j/n, b=y+(v-y)*j/n;
        const h=clubFloor(a,b);
        assert.ok(Math.abs(h-previous)<.2,`Step at (${a}, ${b}) from ${previous} to ${h}`);
        previous=h;
      }
    }
  }
});

test("club terrace, gym and timber apron have clear pedestrian routes", () => {
  const angle = -38*Math.PI/180;
  const a = Math.cos(angle), b = Math.sin(angle);
  for (const [u,v,len] of [[-13,-3,9],[7.76,-8,15],[7,-31,4]]) {
    for (const y of [1.34,1.8,2.5,3.04]) {
      assert.equal(worldRay(room,-30.5+a*u-b*v,y,27+b*u+a*v,-b,0,a,len),len);
    }
  }
});
