import {icon,paintIcons} from './icons.js';
import {boot,send,play} from './engine.js';
import {sound} from './audio.js';

const $ = s=>document.querySelector(s);
const heroes = ['Maruan','Kinho','Lucão'];
const skills = [
 ['Fotógrafo','Neosoro','Refluxo Nojento'],
 ['Rolas Bugado','Dedo Nervoso','BM Bomba'],
 ['Mansão Bombada','Brahmeira','Xeque Cabra']
];
const modes = {escolta:'Escolta de carga',controle:'Zona de conflito',treino:'Treinamento'};
const maps = {alpha:'Forte do Golf',padrao:'Clássico'};
const storageKey='thedrs.command.1';
const defaults = {volume:100,ui:45,reduce:false,hero:0,gun:9,map:'alpha',history:[]};
let state={...defaults};
try { state={...defaults,...JSON.parse(localStorage.getItem(storageKey))}; } catch {}
for(const key of ['volume','ui','previous']){
  if(!Number.isInteger(state[key])||state[key]<0||state[key]>100)state[key]=defaults[key];
}
if(typeof state.nick!=='string')delete state.nick;
if(!Number.isInteger(state.gun))state.gun=defaults.gun;
if (!Number.isInteger(state.hero)||!heroes[state.hero]) state.hero=0;
if (!Object.hasOwn(maps,state.map)) state.map='alpha';
if (!Array.isArray(state.history)) state.history=[];
state.history=state.history.filter(item=>item&&Number.isFinite(item.time)&&
  Object.hasOwn(modes,item.mode)&&Object.hasOwn(maps,item.map)).slice(0,8);
let config, live, page='home', ready=false, running=false, angle=-22, pending;
let toastTimer, messages=[];
function save() {
  try { localStorage.setItem(storageKey,JSON.stringify(state)); }
  catch { notify('O navegador bloqueou o armazenamento local.'); }
}
function tone(event){ sound(event,state.volume*state.ui/10000); }
function notify(text) {
  if(running)return;
  messages.unshift(text);
  messages.length=Math.min(8,messages.length);
  $('#toast').textContent=text;
  $('#toast').hidden=false;
  clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>$('#toast').hidden=true,3300);
  tone('notice');
}
function profile(){
  if (!state.nick) {
    state.nick='Visitante '+crypto.getRandomValues(new Uint16Array(1))[0].toString(16).padStart(4,'0').toUpperCase();
    save();
  }
  $('#nickname').textContent=state.nick;
}
function preferences(){
  document.body.classList.toggle('reduced',!!state.reduce);
  $('[data-act=sound]').innerHTML=icon(state.ui>0?'sound':'mute');
  if(ready) send('GameVolume',state.volume);
}
function turn(degrees){
  angle=(degrees%360+360)%360;
  $('#stage').setAttribute('aria-valuenow',Math.round(angle)%360);
  if (ready) send('TurnHero',angle);
}
function updateSelection(){
  $('#hero').textContent=heroes[state.hero];
  $('#counter').textContent='OPERADOR  0'+(state.hero+1)+'  /  03';
  if(ready){
    send('PreviewHero',state.hero);
    send('PreviewGun',state.gun);
  }
  turn(-22);
}
function social(key){
  const friends=key==='friends';
  for(const b of document.querySelectorAll('.tabs button')) b.setAttribute('aria-pressed',b.dataset.act===key);
  $('#social-info').innerHTML=icon(friends?'team':'mail')+(friends?'Amigos e grupos':'Convites para partidas')+' em desenvolvimento';
}
function occupancy(){
  document.querySelectorAll('[data-room]').forEach(el=>{
    const n=live?.playing[el.dataset.room];
    el.textContent=n==null?'Indisponível':n+' / '+live.capacity;
  });
}
async function ping(){
  if(running)return;
  const start=performance.now(), prev=live;
  try{
    const r=await fetch('/menu/status',{signal:AbortSignal.timeout(4000)});
    if(!r.ok)throw Error();
    live=await r.json();
    if(running)return;
    $('#latency').textContent=Math.round(performance.now()-start)+' ms';
    $('#status').className='up';
    $('#status').textContent='Online';
    if(prev===null) notify('Conexão restabelecida');
  }catch{
    if(running)return;
    live=null;
    $('#status').className='down';
    $('#status').textContent='Offline';
    $('#latency').textContent='—';
    if(prev!==null) notify('Servidor indisponível. Tentando reconectar.');
  }
  occupancy();
  if(!running)setTimeout(ping,6000);
}
const button=(act,label,extra='')=>'<button data-act="'+act+'" '+extra+'>'+label+'</button>';
const choices=(items,key,selected)=>'<div class="choices">'+items.map(([id,label])=>
  button(key,label,'data-id="'+id+'" aria-pressed="'+(id===selected)+'"')).join('')+'</div>';
