import {categories,groups,defaults,actions,bindings,levels,presets,validated,factor,zooms} from './options.js';
import {dialog as d,canvas,configure,draw,resolve,resolution,keyName} from './controls.js';
import {send} from './engine.js';
import {sound} from './audio.js';
const $=s=>d.querySelector(s), copy=structuredClone, key='thedrs.preferences.2';
const esc=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;');
const button=(id,text)=>'<button type="button" id="'+id+'">'+text+'</button>';
const select=(id,items,value)=>'<select id="'+id+'" aria-label="'+id+'">'+Object.entries(items).map(([v,t])=>'<option value="'+esc(v)+'" '+(String(value)===v?'selected':'')+'>'+esc(t)+'</option>').join('')+'</select>';
const options=list=>Object.fromEntries(list.map(v=>[v,v]));
const kind=()=>tab===3?'mouse':tab===4?'aim':null;
const fresh=i=>({name:'Padrão',data:validated(i,defaults),...(i===3?{keys:bindings()}:{})});
const profiles=i=>({list:[fresh(i)],active:0,rules:{}});
const initial=()=>({...defaults,aim:profiles(4),mouse:profiles(3)});
let saved,draft,catalog,onSave,tab=0,frame,capture,timer,stream,context,micSession=0,back=0,sim=0;
const profile=()=>draft[kind()].list[draft[kind()].active];
const current=()=>kind()?profile().data:draft;
const validCode=k=>typeof k==='string'&&/^(?!Escape$)[A-Za-z0-9]{0,32}$/.test(k);
function restore(old){
 const p=initial();
 Object.assign(p,validated(2,old),validated(5,old));
 try{
   const data=JSON.parse(localStorage.getItem(key));
   for(const i of [0,1,2,5,6,7])Object.assign(p,validated(i,data));
   for(const [name,i] of [['mouse',3],['aim',4]]){
     const src=data?.[name];
     if(!Array.isArray(src?.list)||!src.list.length)continue;
     const list=src.list.slice(0,20).map(entry=>{
       const obj=fresh(i);
       obj.name=String(entry.name).slice(0,30);
       Object.assign(obj.data,validated(i,entry.data));
       if(i===3&&entry.keys?.length===actions.length&&entry.keys.every(row=>Array.isArray(row)&&row.length===2&&row.every(validCode)))obj.keys=entry.keys;
       return obj;
     });
     const valid=n=>Number.isInteger(n)&&n>=0&&n<list.length;
     const rules=Object.fromEntries(Object.entries(src.rules||{}).filter(([r,n])=>/^(ads|h\d|w\d+)$/.test(r)&&valid(n)));
     p[name]={list,active:valid(src.active)?src.active:0,rules};
   }
 }catch{}
 return p;
}
export function setup(weapons,old,save){
 catalog=weapons;onSave=save;saved=restore(old);
 configure(saved,catalog);onSave(saved);
}
export function quickSound(ui){
 if(!saved)return;
 saved.ui=ui;
 try{localStorage.setItem(key,JSON.stringify(saved))}catch{}
}
addEventListener('thedrs',e=>{if(e.detail==='settings')openSettings()});
const notes=[
 'Terceira pessoa · servidor único · português. A troca de ombro continua disponível. Habilidades instantâneas não usam alternância.',
 'FPS é um limite solicitado ao navegador. MSAA e texturas dependem da GPU e do material. Reflexos, sombras e pós-processamento atuam no Forte do Golf. Desfoque, resolução dinâmica e profundidade de campo indisponíveis.',
 'Os canais disponíveis correspondem aos sons atuais. Voz em rede, música, passos, narrador, áudio espacial e seleção de saída do jogo ainda indisponíveis. O teste do microfone é local.',
 'Clique em um vínculo e pressione uma tecla ou botão do mouse. Delete remove. Esc cancela. Atalhos de sistema podem ser reservados. A captura exige ativar a câmera.',
 'O perfil ADS tem prioridade sobre arma, personagem e perfil ativo. Os erros de movimento e disparo atuam nos estilos dinâmico e personalizado.',
 'As cores afetam a cena e as barras já visíveis. Legendas de voz dependem do sistema de diálogos. Navegue usando Tab, setas e Enter.',
 'Arraste os cartões para escolher suas posições na área segura. Ajuste fino pelos eixos. A escala é limitada para evitar cortes.',
 'O tempo HTTP mede a ida e volta ao servidor do jogo. O navegador pode reduzir o ritmo quando a aba perde foco.'
];
export function openSettings(){
 if(!saved||d.open)return;
 draft=copy(saved);tab=0;send('Editing',1);
 d.innerHTML='<div class="cap"><strong>CONFIGURAÇÕES</strong><small>THE DRS　 /　 PREFERÊNCIAS LOCAIS</small>'+button('closePanel','ESC　×')+'</div>'+
 '<div class="columns"><div class="rail">'+categories.map((t,i)=>'<button data-tab="'+i+'"><small>0'+(i+1)+'</small>'+t+'</button>').join('')+'</div><div class="list"></div><div class="inspector"></div></div>'+
 '<div class="bar"><output aria-live="polite"></output>'+button('resetTab','Restaurar categoria')+button('resetAll','Restaurar padrões')+button('cancel','Cancelar')+button('apply','Aplicar')+'</div>';
 $('#apply').className='hot';
 d.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>{tab=+b.dataset.tab;render()});
 $('#closePanel').onclick=$('#cancel').onclick=close;
 $('#resetTab').onclick=()=>{
   if(kind())draft[kind()]=profiles(tab);
   else Object.assign(draft,validated(tab,defaults));
   render();
 };
 $('#resetAll').onclick=()=>{draft=initial();render()};
 $('#apply').onclick=apply;
 render();d.showModal();$('.rail button').focus();
}
function dirty(message){
 const changed=JSON.stringify(draft)!==JSON.stringify(saved);
 $('.bar output').textContent=message||(changed?'●  Alterações pendentes':'Tudo salvo');
 $('.bar output').className=changed?'dirty':'';
 d.style.fontSize=draft.font+'%';
}
function close(){
 cleanup();d.close();send('Editing',0);canvas.focus();
}
function commit(){
 try{localStorage.setItem(key,JSON.stringify(draft))}
 catch{configure(saved,catalog);dirty('Não foi possível salvar no navegador.');return}
 saved=copy(draft);onSave(saved);close();
}
function revert(){
 clearInterval(timer);timer=null;
 configure(saved,catalog);$('.confirm')?.remove();$('.columns').inert=$('.bar').inert=$('.cap').inert=false;
 Object.assign(draft,validated(1,saved));render();dirty('Vídeo restaurado');
}
function apply(){
 const invalid=d.querySelector(':invalid');
 if(invalid){invalid.reportValidity();return}
 configure(draft,catalog);
 if(!groups[1].some(({key})=>draft[key]!==saved[key]))return commit();
 const until=Date.now()+15000;
 $('.columns').inert=$('.bar').inert=$('.cap').inert=true;
 d.insertAdjacentHTML('beforeend','<div class="confirm"><h2>Manter as alterações de vídeo?</h2><p></p><div class="tools">'+button('undo','Reverter')+button('keep','Manter e aplicar')+'</div></div>');
 const tick=()=>{
   const n=Math.ceil((until-Date.now())/1000);
   if(n<=0)return revert();
   $('.confirm p').textContent='Reversão automática em '+n+' s';
 };
 timer=setInterval(tick,200);tick();
 $('#keep').className='hot';$('#keep').focus();
 $('#keep').onclick=()=>{if(Date.now()>=until)return revert();clearInterval(timer);timer=null;$('.confirm').remove();$('.columns').inert=$('.bar').inert=$('.cap').inert=false;commit()};
 $('#undo').onclick=revert;
}
d.oncancel=e=>{e.preventDefault();if(timer)revert();else if(capture){capture=null;render(true)}else close()};
function cleanup(){
 capture=null;cancelAnimationFrame(frame);micSession++;
 stream?.getTracks().forEach(t=>t.stop());stream=null;context?.close();context=null;
}
const display=(o,v)=>typeof v==='boolean'?(v?'Ativado':'Desativado'):o.min?.constructor===Object?o.min[v]:v;
function field(o){
 const {key:k,name,min,max,step,value,help}=o,p=current(),v=p[k];
 const row=document.createElement('div');
 row.className='option';row.dataset.key=k;
 const hint=help||('Ajusta '+name.toLowerCase()+' em '+categories[tab].toLowerCase()+'. '+(max!=null?'Intervalo de '+min+' a '+max+'.':''));
 row.title=hint+' Padrão · '+display(o,value);
 let control;
 if(typeof v==='boolean')control='<input type="checkbox" '+(v?'checked':'')+'>';
 else if(Array.isArray(min)||min?.constructor===Object)control=select(k,Array.isArray(min)?options(min):min,v);
 else if(typeof v==='string')control='<input type="color" value="'+v+'"><input type="text" maxlength="7" pattern="#[A-Fa-f0-9]{6}" value="'+v+'">';
 else control=['range','number'].map(t=>'<input type="'+t+'" min="'+min+'" max="'+max+'" step="'+step+'" value="'+v+'">').join('');
 row.innerHTML='<span>'+name+'</span><div class="value">'+control+'</div><button title="Restaurar '+name+' · '+display(o,value)+'">↺</button>';
 const controls=row.querySelectorAll('input,select');
 const rgb=[];
 if(controls[0].type==='color'){
   const box=document.createElement('div');
   box.className='rgb';
   for(const channel of ['R','G','B']){
     const input=document.createElement('input');
     input.type='number';input.min=0;input.max=255;
     input.setAttribute('aria-label',name+' '+channel);
     rgb.push(input);box.append(channel,input);
     input.oninput=()=>{
       if(rgb.some(el=>!el.value||!el.validity.valid))return;
       controls[0].value='#'+rgb.map(el=>Number(el.value).toString(16).padStart(2,'0')).join('');
       controls[0].oninput();
     };
     input.onblur=refresh;
   }
   row.append(box);
 }
 function info(){
   $('.optHelp').innerHTML='<h2>'+name+'</h2><p>'+hint+'</p><div class="data">PADRÃO　'+display(o,value)+'　 /　 ATUAL　'+display(o,p[k])+'</div>';
 }
 function refresh(){
   rgb.forEach((el,i)=>{el.value=parseInt(p[k].slice(1+i*2,3+i*2),16)});
   const prev=kind()?saved[kind()].list[draft[kind()].active]?.data:saved;
   row.classList.toggle('changed',p[k]!==prev?.[k]);
 }
 refresh();row.onmouseenter=row.onfocusin=info;
 for(const el of controls){
   el.setAttribute('aria-label',name);
   el.oninput=()=>{
     if(!el.validity.valid||el.value==='')return;
     p[k]=el.type==='checkbox'?el.checked:typeof value==='number'?Number(el.value):el.value;
     controls.forEach(other=>{if(el!==other)other.value=p[k]});
     refresh();info();dirty();
     if(k==='individual')render(true);
     if(tab===1)videoLabel();
     if(stream&&['noise','echo'].includes(k)){
       stream.getAudioTracks()[0].applyConstraints({noiseSuppression:p.noise,echoCancellation:p.echo})
         .catch(()=>dirty('Filtro de entrada indisponível'));
     }
     if(tab===6)position();
   };
   el.onblur=()=>{if(!el.validity.valid||el.value==='')el.value=p[k]};
 }
 row.querySelector('button').onclick=()=>{p[k]=value;render(true)};
 $('.list').append(row);
}
function render(stay=false){
 const scroll=stay?$('.list').scrollTop:0;
 cleanup();
 d.querySelectorAll('[data-tab]').forEach(b=>b.setAttribute('aria-current',+b.dataset.tab===tab));
 $('.list').innerHTML='<h2>'+categories[tab]+'</h2>';
 $('.inspector').innerHTML='<div id="extra"></div><div class="optHelp"></div><p class="notice">'+notes[tab]+'</p>';
 $('.inspector').scrollTop=0;
 if(kind())profileTools();
 if(tab===1)video();
 if(tab===2)audio();
 if(tab===3)mousePreview();
 if(tab===4)aimPreview();
 if(tab===6)hudPreview();
 for(const o of groups[tab]){
  if(tab===3&&(o.key==='globalZoom'?current().individual:/^z\d/.test(o.key)&&!current().individual))continue;
   field(o);
 }
 if(tab===3)bindRows();
 if(tab===6)position();
 $('.option')?.onmouseenter();$('.list').scrollTop=scroll;dirty();
}
function videoLabel(){
 $('#quality').value=presets.findIndex(p=>Object.keys(p).every(k=>draft[k]===p[k]));
 $('#res').textContent=resolution(draft).join(' × ')+' px';
}
function video(){
 const gl=canvas.getContext('webgl2');
 $('#extra').innerHTML='<h2>Renderização</h2><div id="res" class="data"></div><p>'+(gl?'WebGL 2 · textura máxima '+gl.getParameter(gl.MAX_TEXTURE_SIZE)+' px':'WebGL')+'</p>'+
 (document.fullscreenEnabled?button('fullscreen','Alternar tela cheia'):'');
 if($('#fullscreen'))$('#fullscreen').onclick=async()=>{try{await(document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen())}catch{dirty('Tela cheia indisponível')}};
 $('.list').insertAdjacentHTML('beforeend','<div class="tools">Qualidade '+select('quality',{...levels,'-1':'Personalizado'},-1)+'</div>');
 $('#quality').querySelector('[value="-1"]').disabled=true;
 $('#quality').onchange=e=>{Object.assign(draft,presets[e.target.value]);render()};
 videoLabel();
}
function audio(){
 $('#extra').innerHTML='<h2>Diagnóstico</h2><div class="tools">'+button('soundTest','Testar interface')+
 (navigator.mediaDevices?.getUserMedia?button('testMic','Testar microfone'):'Microfone indisponível')+'</div><div id="devices"></div><meter min="0" max="1" value="0"></meter><p id="micInfo">O teste não grava nem transmite áudio.</p>';
 $('#soundTest').onclick=()=>sound('accept',draft.ui*draft.volume/10000);
 if(!$('#testMic'))return;
 async function start(device){
   cleanup();const id=micSession;
   try{
     const src=await navigator.mediaDevices.getUserMedia({audio:{deviceId:device?{exact:device}:undefined,echoCancellation:draft.echo,noiseSuppression:draft.noise}});
     if(id!==micSession){src.getTracks().forEach(t=>t.stop());return}
     stream=src;context=new AudioContext();
     const analyser=context.createAnalyser(),data=new Float32Array(512);
     context.createMediaStreamSource(stream).connect(analyser);
     const devices=await navigator.mediaDevices.enumerateDevices();
     if(id!==micSession)return;
     $('#devices').innerHTML=select('device',Object.fromEntries(devices.filter(x=>x.kind==='audioinput').map(x=>[x.deviceId,x.label||'Entrada'])),device||'default');
     $('#device').onchange=e=>start(e.target.value);
     $('#testMic').textContent='Encerrar teste';$('#micInfo').textContent='Captação local ativa';
     function meter(){
       analyser.getFloatTimeDomainData(data);$('meter').value=Math.max(...data.map(Math.abs))*draft.mic/100;frame=requestAnimationFrame(meter);
     }
     meter();
   }catch{if(id===micSession){cleanup();$('#micInfo').textContent='Entrada indisponível ou permissão negada.'}}
 }
 $('#testMic').onclick=()=>stream?render():start();
}

