// Order shared with DrsKey. Escape is reserved for releasing the pointer.
export const actions=[
 ['Avançar','KeyW','ArrowUp'],['Recuar','KeyS','ArrowDown'],['Esquerda','KeyA','ArrowLeft'],['Direita','KeyD','ArrowRight'],
 ['Pular','Space'],['Agachar','ControlLeft','ControlRight'],['Correr','ShiftLeft','ShiftRight'],['Caminhar','AltLeft','AltRight'],
 ['Disparar','Mouse0'],['Mirar','Mouse2'],['Recarregar','KeyR'],['Trocar arma','KeyG'],['Golpe','KeyV'],['Guardar','KeyH','KeyX'],
 ['Modo de tiro','KeyM'],['Próxima arma','WheelUp','BracketRight'],['Arma anterior','WheelDown','BracketLeft'],
 ['Habilidade E','KeyE'],['Habilidade F','KeyF'],['Ultimate','KeyQ'],['Ombro','KeyT','Mouse1'],['Arsenal','Tab','KeyB'],
 ['Clima','KeyL'],['Maruan','Digit1'],['Kinho','Digit2'],['Lucão','Digit3'],['Desempenho','F3'],['Alternar postura','KeyC']
];
export const zooms=[1,1.25,1.5,2,3,4,6,8,12];
export const categories=['Jogo','Vídeo','Áudio','Mouse e teclado','Mira','Acessibilidade','Interface','Rede e desempenho'];
export const groups=[],defaults={};
const add=(i,...rows)=>{
 groups[i]??=[];
 for(const [key,name,value,min,max,step,help] of rows){
   defaults[key]=value;
   groups[i].push({key,name,value,min,max,step:step||1,help});
 }
};
const toggle=(k,n,v=true,help)=>[k,n,v,null,null,null,help];
const percent=(k,n,v=100)=>[k,n,v,0,100];
const choice=(k,n,v,values)=>[k,n,v,values];
add(0,['fov','Campo de visão',58,48,95,1,'Ângulo vertical em graus fora do ADS. A mira usa a óptica da arma.'],
 percent('shake','Balanço e impacto da câmera'),toggle('autoReload','Recarregar ao tentar disparar sem munição'),
 toggle('autoSwap','Priorizar troca com carregador vazio',false,'Usa a segunda arma se ela tiver munição.'),
 toggle('toggleAim','Alternar ADS em vez de segurar',false),toggle('toggleSprint','Alternar corrida',false),
 toggle('toggleDuck','Alternar agachamento',false),toggle('hit','Indicador de acerto'),toggle('damage','Números de dano'),
 toggle('hurt','Borda de dano recebido'),toggle('kill','Confirmação de eliminação'));
add(1,['render','Escala de renderização (%)',100,50,200,5,'Escala da resolução lógica da janela, limitada pela GPU e por 8,3 MP.'],
 choice('fps','FPS na partida',60,[30,45,60,90,120,144,240]),choice('idle','FPS no menu',30,[15,30,60,90,120]),
 choice('background','FPS em segundo plano',15,[5,10,15,30]),
 ['brightness','Brilho',100,50,150],['contrast','Contraste',100,50,150],['gamma','Gama',1,.6,1.6,.05],
 choice('textures','Texturas',0,{'0':'Originais','1':'Metade','2':'Quarto','3':'Oitavo'}),
 choice('shadows','Sombras · atualizações/s',24,[0,8,12,24,30,60]),['distance','Distância de visão (m)',950,150,950,10],
 choice('aa','Antialiasing MSAA',0,[0,2,4]),toggle('anisotropic','Filtro anisotrópico'),toggle('mirror','Reflexos na água'),
 toggle('ao','Oclusão de ambiente'),toggle('bloom','Bloom'));
export const levels=['Muito baixo','Baixo','Médio','Alto','Ultra','Competitivo'];
export const presets=[
 [50,3,0,200,0,0,0,0,0],[70,2,8,320,0,0,0,0,0],[85,1,12,550,0,1,0,1,0],
 [100,0,24,950,0,1,1,1,1],[125,0,30,950,4,1,1,1,1],[85,1,0,750,0,1,0,0,0]
].map(row=>Object.fromEntries(['render','textures','shadows','distance','aa','anisotropic','mirror','ao','bloom'].map((k,i)=>[k,i>4?!!row[i]:row[i]])));
add(2,percent('volume','Volume geral'),percent('effects','Efeitos sonoros'),percent('shots','Disparos nos efeitos'),percent('ui','Sons da interface',45),
 percent('mic','Ganho do teste de microfone'),toggle('noise','Supressão de ruído'),toggle('echo','Cancelamento de eco'));
