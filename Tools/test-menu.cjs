const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const menuRouter = require('../Server/menu.cjs');

function setup() {
  const players = new Map();
  const serve = menuRouter({
    rooms: new Map([['escolta:alpha', {players}]]),
    maxPlayers: 10, heroes: ['Maruan'],
    catalogPath: path.resolve(__dirname, '../Assets/Resources/TheDrs/Weapons/Catalog.json'),
    indexBody: Buffer.from('productVersion: "1.2.3"'),
    precompressed: new Map([['Build/Web.wasm', {etag:'"abc"'}]])
  });
  function request(route, method='GET') {
    const response = {
      writeHead(status, headers) { this.status = status; this.headers = headers; },
      end(body) { this.body = body; }
    };
    return serve({method}, response, new URL(route, 'http://localhost')) && response;
  }
  return {request, players};
}

test('o menu preserva links diretos e restringe os arquivos servidos', () => {
  const {request} = setup();
  assert.match(request('/').body.toString(), /id="command"/);
  assert.equal(request('/index.html').status, 200);
  assert.equal(request('/?modo=escolta&mapa=alpha'), false);
  assert.equal(request('/menu/sandbox-pvp.cjs'), false);
  const head = request('/menu/menu.js', 'HEAD');
  assert.equal(head.body, undefined);
  assert.equal(head.headers['Content-Length'], request('/menu/menu.js').body.length);
});

test('o menu recebe a versão, a URL do build e os dados de exibição das armas', () => {
  const {request} = setup();
  const config = JSON.parse(request('/menu/config').body);
  assert.equal(config.version, '1.2.3');
  assert.equal(config.build['Web.wasm'], '/Build/Web.wasm?v=abc');
  assert.deepEqual(config.heroes, ['Maruan']);
  assert.ok(config.weapons.length);
  assert.deepEqual(Object.keys(config.weapons[0]).sort(),
    ['category','damage','fovAim','label','magazineSize','range','rpm']);
});

test('ocupação acompanha a entrada e a saída de jogadores', () => {
  const {request,players} = setup();
  const status = () => JSON.parse(request('/menu/status').body);
  assert.equal(status().capacity, 10);
  players.set('id', {});
  assert.equal(status().playing['escolta:alpha'], 1);
  players.clear();
  assert.equal(status().playing['escolta:alpha'], 0);
});
