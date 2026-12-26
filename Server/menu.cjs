const fs = require('node:fs');
const path = require('node:path');

// Tactical thumbnails use the same world coordinates as the simulation.
function diagram(room) {
  const map=room.map;
  const paths=room.mode==='escolta'?map.route:[map.zone];
  const points=[...paths,...map.blue.map(p=>p.pos),...map.red.map(p=>p.pos)];
  const xs=points.map(p=>p.x),zs=points.map(p=>-p.z);
  const left=Math.min(...xs),right=Math.max(...xs),top=Math.min(...zs),bottom=Math.max(...zs);
  const size=Math.max(35,(right-left)*.6,(bottom-top)*1.15);
  const unit=size/100;
  const x=(left+right)/2-size,y=(top+bottom-size)/2;
  const svg=[`<svg xmlns="http://www.w3.org/2000/svg" viewBox="${x} ${y} ${2*size} ${size}"><rect x="${x}" y="${y}" width="${2*size}" height="${size}" fill="#111c25"/>`];
  const circle=(cx,cy,r,color)=>svg.push(`<circle cx="${cx}" cy="${cy}" r="${r}" fill="${color}"/>`);
  for(const {bounds:[x0,y0,z0,x1,y1,z1]} of map.solids||[]){
    if(y1-y0>.8)svg.push(`<rect x="${x0}" y="${-z1}" width="${x1-x0}" height="${z1-z0}" fill="#304153"/>`);
  }
  const trees=map.treeCrowns||[];
  for(let i=0;i<trees.length;i+=5)circle(trees[i],-trees[i+2],trees[i+3],'#28463f');
  const towers=map.towers||[];
  for(let i=0;i<towers.length;i+=7)circle(towers[i],-towers[i+2],10,'#526473');
  if(room.mode==='escolta'){
    svg.push(`<polyline points="${paths.map(p=>p.x+','+(-p.z)).join(' ')}" stroke="#fba752" stroke-width="${unit*1.7}" fill="none"/>`);
  }else circle(map.zone.x,-map.zone.z,Math.max(map.zoneRadius||6,unit*4),'#efa246');
  for(const {pos} of map.blue)circle(pos.x,-pos.z,unit*2,'#6abbff');
  for(const {pos} of map.red)circle(pos.x,-pos.z,unit*2,'#ff7466');
  return Buffer.from(svg.join('')+'</svg>');
}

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
  for(const [key,room] of rooms)if(room.map){
    files.set('/menu/plan/'+key.replace(':','-')+'.svg',{type:'image/svg+xml',body:diagram(room)});
  }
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
    const home = /^\/join\/[A-Z0-9]{6}\/?$/i.test(url.pathname) || (['/', '/index.html'].includes(url.pathname) && !url.searchParams.has('modo'));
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