const info=text=>'<p class="disabled">'+text+'</p>';
const primary=(action,label)=>button(action,label,'class="primary"');
const stat=(key,n)=>'<span>'+key+'<strong>'+n+'</strong></span>';
function open(key,title,body){
  page=key;
  $('#home').hidden=true;
  const panel=$('#panel');
  panel.hidden=false;
  panel.innerHTML=button('home',icon('left')+' VOLTAR','class="back"')+
    '<h1>'+title+'</h1><div class="sheet">'+body+'</div>';
  occupancy();
}
function home(){
  page='home';
  $('#home').hidden=false;
  $('#panel').hidden=true;
  $('#panel').replaceChildren();
}
function show(key){
  if(key==='home')return home();
  if(!config)return notify('Carregando dados do servidor…');
  if(key==='play'){
    open(key,'Jogar','<span class="micro">Partidas abertas</span>'+
      '<label>Mapa<select id="map">'+Object.entries(maps).map(([k,v])=>'<option value="'+k+'">'+v+'</option>').join('')+'</select></label>'+
      ['escolta','controle'].map(mode=>button('launch',icon(mode==='escolta'?'forward':'aim')+modes[mode]+
        '<small data-room="'+(state.map==='alpha'?mode+':alpha':mode)+'"></small>','data-id="'+mode+'"')).join('')+
      button('practice',icon('hero')+'Treinamento')+
      info('Partidas rápidas, competitivas e personalizadas em desenvolvimento.'));
    $('#map').value=state.map;
    $('#map').onchange=e=>{state.map=e.target.value;save();show(key)};
  }else if(key==='heroes'){
    const h=config.heroes[state.hero];
    open(key,'Personagens',choices(heroes.map((name,i)=>[i,name+'<small>'+config.heroes[i].hp+' HP</small>']),'hero',state.hero)+
      '<span class="micro">Habilidades • '+heroes[state.hero]+'</span>'+
      skills[state.hero].map((name,i)=>'<div class="row"><b>'+['E','F','Q'][i]+'</b><span>'+name+'</span><small>'+
        [h.e+' s',h.f+' s','Ultimate'][i]+'</small></div>').join('')+primary('play','Jogar com '+heroes[state.hero]));
  }else if(key==='guns'){
    const w=config.weapons[state.gun-1];
    open(key,'Armamento','<span class="micro">Equipado · '+w.category+'</span><h2>'+w.label+'</h2>'+
      '<div class="stats">'+stat('Dano',w.damage)+stat('Munição',w.magazineSize)+stat('RPM',w.rpm)+'</div>'+
      choices(config.weapons.map((w,i)=>[i+1,w.label+'<small>'+w.category+'</small>']),'gun',state.gun)+primary('practice','Testar no treino'));
    $('.choices [aria-pressed=true]').scrollIntoView({block:'nearest'});
  }else if(key==='practice'){
    open(key,'Treinamento','<h2>Estande de tiro</h2><p>Teste as armas e habilidades contra os alvos móveis. Os alvos aparecem quando você está sozinho no estande.</p>'+
      '<span class="micro">'+heroes[state.hero]+' / '+config.weapons[state.gun-1].label+'</span>'+primary('launch','Entrar no treino'));
  }else if(key==='career'){
    open(key,'Carreira','<span class="micro">Acessos recentes neste dispositivo</span>'+
      (state.history.length?state.history.slice(0,8).map(({mode,map,time})=>
        '<div><b>'+ (modes[mode]||'')+'</b><p>'+(mode==='treino'?'Estande':maps[map]||'')+' · '+new Date(time).toLocaleString('pt-BR')+'</p></div>').join(''):'<p>Nenhum modo iniciado por este perfil.</p>')+
      info('Estatísticas de partidas, nível e experiência em desenvolvimento.'));
  }else if(key==='settings'){
    open(key,'Configurações',['volume','ui'].map((k,i)=>'<label>'+(i?'Som do menu':'Volume geral')+
      '<input type="range" min="0" max="100" id="'+k+'" value="'+state[k]+'"><output>'+state[k]+'%</output></label>').join('')+
      '<label>Reduzir partículas e transições do menu<input id="reduce" type="checkbox" '+(state.reduce?'checked':'')+'></label>'+
      (document.fullscreenEnabled?button('screen',document.fullscreenElement?'Modo janela':'Tela cheia'):'')+primary('apply','Aplicar')+button('reset','Restaurar padrões')+
      info('Opções avançadas de jogo, vídeo, áudio, mira e controles em desenvolvimento.'));
    document.querySelectorAll('input[type=range]').forEach(el=>el.oninput=()=>el.nextElementSibling.textContent=el.value+'%');
  }else if(key==='profile'){
    open(key,'Perfil local','<label for="nick">Nome do visitante</label><input id="nick" maxlength="18" type="text" autocomplete="off">'+
      primary('rename','Salvar nome')+info('Este nome fica neste navegador. Conta online, avatar personalizado e progressão em desenvolvimento.'));
    $('#nick').value=state.nick;
  }else if(key==='notifications'){
    open(key,'Notificações',messages.length?messages.map(()=>'<p></p>').join(''):'<p>Nenhuma notificação nesta sessão.</p>');
    document.querySelectorAll('.sheet p').forEach((el,i)=>{if(messages[i])el.textContent=messages[i]});
  }else if(key==='exit'){
    open(key,'Sair da conta','<p>O perfil é de visitante. Encerrar a sessão apaga o nome e o histórico local deste perfil. As preferências de áudio e interface ficam salvas.</p>'+
      primary('signout','Encerrar sessão')+button('home','Cancelar'));
  }
}