function profileTools(){
 const bank=draft[kind()],{list,active,rules}=bank;
 const targets={ads:'Ao mirar',h0:'Maruan',h1:'Kinho',h2:'Lucão'};
 catalog.forEach((w,i)=>targets['w'+(i+1)]=w.label);
 const names=list.map(p=>p.name);
 $('.list').insertAdjacentHTML('beforeend','<div class="tools">Perfil ativo '+select('active',names,active)+button('new','Novo')+button('clone','Duplicar')+button('remove','Excluir')+
 '</div><div class="tools"><input aria-label="Nome do perfil" id="renameProfile" maxlength="30" value="'+esc(profile().name)+'">'+button('renameIt','Renomear')+'</div>'+
 '<div class="tools">'+select('target',targets,'ads')+select('rule',{...names,'-1':'Herdar perfil'},rules.ads??-1)+'</div>');
 $('#active').onchange=e=>{bank.active=+e.target.value;render()};
 $('#target').onchange=e=>$('#rule').value=rules[e.target.value]??-1;
 $('#rule').onchange=e=>{
   const target=$('#target').value;
   if(+e.target.value<0)delete rules[target];else rules[target]=+e.target.value;
   dirty();
 };
 $('#renameIt').onclick=()=>{profile().name=$('#renameProfile').value.trim()||'Perfil';render()};
 const add=p=>{
   if(list.length>=20)return dirty('Limite de 20 perfis');
   list.push(p);bank.active=list.length-1;render();
 };
 $('#new').onclick=()=>add({...fresh(tab),name:'Perfil '+(list.length+1)});
 $('#clone').onclick=()=>add({...copy(profile()),name:(profile().name+' 2').slice(0,30)});
 $('#remove').disabled=list.length===1;
 $('#remove').onclick=()=>{
   for(const k in rules)if(rules[k]===active)delete rules[k];else if(rules[k]>active)rules[k]--;
   list.splice(active,1);bank.active=0;render();
 };
 if(tab!==4)return;
 $('.list').insertAdjacentHTML('beforeend','<details><summary>Compartilhar código de mira</summary><textarea id="code" aria-label="Código de mira"></textarea><div class="tools">'+button('exportCode','Exportar')+button('copyCode','Copiar')+button('importCode','Importar')+'</div></details>');
 $('#exportCode').onclick=()=>$('#code').value='DRS2-'+btoa(JSON.stringify(current()));
 $('#copyCode').onclick=async()=>{
   $('#exportCode').click();$('#code').select();
   try{await navigator.clipboard.writeText($('#code').value);dirty('Código copiado')}catch{dirty('Use Ctrl+C para copiar')}
 };
 $('#importCode').onclick=()=>{
   try{
     const text=$('#code').value.trim();
     if(!text.startsWith('DRS2-')||text.length>5000)throw Error();
     const data=validated(4,JSON.parse(atob(text.slice(5))));
     if(Object.keys(data).length!==groups[4].length)throw Error();
     add({name:'Importada '+(list.length+1),data});
   }catch{dirty('Código de mira inválido')}
 };
}
function bindRows(){
 $('.list').insertAdjacentHTML('beforeend','<h2 class="sub">Vínculos · principal e secundário</h2>');
 profile().keys.forEach((pair,i)=>{
   const row=document.createElement('div');
   row.className='option';row.innerHTML='<span>'+actions[i][0]+'</span><div class="value"></div><button title="Restaurar vínculo">↺</button>';
   pair.forEach((v,j)=>{
     const b=document.createElement('button');b.textContent=keyName(v);
     b.onclick=()=>{capture=[i,j];b.textContent='…';dirty('Pressione uma tecla ou Delete')};
     row.querySelector('.value').append(b);
   });
   row.querySelector(':scope>button').onclick=()=>{
     const def=bindings()[i];
     if(def.some(v=>v&&profile().keys.some((pair,n)=>n!==i&&pair.includes(v))))return dirty('Vínculo padrão já usado');
     profile().keys[i]=def;render(true);
   };
   $('.list').append(row);
 });
}
function bind(e,k){
 if(!capture)return;
 e.preventDefault();e.stopImmediatePropagation();
 const [i,j]=capture;capture=null;
 const keys=profile().keys;
 if(k==='Escape')return render(true);
 if(k==='Delete'||k==='Backspace')k='';
 const dup=keys.findIndex(pair=>pair.includes(k));
 if(k&&dup>=0&&keys[i][j]!==k){render(true);dirty('Já usado em '+actions[dup][0]);return}
 if(validCode(k))keys[i][j]=k;
 render(true);
}
window.addEventListener('keydown',e=>bind(e,e.code),true);
window.addEventListener('pointerdown',e=>bind(e,'Mouse'+e.button),true);
window.addEventListener('wheel',e=>bind(e,e.deltaY<0?'WheelUp':'WheelDown'),{capture:true,passive:false});
d.oncontextmenu=e=>e.preventDefault();
function mousePreview(){
 $('#extra').innerHTML='<h2>Teste de resposta</h2><div class="preview"><i></i></div><div class="tools">'+select('sample',{0:'Sem mira',1:'ADS',2:'Sniper ADS'},0)+select('zoom',zooms.map(z=>z+'×'),0)+'</div><p>Arraste no quadro. No jogo, a razão entre campos de visão usa a ampliação mais próxima. O perfil ativo define as teclas.</p>';
 let x=0,y=0;
 $('.preview').onpointerdown=e=>{$('.preview').setPointerCapture(e.pointerId);x=y=0};
 $('.preview').onpointermove=e=>{
   if(!e.buttons)return;
   const p=current(),a=+$('#sample').value,s=factor(p,a,a===2?17:1,false,+$('#zoom').value);
   x=Math.max(-48,Math.min(48,x+e.movementX*p.x*s*(p.invertX?-1:1)));
   y=Math.max(-48,Math.min(48,y+e.movementY*p.y*s*(p.invertY?-1:1)));
   $('.preview i').style.transform='translate('+x+'px,'+y+'px)';
 };
}
function aimPreview(){
 $('#extra').innerHTML='<h2>Prévia da mira</h2><div class="preview"><canvas width="256" height="256"></canvas></div><div class="tools">'+select('backgroundScene',['Parede escura','Parede clara','Vegetação','Urbano','Céu','Cena atual'],back)+select('sim',['Parado','Andando','Correndo','Disparo','Spray','ADS'],sim)+'</div>';
 const box=$('.preview'),c=$('.preview canvas');
 function scene(){
   back=+$('#backgroundScene').value;
   box.style.background=['#20242b','#e8e4da','repeating-linear-gradient(57deg,#445d2c,#627939 4px,#394e31 8px)','center/cover url(/menu/city.png)','linear-gradient(#559bc9,#d9e9ee)','#101419'][back];
 }
 $('#backgroundScene').onchange=scene;scene();
 $('#sim').onchange=e=>sim=+e.target.value;
 function preview(){
   const t=performance.now()/1000;
   draw(c,sim===5?resolve(draft,'aim',-1,-1,true).data:current(),[0,.55,1,0,0,0][sim],sim===3?Math.max(0,2-t%1.4*6):sim===4?2.4+Math.sin(t*40)*.45:0);
   if(back===5){
     const g=c.getContext('2d');g.globalCompositeOperation='destination-over';
     const size=Math.min(canvas.width,canvas.height,256);
     g.drawImage(canvas,(canvas.width-size)/2,(canvas.height-size)/2,size,size,0,0,256,256);
     g.globalCompositeOperation='source-over';
   }
   frame=requestAnimationFrame(preview);
 }
 preview();
}
function hudPreview(){
 $('#extra').innerHTML='<h2>Área segura</h2><div class="preview"><b data-card="life">HP</b><b data-card="skill">E F Q</b><b data-card="ammo">Arma</b></div><div class="tools">'+select('layout',['Personalizado','Padrão','Minimalista','Competitivo'],0)+'</div>';
 $('#layout').onchange=e=>{
   const n=+e.target.value;if(!n)return;
   Object.assign(draft,validated(6,defaults));
   if(n>1)Object.assign(draft,{hud:85,tips:false,abilities:n===3,bars:n===3,opacity:n===3?100:75});
   render();
 };
 for(const b of d.querySelectorAll('[data-card]')){
   b.onpointerdown=e=>b.setPointerCapture(e.pointerId);
   b.onpointermove=e=>{
     if(!b.hasPointerCapture(e.pointerId))return;
     const r=b.parentNode.getBoundingClientRect();
     for(const axis of ['X','Y']){
       const k=b.dataset.card+axis;
       const v=axis==='X'?(e.clientX-r.left-b.offsetWidth/2)/(r.width-b.offsetWidth):(e.clientY-r.top-b.offsetHeight/2)/(r.height-b.offsetHeight);
       draft[k]=Math.round(100*Math.max(0,Math.min(1,v)));
       d.querySelectorAll('[data-key="'+k+'"] input').forEach(el=>el.value=draft[k]);
     }
     position();dirty();
   };
 }
}
function position(){
 for(const b of d.querySelectorAll('[data-card]')){
   const x=draft[b.dataset.card+'X'],y=draft[b.dataset.card+'Y'];
   b.style.cssText='left:'+x+'%;top:'+y+'%;transform:translate(-'+x+'%,-'+y+'%)';
 }
}