const precise=(k,n,v=1)=>[k,n,v,.0001,5,.0001,'Ajuste de precisão. Digite até quatro casas decimais.'];
add(3,precise('x','Eixo horizontal · graus/px',.275),precise('y','Eixo vertical · graus/px',.245),
 precise('hip','Sem mira'),precise('ads','Sensibilidade ADS',.62),precise('mult','Multiplicador ADS'),precise('sniper','SR Reaper em ADS'),
 precise('ability','Em habilidades especiais'),toggle('invertX','Inverter horizontal',false),toggle('invertY','Inverter vertical',false),
 ['smooth','Suavização (ms)',0,0,100],toggle('raw','Solicitar entrada bruta ao capturar',false,'Se não houver suporte, o navegador usa captura normal.'),
 toggle('individual','Multiplicadores por ampliação',false),precise('globalZoom','Todas as ampliações'),
 ...zooms.map((z,i)=>precise('z'+i,z+'×')));
add(4,choice('style','Formato','Cruz dinâmica',['Cruz','Ponto','Círculo','Cruz e ponto','Círculo e ponto','T','Cruz dinâmica','Personalizada']),
 ['color','Cor principal','#ffffff'],percent('alpha','Opacidade'),['size','Escala (%)',100,25,200],['weight','Espessura geral',1,.5,3,.1],
 ['angle','Rotação (°)',0,0,360],toggle('outline','Contorno'),['edge','Cor do contorno','#101316'],['stroke','Espessura do contorno',1,.5,4,.5],
 percent('edgeAlpha','Opacidade do contorno',75),toggle('dot','Ponto central adicional',false),['radius','Raio do ponto',1.5,.5,12,.5],
 ['dotColor','Cor do ponto','#ffffff'],percent('dotAlpha','Opacidade do ponto'),toggle('dotEdge','Contornar ponto'));
for(const [p,label] of [['in','Internas'],['out','Externas']])add(4,toggle(p,label,p==='in'),[p+'Len',label+' · comprimento',p==='in'?9:5,1,30],
 [p+'Width',label+' · espessura',2,.5,10,.5],[p+'Gap',label+' · espaço',p==='in'?6:20,0,45,.5],
 percent(p+'Alpha',label+' · opacidade'),[p+'Move',label+' · movimento',4,0,20],[p+'Shot',label+' · disparo',3,0,15,.5]);
add(5,choice('vision','Correção de cores','Normal',['Normal','Deuteranopia','Protanopia','Tritanopia']),percent('strength','Intensidade da correção'),
 ['ally','Barras aliadas','#56efbf'],['enemy','Barras adversárias','#ef4545'],toggle('high','Alto contraste',false),
 ['font','Texto das configurações (%)',100,90,130,5],toggle('reduce','Reduzir transições e partículas do menu',false),
 toggle('flashes','Reduzir flashes e brilho intenso',false),percent('shake','Intensidade do tremor'));
add(6,['hud','Escala do HUD (%)',100,65,115],['opacity','Opacidade em combate',100,25,100],
 toggle('tips','Atalhos'),toggle('objectives','Objetivos'),toggle('abilities','Habilidades'),toggle('bars','Barras de vida'),
 ...['life','skill','ammo'].flatMap((k,i)=>['X','Y'].map(axis=>percent(k+axis,['Vida','Habilidades','Munição'][i]+' · '+axis,i===2||axis==='Y'&&i===1?100:0))));
add(7,toggle('stats','Exibir FPS e tempo de quadro',false),toggle('ping','Exibir latência HTTP',false));
export const bindings=()=>actions.map(([,a,b])=>[a,b||'']);
export function validated(i,data){
 const values={};
 for(const {key,value,min,max,step} of groups[i]){
   const v=data?.[key];
   if(typeof v!==typeof value)continue;
   if(Array.isArray(min)?min.includes(v):min && typeof min==='object'?Object.hasOwn(min,v):
      typeof v==='string'?/^#[0-9a-f]{6}$/i.test(v):typeof v==='boolean'||(v>=min&&v<=max&&Number.isFinite(v))){
     values[key]=typeof v==='number'&&typeof min==='number'?Number((Math.round(v/step)*step).toFixed(4)):v;
   }
 }
 return values;
}
export function factor(p,aim,gun,ability,zoom){
 return (ability?p.ability:1)*(aim?p.ads*p.mult*(gun===17?p.sniper:1)*(p.individual?p['z'+zoom]:p.globalZoom):p.hip);
}
