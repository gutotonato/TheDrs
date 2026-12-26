const {randomInt, randomUUID, scrypt, timingSafeEqual} = require('node:crypto');
const hash = require('node:util').promisify(scrypt);
const alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
const code = () => Array.from({length:6},()=>alphabet[randomInt(alphabet.length)]).join('');
const text = (v,n) => typeof v==='string' ? v.replace(/[\x00-\x1f\x7f]/g,' ').trim().slice(0,n) : '';
function check(ok, message, status=400) {
  if(!ok) throw Object.assign(new Error(message),{status});
}
function rules(data) {
  const {mode,map,capacity,minutes}=data;
  check(['treino','escolta','controle'].includes(mode),'Modo inválido.');
  check(['padrao','alpha'].includes(map),'Mapa inválido.');
  check([2,4,6,8,10].includes(capacity),'Escolha de 1 a 5 por equipe.');
  check([5,10,15,20,30,45,60].includes(minutes),'Duração inválida.');
  const name=text(data.name,40);
  check(name,'Informe o nome da sala.');
  return {name,mode,map:mode==='treino'?'padrao':map,capacity,minutes};
}
module.exports=function createLobby({createRoom,reply}) {
  const rooms=new Map(), sessions=new Map(), attempts=new Map();
  const count=(r,team)=>[...r.members.values()].filter(m=>m.team===team).length;
  const clearReady=r=>{for(const m of r.members.values())m.ready=false};
  function end(r,reason) {
    const match=r.match;
    if(!match)return;
    r.result={reason,players:[...match.players.values()].map(p=>({nick:r.members.get(p.id)?.nick,kills:p.kills,deaths:p.deaths}))};
    r.match=null;
    clearReady(r);
  }
  function leave(r,m) {
    sessions.delete(m.ticket);
    r.members.delete(m.id);
    if(r.match){r.match.players.delete(m.id);r.match.expected=r.members.size}
    if(!r.members.size){rooms.delete(r.code);return}
    if(r.host===m.id)r.host=r.members.keys().next().value;
    if(!count(r,0)||!count(r,1))end(r,'Uma equipe ficou sem jogadores.');
  }
  function snapshot(r,me) {
    const match=r.match;
    return {...r.rules,code:r.code,private:r.private,host:r.host,me:me.id,
      invite:me.id===r.host?r.invite:undefined,locked:r.locked,round:match?.key||null,
      result:r.result,chat:r.chat,
      remaining:match?Math.max(0,Math.ceil((match.deadline-Date.now())/1000)):0,
      members:[...r.members.values()].map(({id,nick,team,hero,ready,ping})=>({id,nick,team,hero,ready,ping}))};
  }
  function enter(r,d,now) {
    check(!r.match,'Partida em andamento.',409);
    const sizes=[count(r,0),count(r,1)];
    let team=sizes[0]<=sizes[1]?0:1;
    const full=t=>sizes[t]+r.locked[t]>=r.rules.capacity/2;
    if(full(team))team=1-team;
    check(!full(team),'Sala cheia.',409);
    const nick=text(d.nick,22);
    check(nick,'Informe seu nome.');
    check(![...r.members.values()].some(m=>m.nick.toLowerCase()===nick.toLowerCase()),'Nome em uso nesta sala.',409);
    const m={id:randomUUID(),ticket:randomUUID(),nick,team,hero:[0,1,2].includes(d.hero)?d.hero:0,ready:false,last:now};
    r.members.set(m.id,m);sessions.set(m.ticket,{r,m});
    r.host??=m.id;
    return {ticket:m.ticket,...snapshot(r,m)};
  }
  async function action(d,ip,now=Date.now()){
    check(d&&typeof d.action==='string','Requisição inválida.');
    const a=d.action;
    if(['list','create','join'].includes(a)){
      const limit=attempts.get(ip);
      if(!limit||limit.until<=now)attempts.set(ip,{n:1,until:now+60000});
      else check(++limit.n<=60,'Muitas tentativas. Aguarde um minuto.',429);
      if(a==='list')return {rooms:[...rooms.values()].filter(r=>!r.private&&!r.match).map(r=>({
        ...r.rules,code:r.code,password:!!r.password,size:r.members.size,available:r.rules.capacity-r.locked[0]-r.locked[1]-r.members.size
      }))};
      const password=typeof d.password==='string'?d.password:'';
      check(password.length<=64,'Senha muito longa.');
      if(a==='create'){
        const config=rules(d),salt=randomUUID();
        check(!d.private||password.length>=4,'Use pelo menos 4 caracteres na senha privada.');
        const digest=password?await hash(password,salt,32):null;
        check(rooms.size<100,'Servidor cheio.',503);
        let key=code();while(rooms.has(key))key=code();
        const r={code:key,rules:config,private:!!d.private,password:digest,salt,invite:digest?randomUUID():null,
          members:new Map(),locked:[0,0],chat:[],match:null,result:null};
        const joined=enter(r,d,now);
        rooms.set(key,r);return joined;
      }
      const r=rooms.get(text(d.code,6).toUpperCase());
      check(r&&d.code.trim().length===6,'Sala inexistente ou expirada.',404);
      if(r.password&&d.invite!==r.invite){
        check(password&&timingSafeEqual(await hash(password,r.salt,32),r.password),'Esta sala exige uma senha válida.',403);
        check(rooms.get(r.code)===r,'Sala expirada.',404);
      }
      return enter(r,d,now);
    }
    const session=sessions.get(d.ticket);
    check(session,'Você saiu da sala ou a sessão expirou.',401);
    const {r,m}=session;
    m.last=now;
    if(Number.isFinite(d.ping))m.ping=Math.round(Math.min(9999,Math.max(0,d.ping)));
    if(a==='leave'){leave(r,m);return {left:true}}
    if(a==='resume'){
      sessions.delete(m.ticket);
      m.ticket=randomUUID();m.sequence=0;
      sessions.set(m.ticket,{r,m});
      return {ticket:m.ticket,...snapshot(r,m)};
    }
    if(a==='poll')return snapshot(r,m);
    if(a==='end'){
      check(m.id===r.host,'Apenas o anfitrião.',403);
      check(r.match&&r.match.key===d.round,'Rodada encerrada.',409);
      end(r,'Encerrada pelo anfitrião.');
      return snapshot(r,m);
    }
    check(!r.match,'A partida já começou.',409);
    const target=r.members.get(d.id);
    if(a==='ready')m.ready=d.ready===true;
    else if(a==='hero'){
      check([0,1,2].includes(d.hero),'Personagem inválido.');
      m.hero=d.hero;m.ready=false;
    }else if(a==='chat'){
      const msg=text(d.message,160);
      check(msg&&(!m.sent||now-m.sent>=500),'Aguarde antes de enviar outra mensagem.');
      m.sent=now;r.chat.push({nick:m.nick,msg});if(r.chat.length>35)r.chat.shift();
    }else if(a==='team'){
      check(target&&(target===m||m.id===r.host),'Sem permissão.',403);
      const t=1-target.team;
      check(count(r,t)+r.locked[t]<r.rules.capacity/2,'Equipe cheia.');
      target.team=t;target.ready=false;
    }else{
      check(m.id===r.host,'Apenas o anfitrião.',403);
      switch(a){
        case 'kick':case 'transfer':
          check(target&&target!==m,'Jogador indisponível.');
          if(a==='kick')leave(r,target);else r.host=target.id;
          break;
        case 'edit':{
          const config=rules(d);
          check([0,1].every(t=>count(r,t)<=config.capacity/2),'Há jogadores demais em uma equipe.');
          r.rules=config;r.locked=[0,0];clearReady(r);break;
        }
        case 'lock':
          check([0,1].includes(d.team)&&Number.isInteger(d.amount)&&d.amount>=0&&d.amount+count(r,d.team)<=r.rules.capacity/2,'Limite de vagas inválido.');
          r.locked[d.team]=d.amount;break;
        case 'balance':case 'shuffle':{
          const order=[...r.members.values()];
          if(a==='shuffle')for(let i=order.length-1;i>0;i--){
            const j=randomInt(i+1);[order[i],order[j]]=[order[j],order[i]];
          }
          r.locked=[0,0];order.forEach((p,i)=>p.team=i%2);clearReady(r);break;
        }
        case 'start':{
          check(count(r,0)&&count(r,1),'É preciso um jogador por equipe.');
          check([...r.members.values()].every(p=>p.ready),'Aguarde todos ficarem prontos.');
          const {mode,map,minutes}=r.rules;
          const match=createRoom(mode,now,map,randomUUID());
          match.deadline=now+minutes*60000;match.custom=true;match.expected=r.members.size;match.created=now;
          const slots=[0,1];
          for(const p of r.members.values()){
            p.slot=slots[p.team];slots[p.team]+=2;p.sequence=0;
          }
          r.match=match;r.result=null;break;
        }
        default:check(false,'Ação desconhecida.');
      }
    }
    return snapshot(r,m);
  }
  function authorize(input,now){
    const session=sessions.get(input.ticket);
    if(!session)return null;
    const {r,m}=session;
    if(!r.match||r.match.key!==input.round||!Number.isSafeInteger(input.sequence)||input.sequence<=m.sequence)return null;
    m.last=now;m.sequence=input.sequence;
    return {room:r.match,member:m};
  }
  function step(now,simulate){
    for(const [ip,v] of attempts)if(v.until<=now)attempts.delete(ip);
    for(const r of rooms.values()){
      for(const m of r.members.values())if(now-m.last>30000 || (r.match && now-(r.match.players.get(m.id)?.stamp??r.match.created)>30000))leave(r,m);
      const match=r.match;
      if(!match||!r.members.size)continue;
      if(match.finishedAt){
        if(now-match.finishedAt>=5000)end(r,(match.state.vencedor===0?'Azul':'Vermelho')+' venceu.');
      }else if(now>=match.deadline)end(r,'Tempo limite atingido.');
      else if(match.players.size===r.members.size)simulate(match,now);
      else match.last=now;
    }
  }
  async function handle(req,res){
    try{
      check(req.method==='POST'&&req.headers['content-type']?.split(';')[0]==='application/json','Envie JSON por POST.',405);
      const chunks=[];let bytes=0;
      for await(const chunk of req){bytes+=chunk.length;check(bytes<=4096,'Mensagem grande demais.',413);chunks.push(chunk)}
      const d=JSON.parse(Buffer.concat(chunks).toString());
      const ip=process.env.THEDRS_TRUST_PROXY==='1'?req.headers['x-real-ip']||req.socket.remoteAddress:req.socket.remoteAddress;
      reply(res,200,await action(d,ip));
    }catch(e){reply(res,e.status||400,{error:e.status?e.message:'Pedido inválido.'})}
  }
  return {handle,step,authorize,action};
};