function launch(mode){
  if(!ready)return notify('Aguarde a preparação do personagem.');
  if(!live)return notify('Conecte-se ao servidor antes de entrar.');
  const room=mode==='treino'||state.map==='padrao'?mode:mode+':alpha';
  if(live.playing[room]>=live.capacity)return notify('Partida lotada.');
  if(pending)return;
  pending={mode,map:state.map,time:Date.now()};
  play(mode+':'+state.map);
}
window.addEventListener('thedrs',e=>{
  if(e.detail!=='started'||!pending)return;
  state.history=[pending,...state.history].slice(0,8);
  save();
  running=true;
  clearTimeout(toastTimer);
  $('#command').remove();
});
function activate(action,id){
  tone(action==='home'?'back':action==='launch'?'accept':'open');
  switch(action){
    case 'friends':case 'invites':social(action);break;
    case 'hero':case 'next':case 'prev':case 'gun':
      if(action==='gun')state.gun=Number(id);
      else state.hero=action==='hero'?Number(id):(state.hero+(action==='next'?1:2))%3;
      updateSelection();save();
      if(['heroes','guns','practice'].includes(page)) show(page);
      break;
    case 'apply':
      state.volume=Number($('#volume').value);
      state.ui=Number($('#ui').value);
      state.reduce=$('#reduce').checked;
      preferences();save();home();notify('Configurações aplicadas');break;
    case 'reset':
      for(const k of ['volume','ui']){
        $('#'+k).value=defaults[k];$('#'+k).oninput();
      }
      $('#reduce').checked=false;break;
    case 'screen':
      (document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen())
        .catch(()=>notify('Tela cheia indisponível'));break;
    case 'sound':
      if(state.ui){state.previous=state.ui;state.ui=0}else state.ui=state.previous||45;
      preferences();save();if(page==='settings')show(page);break;
    case 'rename':
      if(!$('#nick').value.trim())return notify('Digite um nome.');
      state.nick=$('#nick').value.trim();profile();save();home();break;
    case 'signout':
      state={...defaults,volume:state.volume,ui:state.ui,reduce:state.reduce};
      messages=[];profile();updateSelection();home();notify('Nova sessão de visitante');break;
    case 'launch':launch(id||'treino');break;
    default:show(action);
  }
}
document.addEventListener('fullscreenchange',()=>{
  if(!running && page==='settings')$('[data-act=screen].sheet-button, .sheet [data-act=screen]').textContent=document.fullscreenElement?'Modo janela':'Tela cheia';
});
document.addEventListener('click',e=>{
  const b=e.target.closest('button[data-act]');
  if(b&&!running)activate(b.dataset.act,b.dataset.id);
});
document.addEventListener('pointerover',e=>{
  const b=e.target.closest('button');
  if(b&&!running&&!b.contains(e.relatedTarget))tone('hover');
});
const stage=$('#stage');
stage.onpointerdown=e=>stage.setPointerCapture(e.pointerId);
stage.onpointermove=e=>{if(stage.hasPointerCapture(e.pointerId))turn(angle-e.movementX*.55)};
document.addEventListener('keydown',e=>{
  if(running)return;
  if(e.key==='Escape'){activate('home');return}
  if(e.target.matches('input,select'))return;
  if(e.key==='ArrowLeft'||e.key==='ArrowRight'){
    e.preventDefault();
    const dir=e.key==='ArrowLeft'?-1:1;
    if(e.target===stage)turn(angle+10*dir);
    else activate(dir===1?'next':'prev');
  }
});
for(let i=0;i<39;i++){
  const p=document.createElement('i');
  p.style.cssText='left:'+Math.random()*93+'%;--duration:'+(6+Math.random()*11)+'s;animation-delay:-'+Math.random()*18+'s';
  $('#embers').append(p);
}
paintIcons();profile();preferences();social('friends');updateSelection();
if(!document.fullscreenEnabled) $('[data-act=screen]').hidden=true;
ping();
async function start(){
  try{
    config=await (await fetch('/menu/config')).json();
    if(!config.weapons[state.gun-1])state.gun=1;
    $('#version').textContent='V. '+(config.version||'—');
    $('#region').textContent=config.region||(['localhost','127.0.0.1'].includes(location.hostname)?'Servidor local':location.hostname);
    await boot(config,n=>$('#loading progress').value=n);
    ready=true;preferences();updateSelection();
    $('#loading').hidden=true;
  }catch(err){
    console.error(err);
    $('#loading').textContent='Falha ao iniciar WebGL. ';
    const retry=document.createElement('button');
    retry.textContent='Tentar novamente';retry.onclick=()=>location.reload();$('#loading').append(retry);
  }
}
start();
