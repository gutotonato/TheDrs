import {send} from './engine.js';
import {icon} from './icons.js';

const dialog=document.createElement('dialog');
dialog.id='rooms';
dialog.setAttribute('aria-label','Partidas personalizadas');
document.body.append(dialog);
const $=s=>dialog.querySelector(s);
const safe=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const modes={escolta:'Escolta de carga',controle:'Zona de conflito',treino:'Treino livre'};
const heroes=['Maruan','Kinho','Lucão'];
const maps={alpha:'Forte do Golf',padrao:'Clássico'};
const storage='thedrs.room';
const button=(key,label,id='',css='')=>'<button type="button" data-room-action="'+key+'" data-id="'+safe(id)+'" class="'+css+'">'+label+'</button>';
const options=(list,selected)=>Object.entries(list).map(([k,v])=>'<option value="'+k+'" '+(String(selected)===k?'selected':'')+'>'+safe(v)+'</option>').join('');
let identity,launch,room,ticket,playing,screen,latency,waiting=false,notice='',lastList='',lastChat='';
function message(value){
 notice=value;
 if($('#roomNotice')){
   $('#roomNotice').textContent=value;
   if(value&&dialog.open)$('#roomNotice').scrollIntoView({block:'nearest'});
 }
}
function shell(title,content,actions){
 if(!dialog.open)dialog.showModal();
 dialog.innerHTML='<div class="roomHead"><div><small>THE DRS　 /　 MULTIPLAYER</small><h2>'+safe(title)+'</h2></div>'+
 '<div class="roomButtons">'+actions+'</div></div><div class="roomBody">'+content+'</div><output role="status" id="roomNotice">'+safe(notice)+'</output>';
}
function clear(){
 ticket=null;room=null;lastList=lastChat='';
 try{sessionStorage.removeItem(storage)}catch{}
}
function exit(){
 clear();
 if(playing)location.replace('/');
 else dialog.close();
}
async function request(action,body={}){
 const before=performance.now();
 const res=await fetch('/lobby',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({action,ticket,ping:latency,...body}),signal:AbortSignal.timeout(6500)});
 latency=performance.now()-before;
 const data=await res.json();
 if(!res.ok)throw Object.assign(Error(data.error),{status:res.status});
 return data;
}
// Keep only one room mutation in flight. A poll must never overwrite a newer action.
let chain=Promise.resolve();
function transact(action,body={}){
 const previous=ticket;
 chain=chain.then(async()=>{
   if(previous!==ticket)return;
   if(action!=='poll')message('');
   if(action==='poll'&&!ticket)return;
   try{
     const r=await request(action,body);
     if(action==='leave'){exit();return}
     if(r.ticket){
       ticket=r.ticket;
       try{sessionStorage.setItem(storage,ticket)}catch{}
       history.replaceState(null,'','/');
     }
     room=r;
     if(playing&&playing!==r.round){
       // Reload the engine to dispose of all match objects before reopening this lobby.
       location.replace('/');return;
     }
     if(r.round&&!playing){
       if(dialog.open)dialog.close();
       playing=r.round;
       launch(r,ticket);
       return;
     }
     if(notice.startsWith('Sem conexão'))message('');
     if(!playing||dialog.open)refresh();
   }catch(err){
     if(err.status===401){
       clear();
       if(playing){location.replace('/');return}
       openRooms();
     }
     message(err.status?err.message:'Sem conexão com o servidor. Tentando novamente.');
     if(!err.status)console.error(err);
   }
 });
 return chain;
}
function form(r){
 return '<form id="rules"><h3>'+(r?'Alterar regras':'Criar sala')+'</h3>'+
 '<label>Nome<input name="name" maxlength="40" required value="'+safe(r?.name||'Sala de '+identity().nick)+'"></label>'+
 '<label>Modo<select name="mode">'+options(modes,r?.mode)+'</select></label>'+
 '<label>Mapa<select name="map">'+options(maps,r?.map)+'</select></label>'+
 '<label>Equipes<select name="capacity">'+options({2:'1 × 1',4:'2 × 2',6:'3 × 3',8:'4 × 4',10:'5 × 5'},r?.capacity||10)+'</select></label>'+
 '<label>Tempo máximo<select name="minutes">'+options(Object.fromEntries([5,10,15,20,30,45,60].map(n=>[n,n+' min'])),r?.minutes||20)+'</select></label>'+
 (r?'':'<label>Visibilidade<select name="visibility"><option value="public">Pública</option><option value="private">Privada</option></select></label>'+
 '<label>Senha<input type="password" name="password" placeholder="Opcional em sala pública" maxlength="64" autocomplete="new-password"></label>')+
 '<button class="go">'+(r?'Salvar regras':'Criar sala')+'</button></form>';
}
function rulesEvents(edit){
 const f=$('#rules'),el=f.elements;
 const adjust=()=>{
   el.map.disabled=el.mode.value==='treino';
   if(el.map.disabled)el.map.value='padrao';
   if(!edit){
     el.password.required=el.visibility.value==='private';
     el.password.minLength=el.password.required?4:0;
     el.password.placeholder=el.password.required?'Mínimo de 4 caracteres':'Opcional em sala pública';
   }
 };
 f.onchange=adjust;adjust();
 f.onsubmit=e=>{
   e.preventDefault();
   const data={name:el.name.value,mode:el.mode.value,map:el.map.value,minutes:+el.minutes.value,capacity:+el.capacity.value};
   if(edit){
     screen='lobby';transact('edit',data).then(()=>{if(room)refresh()});
   }else transact('create',{...data,...identity(),private:el.visibility.value==='private',password:el.password.value});
 };
}
async function list(){
 const box=$('#publicRooms');if(!box)return;
 try{
   const {rooms}=await request('list');
   box.innerHTML=rooms.map(r=>button('select',safe(r.name)+'<small>'+modes[r.mode]+' · '+r.size+'/'+r.capacity+(r.password?' · Senha':'')+(r.available?'':' · Cheia')+'</small>',r.code)).join('')||'<p>Nenhuma sala pública aguardando jogadores.</p>';
 }catch{message('Falha ao buscar salas públicas.')}
}
export function openRooms(code=''){
 if(!identity)return;
 notice='';screen='browse';
 shell('Partidas personalizadas','<div class="roomGrid">'+form()+'<div><form id="join"><h3>Entrar por código</h3>'+
 '<label>Jogador<input name="nick" required maxlength="22" value="'+safe(identity().nick)+'"></label>'+
 '<label>Código<input name="code" value="'+safe(code)+'" required maxlength="6" pattern="[a-zA-Z0-9]{6}" placeholder="ABC123"></label>'+
 '<label>Senha<input name="password" type="password" maxlength="64" autocomplete="off" placeholder="Se solicitada"></label><button class="go">Entrar</button></form>'+
 '<p>Para jogar pela internet, use o mesmo servidor HTTPS público. Links locais funcionam apenas neste computador.</p></div>'+
 '<div><div class="roomButtons"><h3>Salas públicas</h3>'+button('refresh','Atualizar')+'</div><div id="publicRooms"></div></div></div>',
 button('back','Voltar'));
 rulesEvents(false);list();
 $('#join').onsubmit=e=>{
   e.preventDefault();
   transact('join',{...identity(),...Object.fromEntries(new FormData(e.currentTarget))});
 };
}
function team(t,host){
 const members=room.members.filter(m=>m.team===t);
 let rows='';
 for(const m of members){
   const self=m.id===room.me;
   const controls=(self||host?button('team','Trocar',m.id):'')+(host&&!self?button('transfer','Liderança',m.id)+button('kick','Expulsar',m.id):'');
   rows+='<div class="member">'+icon('mask')+'<div><b>'+safe(m.nick)+(self?' · você':'')+'</b><small>'+heroes[m.hero]+(m.id===room.host?' · Líder':'')+'</small>'+
   '<small class="lat" data-player="'+m.id+'"></small></div><strong class="'+(m.ready?'ok':'')+'">'+(m.ready?'PRONTO':'AGUARDA')+'</strong></div>'+
   (controls?'<div class="mini">'+controls+'</div>':'');
 }
 for(let i=members.length;i<room.capacity/2;i++)rows+='<div class="slot">'+(i>=room.capacity/2-room.locked[t]?'Bloqueado':'Vaga livre')+'</div>';
 return '<div class="team t'+t+'"><h3>'+(t?'Vermelho':'Azul')+'　'+members.length+' / '+(room.capacity/2)+'</h3>'+rows+
 (host?'<div class="mini">'+(room.locked[t]?button('unlock','Liberar vaga',t):'')+
 (members.length+room.locked[t]<room.capacity/2?button('lock','Bloquear vaga',t):'')+'</div>':'')+'</div>';
}
function refresh(){
 const host=room.host===room.me,me=room.members.find(m=>m.id===room.me);
 if(playing){
   if(screen!=='match'||!$('#clock')||!!$('[data-room-action=end]')!==host){
     screen='match';
     shell(room.name,'<h3>'+modes[room.mode]+' · '+room.code+'</h3><p id="clock"></p><p>Ao sair, você libera sua vaga. Encerrar a partida devolve todos à sala.</p>',
        button('continue','Continuar')+(host?button('end','Encerrar partida'):'')+button('leave','Sair da sala'));
   }
   $('#clock').textContent='Tempo máximo restante · '+Math.floor(room.remaining/60)+':'+String(room.remaining%60).padStart(2,'0');return;
 }
 if(screen==='edit'&&host)return;
 if(screen!=='lobby'||!$('#lineups')){
   screen='lobby';lastList=lastChat='';
   shell(room.name,'<div id="lineups"></div><div id="messages" aria-live="polite"></div>'+
    '<form id="chat"><input aria-label="Mensagem" placeholder="Mensagem para a sala" maxlength="160" required><button>Enviar</button></form>',
    '<b id="roomCode">'+room.code+'</b>'+button('copy','Copiar convite')+button('leave','Sair da sala'));
   $('#chat').onsubmit=e=>{e.preventDefault();const input=$('#chat input');transact('chat',{message:input.value});input.value=''};
 }
 $('.roomHead h2').textContent=room.name;
 const signature=JSON.stringify({...room,chat:null,members:room.members.map(({ping,...v})=>v)});
 if(lastList!==signature){
   lastList=signature;
   $('#lineups').innerHTML=team(0,host)+'<div class="brief"><small>'+(room.private?'Privada':'Pública')+'　/　'+safe(document.querySelector('#region')?.textContent)+'</small>'+
    '<h3>'+modes[room.mode]+'</h3><p>'+(room.mode==='treino'?'Estande · todos contra todos':maps[room.map])+' · até '+room.minutes+' min</p>'+
    (!room.result&&room.mode!=='treino'?'<img class="plan" alt="Posições iniciais e objetivo" src="/menu/plan/'+room.mode+(room.map==='alpha'?'-alpha':'')+'.svg">':'')+
    (room.result?'<div class="result">'+safe(room.result.reason)+room.result.players.map(p=>'<div>'+safe(p.nick)+' · '+p.kills+' abates / '+p.deaths+' mortes</div>').join('')+'</div>':'')+
    '<label>Personagem<select id="lobbyHero">'+options(heroes,me.hero)+'</select></label>'+
    button('ready',me.ready?'Cancelar prontidão':'Estou pronto','',me.ready?'':'go')+
    (host?button('start','Iniciar partida','','go')+'<div class="mini">'+button('edit','Regras')+button('balance','Balancear')+button('shuffle','Embaralhar')+'</div>':'<p>Aguardando o anfitrião.</p>')+
    '<p>Mínimo de um jogador por equipe. Todos devem estar prontos. Voz e espectadores em desenvolvimento.</p></div>'+team(1,host);
   $('#lobbyHero').onchange=e=>transact('hero',{hero:+e.target.value});
 }
 for(const m of room.members)$('[data-player="'+m.id+'"]').textContent=m.ping==null?'—':m.ping+' ms';
 const chat=JSON.stringify(room.chat);
 if(lastChat!==chat){
   lastChat=chat;
   $('#messages').innerHTML=room.chat.map(m=>'<div><b>'+safe(m.nick)+'</b>　'+safe(m.msg)+'</div>').join('')||'Chat da sala';
   $('#messages').scrollTop=$('#messages').scrollHeight;
 }
}
dialog.onclick=async e=>{
 const b=e.target.closest('[data-room-action]');if(!b)return;
 const {roomAction:a,id}=b.dataset;
 if(a==='back'||a==='continue')return dialog.close();
 if(a==='refresh')return list();
 if(a==='select'){ $('#join [name=code]').value=id;$('#join [name=password]').focus();return }
 if(a==='leave')return transact('leave');
 if(!room)return;
 if(a==='edit'){
   screen='edit';shell('Regras da sala',form(room),button('cancelEdit','Cancelar'));rulesEvents(true);return;
 }
 if(a==='cancelEdit'){screen='lobby';refresh();return}
 if(a==='copy'){
   const link=location.origin+'/join/'+room.code+(room.invite?'#'+room.invite:'');
   try{await navigator.clipboard.writeText(link);message('Convite copiado.'+(location.hostname==='127.0.0.1'||location.hostname==='localhost'?' Este link é local.':''))}
   catch{window.prompt('Copie o convite',link)}
   return;
 }
 if(a==='ready')return transact(a,{ready:!room.members.find(m=>m.id===room.me).ready});
 if(a==='lock'||a==='unlock')return transact('lock',{team:+id,amount:room.locked[+id]+(a==='lock'?1:-1)});
 if(a==='end')return transact(a,{round:playing});
 transact(a,{id});
};
dialog.oncancel=e=>{
 if(ticket&&!playing){e.preventDefault();if(screen==='edit'){screen='lobby';refresh()}else message('Use Sair da sala para voltar ao menu.')}
};
dialog.onclose=()=>{if(playing)send('Editing',0)};
window.addEventListener('thedrs',e=>{
 if(e.detail==='room'&&playing){send('Editing',1);refresh()}
});
export function setupLobby(profile,start){
 identity=profile;launch=start;
 const join=location.pathname.match(/^\/join\/([a-z0-9]{6})\/?$/i);
 if(join){
   const invite=location.hash.slice(1);
   history.replaceState(null,'','/');
   openRooms(join[1]);transact('join',{...profile(),code:join[1],invite});
 }else{
   try{ticket=sessionStorage.getItem(storage)}catch{}
   if(ticket){
     shell('Retornando à sala','<p>Sincronizando jogadores…</p>',button('leave','Sair da sala'));
     transact('resume');
   }
 }
 setInterval(async()=>{
   if(!ticket||waiting)return;
   waiting=true;
   try{await transact('poll')}finally{waiting=false}
 },1000);
}
