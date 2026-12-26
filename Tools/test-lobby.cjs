const test=require('node:test');
const assert=require('node:assert/strict');
const {spawn}=require('node:child_process');
const {once}=require('node:events');
const {setTimeout:sleep}=require('node:timers/promises');
const createLobby=require('../Server/lobby.cjs');
const world=require('../Server/match-world.cjs');
const config={action:'create',name:'Teste',nick:'Ana',mode:'treino',map:'padrao',minutes:5,capacity:10};
const make=()=>createLobby({createRoom:world.createRoom});
const join=(r,nick='Bia')=>({action:'join',nick,code:r.code});
const cmd=(m,action,more={})=>({action,ticket:m.ticket,...more});
async function start(lobby,...members){
  for(const m of members)await lobby.action(cmd(m,'ready',{ready:true}));
  return lobby.action(cmd(members[0],'start'));
}

test('senha, convite privado, limite de vagas e credenciais individuais',async()=>{
  const {action}=make();
  const a=await action({...config,private:true,password:'teste',capacity:2});
  assert.match(a.code,/^[A-Z0-9]{6}$/);
  assert.equal((await action({action:'list'})).rooms.length,0);
  await assert.rejects(action({...join(a),password:'errada'}),{status:403});
  const b=await action({...join(a),invite:a.invite});
  assert.notEqual(b.ticket,a.ticket);
  assert.equal(b.invite,undefined);
  assert.ok(!JSON.stringify(b).includes(a.ticket));
  await assert.rejects(action({...join(a,'Caio'),password:'teste'}),/cheia/);
  await action(cmd(b,'leave'));
  const c=await action({...join(a,'Caio'),password:'teste'});
  assert.equal(c.host,a.me);
  await assert.rejects(action(cmd(b,'poll')),{status:401});
});
test('equipes, prontidão, permissões e troca de liderança',async()=>{
  const {action}=make();
  const a=await action(config),b=await action(join(a));
  await assert.rejects(action(cmd(b,'start')),{status:403});
  await assert.rejects(action(cmd(b,'kick',{id:a.me})),{status:403});
  await assert.rejects(action(cmd(a,'start')),/prontos/);
  await action(cmd(b,'team',{id:b.me}));
  await assert.rejects(action(cmd(a,'start')),/equipe/);
  await action(cmd(a,'balance'));
  await action(cmd(a,'lock',{team:1,amount:4}));
  await assert.rejects(action(cmd(a,'team',{id:a.me})),/cheia/);
  const info=await action(cmd(b,'chat',{message:'Olá'}));
  assert.deepEqual(info.chat,[{nick:'Bia',msg:'Olá'}]);
  await action(cmd(a,'leave'));
  assert.equal((await action(cmd(b,'poll'))).host,b.me);
});
test('o servidor isola rodadas e rejeita comandos repetidos e sessões substituídas',async()=>{
  const l=make(),a=await l.action(config),b=await l.action(join(a));
  const r=await start(l,a,b), packet={ticket:b.ticket,round:r.round,sequence:1};
  assert.equal(l.authorize(packet,Date.now()).member.team,1);
  assert.equal(l.authorize(packet,Date.now()),null);
  await assert.rejects(l.action(cmd(b,'end',{round:r.round})),{status:403});
  const c=await l.action(cmd(b,'resume'));
  assert.equal(l.authorize({...packet,sequence:2},Date.now()),null);
  await l.action(cmd(a,'end',{round:r.round}));
  const next=await start(l,a,c);
  assert.notEqual(next.round,r.round);
  assert.equal(l.authorize({...packet,ticket:c.ticket},Date.now()),null);
});
test('limite de tempo, expiração, promoção automática e proteção de códigos',async()=>{
  const l=make(),a=await l.action(config),b=await l.action(join(a));
  const {round}=await start(l,a,b);
  const now=Date.now()+301000;
  for(const m of [a,b]){
    const {room}=l.authorize({round,sequence:1,ticket:m.ticket},now);
    room.players.set(m.me,{stamp:now,kills:0,deaths:0,id:m.me});
  }
  l.step(now,()=>assert.fail());
  const done=await l.action(cmd(b,'poll'),'b',now+20000);
  assert.equal(done.round,null);assert.match(done.result.reason,/Tempo/);
  l.step(now+31000,()=>assert.fail());
  assert.equal((await l.action(cmd(b,'poll'),'b',now+31001)).host,b.me);
  for(let i=0;i<60;i++)await assert.rejects(l.action(join({code:'000000'}),'ip',now),{status:404});
  await assert.rejects(l.action(join(a),'ip',now),{status:429});
});
test('servidor HTTP real sincroniza acertos, eliminação, respawn e nova partida', {timeout:60000},async t=>{
  const child=spawn(process.execPath,[require.resolve('../Server/sandbox-pvp.cjs'),'0','127.0.0.1'],{windowsHide:true,stdio:['ignore','pipe','inherit']});
  t.after(()=>child.kill());
  const [line]=await once(child.stdout,'data');
  const root=line.toString().match(/http:\/\/[^/]+/)[0];
  async function post(body,route='/lobby',expected=200){
    const response=await fetch(root+route,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const json=await response.json();assert.equal(response.status,expected,json.error);return json;
  }
  const a=await post(config),b=await post({...join(a),hero:1});
  assert.match(await (await fetch(root+'/join/'+a.code)).text(),/id="command"/);
  const {round}=await start({action:d=>post(d)},a,b);
  const player=m=>{
    let sequence=0;
    return data=>post({ticket:m.ticket,id:m.me,round,sequence:++sequence,...data},'/pvp/tick');
  };
  const blue=player(a),red=player(b);
  await blue();const first=await red();
  assert.equal(first.others[0].id,a.me);
  await post({ticket:b.ticket,round,sequence:1},'/pvp/tick',403);
  const check=await red({id:a.me,switchTeam:true,character:2,hp:9999,kills:100});
  assert.equal(check.self.id,b.me);assert.equal(check.self.hp,200);
  assert.equal(check.self.team,1);assert.equal(check.self.kills,0);
  let s;
  for(let n=0;n<18;n++){
    await sleep(110);
    s=await blue({fire:true,dx:0,dy:0,dz:1,oy:1.21,aiming:true,weapon:9});
    if(s.self.kills)break;
  }
  assert.equal(s.self.kills,1);assert.equal(s.others[0].hp,0);
  const dead=await red({character:0});assert.equal(dead.self.deaths,1);assert.ok(dead.self.respawn>0);
  await sleep(2700);
  const alive=await red();assert.equal(alive.self.hp,200);assert.equal(alive.self.spawn,2);
  const done=await post(cmd(a,'end',{round}));assert.equal(done.result.players[0].kills,1);
  await post({ticket:a.ticket,round,sequence:50},'/pvp/tick',403);
  for(const mode of ['controle','escolta']){
    await post({...config,action:'edit',ticket:a.ticket,mode,map:'alpha'});
    const next=await start({action:d=>post(d)},a,b);
    for(const m of [a,b]){
      const snap=await post({ticket:m.ticket,round:next.round,sequence:1},'/pvp/tick');
      assert.equal(snap.objective.mode,mode);assert.equal(snap.objective.mapId,'alpha');
    }
    await sleep(120);
    await post(cmd(a,'end',{round:next.round}));
  }
  // Two matches can use the same map and mode without sharing combatants.
  const parties=[];
  for(let i=0;i<2;i++){
    const owner=await post({...config,mode:'controle',map:'alpha'});
    const members=[owner];
    for(let n=1;n<10;n++)members.push(await post(join(owner,'Operador '+n)));
    await post(join(owner,'Extra'),'/lobby',409);
    const match=await start({action:d=>post(d)},...members);
    const tick=(m,sequence)=>post({ticket:m.ticket,id:m.me,sequence,round:match.round},'/pvp/tick?modo=controle&mapa=alpha');
    await Promise.all(members.map(m=>tick(m,1)));
    parties.push({members,tick,match});
  }
  for(const {members,tick,match} of parties){
    const snapshots=await Promise.all(members.map(m=>tick(m,2)));
    assert.equal(snapshots.filter(s=>s.self.team===0).length,5);
    for(const {self,others,online} of snapshots){
      assert.equal(online,10);
      assert.deepEqual(new Set([self,...others].map(p=>p.id)),new Set(members.map(m=>m.me)));
    }
    await post(cmd(members[0],'leave'));
    const changed=await post(cmd(members[1],'poll'));
    assert.equal(changed.host,members[1].me);
    assert.equal(changed.round,match.round);
    await post(cmd(members[1],'end',{round:match.round}));
  }
});
