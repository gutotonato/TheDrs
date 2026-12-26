const fs = require('node:fs');
const path = require('node:path');

// The WebGL files and lobby always refer to the same in-memory build snapshot.
module.exports = function menuRouter({rooms, heroes, maxPlayers, catalogPath, precompressed, indexBody}) {
  const directory = path.join(__dirname,'Menu');
  const types = {'.woff2':'font/woff2','.js':'text/javascript; charset=utf-8',
    '.css':'text/css; charset=utf-8','.html':'text/html; charset=utf-8'};
  const files = new Map();
  for (const name of fs.readdirSync(directory)) {
    const type = types[path.extname(name)];
    if (type) files.set('/menu/'+name, {type,body:fs.readFileSync(path.join(directory,name))});
  }
  files.set('/menu/city.png',{type:'image/png',body:fs.readFileSync(path.join(__dirname,
    '../Assets/Resources/TheDrs/Maps/MenuCity.png'))});
  const build = {};
  for (const [file,asset] of precompressed) {
    const name = path.basename(file);
    build[name] = '/Build/'+name+'?v='+asset.etag.slice(1,-1);
  }
  const version = indexBody?.toString().match(/productVersion:\s*"([^"]+)"/)?.[1];
  const weapons = fs.existsSync(catalogPath) ? JSON.parse(fs.readFileSync(catalogPath,'utf8')).weapons.map(
    ({label,category,magazineSize,rpm,damage,range,fovAim})=>({label,category,magazineSize,rpm,damage,range,fovAim})) : [];
  const json = value=>({type:'application/json; charset=utf-8',body:Buffer.from(JSON.stringify(value))});
  files.set('/menu/config',json({build,version,weapons,heroes,region:process.env.THEDRS_REGION || ''}));

  return function serveMenu(req,res,url) {
    const home = ['/', '/index.html'].includes(url.pathname) && !url.searchParams.has('modo');
    let entry = files.get(home ? '/menu/index.html' : url.pathname);
    if (url.pathname === '/menu/status') {
      entry=json({capacity:maxPlayers,playing:Object.fromEntries(
        Array.from(rooms,([key,room])=>[key,room.players.size]))});
    }
    if (!entry) return false;
    res.writeHead(200,{'Content-Type':entry.type,'Content-Length':entry.body.length,
      'Cache-Control':entry.type.startsWith('font/')?'public, max-age=86400':'no-store'});
    res.end(req.method==='HEAD'?undefined:entry.body);
    return true;
  };
};
