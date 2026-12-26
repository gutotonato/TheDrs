import {actions,factor,zooms} from './options.js';
import {send} from './engine.js';
export const canvas=document.querySelector('#unity-canvas');
export const dialog=document.createElement('dialog');
dialog.id='settings';
const sight=document.createElement('canvas'),meter=document.createElement('output');
sight.width=sight.height=256;
sight.id='sight';meter.id='perf';
document.body.append(sight,meter,dialog);
export function draw(c,p,move,shot){
 const g=c.getContext('2d'), mid=c.width/2;
 g.clearRect(0,0,c.width,c.height);
 g.save();g.translate(mid,mid);g.rotate(p.angle*Math.PI/180);g.scale(p.size/100,p.size/100);
 function shape(path,width,color,opacity,edge){
   if(edge){
     g.globalAlpha=p.edgeAlpha*p.alpha*opacity/1e6;g.lineWidth=width+p.stroke*2;
     g.strokeStyle=p.edge;g.lineCap='square';g.stroke(path);
   }
   g.globalAlpha=p.alpha*opacity/1e4;g.lineCap='butt';g.strokeStyle=color;g.lineWidth=width;g.stroke(path);
 }
 const dynamic=['Cruz dinâmica','Personalizada'].includes(p.style);
 if(p.style!=='Ponto')for(const k of ['in','out']){
   if(!p[k])continue;
   const gap=p[k+'Gap']+(dynamic?move*p[k+'Move']+shot*p[k+'Shot']:0);
   const path=new Path2D();
   if(p.style.startsWith('Círculo'))path.arc(0,0,gap,0,Math.PI*2);
   else for(let i=0;i<(p.style==='T'?3:4);i++){
     const x=Math.round(Math.cos(i*Math.PI/2)),y=Math.round(Math.sin(i*Math.PI/2));
     path.moveTo(x*gap,y*gap);path.lineTo(x*(gap+p[k+'Len']),y*(gap+p[k+'Len']));
   }
   shape(path,p[k+'Width']*p.weight,p.color,p[k+'Alpha'],p.outline);
 }
 if(p.dot||p.style.toLowerCase().includes('ponto')){
   const dot=new Path2D();dot.arc(0,0,p.radius,0,Math.PI*2);
   g.globalAlpha=p.alpha*p.dotAlpha/1e4;
   if(p.dotEdge){g.strokeStyle=p.edge;g.lineWidth=p.stroke*2;g.stroke(dot)}
   g.fillStyle=p.dotColor;g.fill(dot);
 }
 g.restore();
}
export const keyName=k=>({Mouse0:'M1',Mouse1:'M3',Mouse2:'M2',Mouse3:'M4',Mouse4:'M5',WheelUp:'Roda ↑',WheelDown:'Roda ↓',Space:'Espaço'}[k]||k?.replace(/^(Key|Digit)/,'').replace(/Left$/,' E').replace(/Right$/,' D')||'—');
export function resolve(state,kind,h,w,a){
 const profiles=state[kind],rule=profiles.rules;
 const index=(a&&rule.ads!==undefined)?rule.ads:rule['w'+w]??rule['h'+h]??profiles.active;
 return profiles.list[index]||profiles.list[0];
}
let state,game=false,held=0,down=0,toggles=0,dx=0,dy=0,last=0,count=0,stamp=0,ping='—',next=0;
let weapons=[],map=new Map(),pressed=new Set();
const reset=()=>{pressed.clear();held=down=toggles=dx=dy=0};
addEventListener('blur',reset);
// Unity may renew an existing capture on each mouse press. Only release clears held actions.
document.addEventListener('pointerlockchange',()=>{if(!document.pointerLockElement)reset()});
window.addEventListener('thedrs',e=>{if(e.detail==='started')game=true});
function input(e,code,on){
 if(!game||dialog.open||!state||!map.has(code))return;
 if(code.startsWith('Mouse')&&!document.pointerLockElement)return;
 if(e.ctrlKey&&['KeyR','KeyW','KeyT'].includes(code)&&!document.pointerLockElement)return;
 e.preventDefault();
 if(on===pressed.has(code))return;
 const i=map.get(code),bit=1<<i;
 if(on){
   pressed.add(code);down|=bit;
   if(i===26)state.stats=!state.stats;
   if(i===5&&state.toggleDuck||i===6&&state.toggleSprint||i===9&&state.toggleAim)toggles^=bit;
   if(i===6)toggles&=~(1<<5);
 }else pressed.delete(code);
 held=0;
 for(const c of pressed)held|=1<<map.get(c);
}
for(const type of ['keydown','keyup','mousedown','mouseup'])window.addEventListener(type,e=>{
 if(e.repeat||e.key==='Escape')return;
 input(e,type.startsWith('key')?e.code:'Mouse'+e.button,type.endsWith('down'));
},true);
window.addEventListener('wheel',e=>{
 if(!document.pointerLockElement)return;
 const code=e.deltaY<0?'WheelUp':'WheelDown';
 input(e,code,true);input(e,code,false);
},{passive:false});
window.addEventListener('mousemove',e=>{
 if(game&&!dialog.open&&document.pointerLockElement){dx+=e.movementX;dy-=e.movementY}
});
const lock=canvas.requestPointerLock?.bind(canvas);
if(lock)canvas.requestPointerLock=function(...args){
 if(document.pointerLockElement===canvas)return Promise.resolve();
 if(!state?.raw)return lock(...args);
 return lock({unadjustedMovement:true})?.catch(err=>err.name==='NotSupportedError'?lock():Promise.reject(err));
};
let sy=0;
window.drsControl={
 keys(i){
   if(dialog.open){reset();return 0}
   if(i){
     const mask=(state.toggleDuck<<5)|(state.toggleSprint<<6)|(state.toggleAim<<9);
     return (held&~mask)|toggles;
   }
   const bits=down;down=0;return bits;
 },
 look(i,h,w,a,b){
   if(i)return sy;
   const p=resolve(state,'mouse',h,w,a).data,t=performance.now(),dt=Math.max(1,t-last);last=t;
   const zoom=weapons[w-1]?.zoom||0;
   const smoothing=p.smooth?1-Math.exp(-dt/p.smooth):1;
   const s=factor(p,a,w,b,zoom)*smoothing;
   const x=dx*p.x*s*(p.invertX?-1:1);sy=dy*p.y*s*(p.invertY?-1:1);
   dx*=1-smoothing;dy*=1-smoothing;return x;
 },
 hud(h,w,a,s,b,v){
   sight.hidden=!v||dialog.open;
   if(!sight.hidden)draw(sight,resolve(state,'aim',h,w,a).data,Math.min(1,s/6),b);
   const now=performance.now();count++;
   if(now-stamp>600){
     const ms=(now-stamp)/count;count=0;stamp=now;
     meter.textContent=[state.stats?Math.round(1000/ms)+' FPS · '+ms.toFixed(1)+' ms':'',state.ping?'HTTP '+ping:''].filter(Boolean).join('   ');
   }
   if(state.ping&&now>next){
     next=now+6000;
     fetch('/menu/status',{signal:AbortSignal.timeout(4000)}).then(r=>ping=r.ok?Math.round(performance.now()-now)+' ms':'—').catch(()=>ping='—');
   }
 }
};
export function resolution(p){
 const k=Math.min(p.render/100,Math.sqrt(8294400/(innerWidth*innerHeight)),4096/Math.max(innerWidth,innerHeight));
 return [Math.round(innerWidth*k),Math.round(innerHeight*k)];
}
function resize(){
 if(!state)return;
 const [w,h]=resolution(state);
 if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h}
}
addEventListener('resize',resize);
export function configure(p,catalog){
 state=structuredClone(p);
 weapons=catalog.map(w=>{
   const ratio=Math.tan(p.fov*Math.PI/360)/Math.tan(w.fovAim*Math.PI/360);
   return {zoom:zooms.reduce((best,n,i)=>Math.abs(n-ratio)<Math.abs(zooms[best]-ratio)?i:best,0)};
 });
 reset();map.clear();
 const keys=p.mouse.list[p.mouse.active].keys;
 keys.forEach((pair,i)=>pair.forEach(k=>{if(k)map.set(k,i)}));
 const hint=ids=>ids.map(i=>keyName(keys[i][0]||keys[i][1])+' '+actions[i][0]).join('  ·  ');
 const {aim,mouse,...simple}=p;
 send('Configure',JSON.stringify({...simple,moveHint:hint([0,1,2,3,6,5,4,20]),fireHint:hint([8,9,10,11,12,13,21])}));
 send('GameVolume',p.volume);
 resize();
 document.body.classList.toggle('reduced',p.reduce);
 const matrix={Normal:[1,0,0,0,1,0,0,0,1],Deuteranopia:[1.2,-.2,0,-.1,1.1,0,.55,-.55,1],
 Protanopia:[1.1,-.1,0,.35,.65,0,.65,-.65,1],Tritanopia:[1,.45,-.45,0,1.15,-.15,0,-.1,1.1]};
 const values=matrix[p.vision].map((v,i)=>matrix.Normal[i]+(v-matrix.Normal[i])*p.strength/100);
 const id='drsColors';
 document.getElementById(id)?.parentNode.remove();
 const filters=document.createElementNS('http://www.w3.org/2000/svg','svg');
 filters.setAttribute('width',0);filters.setAttribute('height',0);
 filters.innerHTML='<filter id="'+id+'" color-interpolation-filters="sRGB"><feColorMatrix values="'+[0,3,6].map(i=>values.slice(i,i+3).join(' ')+' 0 0').join(' ')+' 0 0 0 1 0"/><feComponentTransfer>'+['R','G','B'].map(c=>'<feFunc'+c+' type="gamma" amplitude="1" exponent="'+1/p.gamma+'"/>').join('')+'</feComponentTransfer></filter>';
 document.body.append(filters);
 canvas.style.filter=p.gamma===1&&p.vision==='Normal'&&p.brightness===100&&p.contrast===100&&!p.high?'none':(p.gamma!==1||p.vision!=='Normal'?'url(#drsColors) ':'')+'brightness('+p.brightness+'%) contrast('+(p.contrast+(p.high?25:0))+'%)';
}
