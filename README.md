# TheDrs

Jogo PvP 3D feito em **Unity 6 (`6000.7.0f1`)** com cliente **WebGL** e servidor autoritativo em **Node.js**, incluindo os modos **Treino**, **Mover o Payload (Carga / Escolta)** e **Zona de Conflito** no mapa **Condomínio Forte do Golf (Alpha AAA)**.

## Estrutura do Projeto

- `Assets/` — Cenas, scripts C# (`Assets/Scripts/`), shaders customizados (`Assets/Resources/TheDrs/Maps/*.shader`), texturas, armas, personagens e mapa compilado (`reconstruido.json`).
- `Server/` — Servidor multiplayer PvP em Node.js (`sandbox-pvp.cjs`, `match-world.cjs`, `match-rules.cjs`) com compressão Brotli/Gzip e física/colisão por malha.
- `Tools/` — Scripts Python/Blender para gerar texturas (`generate_fdg_textures.py`), limpar/otimizar as torres (`prepare_fdg_tower.py`) e reconstruir o mapa (`build_fortedogolf_aaa.py`).
- `Packages/` e `ProjectSettings/` — Configuração do projeto Unity 6.

## Como Rodar Localmente

### 1. Abrir no Unity
1. Instale o **Unity Hub** e o **Unity 6000.7.0f1** (com o módulo **WebGL Build Support**).
2. Abra a pasta raiz do repositório no Unity Hub.
3. Para gerar o build WebGL em `Builds/Web/`, use o menu ou rode via terminal:
   ```powershell
   & "C:\Program Files\Unity\Hub\Editor\6000.7.0f1\Editor\Unity.exe" -batchmode -nographics -quit -buildTarget WebGL -projectPath "." -executeMethod TheDrsWebBuild.Build -logFile "Logs\WebBuild.log"
   ```

### 2. Subir o Servidor PvP (Node.js)
1. Instale o **Node.js 20+**.
2. Na raiz do projeto, execute:
   ```powershell
   node Server\sandbox-pvp.cjs 8767 127.0.0.1
   ```
3. Acesse no navegador: `http://127.0.0.1:8767/`

### 3. Controles no Jogo
- `WASD` mover · `Shift` correr · `C / Ctrl` agachar · `Espaço` pular
- `LMB` atirar · `RMB` mirar · `R` recarregar · `G` trocar arma · `H` guardar arma · `Tab` arsenal
- `E / F / Q` habilidades · `L` alternar clima (`Fim de Tarde`, `Dia Ensolarado`, `Chuva Tropical`)

## Menu WebGL · Fase 1

Abra a raiz do servidor para ver o menu. Arraste o personagem para girá-lo, selecione personagem e arma e entre pelo botão Jogar ou Treinamento. Durante o jogo, use Esc e escolha **Menu principal**. Links diretos como `/?modo=escolta&mapa=alpha` pulam o menu.

O menu mostra a ocupação das salas e o tempo de resposta HTTP do servidor. O perfil de visitante, a seleção, os últimos oito acessos e as preferências de áudio e movimento ficam no navegador. Sair da conta reinicia o perfil local. Autenticação, amigos, convites, grupos e estatísticas de carreira continuam em desenvolvimento.

### Integração e publicação

- `Server/Menu/` contém interface, estilos, ícones, áudio, fontes Barlow e Barlow Condensed com licenças SIL e a ponte JavaScript. Nenhum pacote de execução adicional é necessário.
- `Server/menu.cjs` e `Server/sandbox-pvp.cjs` servem o menu, os dados do build, o catálogo e a ocupação das salas.
- `Assets/Plugins/WebGL/Menu.jslib`, `Assets/Scripts/HumanoidSandbox.Menu.cs`, `HumanoidSandbox.cs` e `SandboxCombat.cs` conectam a prévia 3D aos modos de jogo. A iluminação e o cenário usam `Character.shader`, `MenuBackdrop.shader` e `MenuCity.png`.
- Siga os passos de execução acima. Nenhuma variável é obrigatória. Defina `THEDRS_REGION` antes de iniciar o Node para exibir a região real em vez do endereço do servidor.
- Para publicar, exporte o WebGL da mesma revisão e instale `Builds/Web/`, `Server/` e `Assets/Resources/TheDrs/` mantendo a estrutura relativa. Reinicie o Node após atualizações. Use um proxy HTTPS para encaminhar a raiz e todas as rotas, inclusive `/menu/`, `/Build/` e `/pvp/tick`, ao mesmo servidor. Servir apenas o HTML exportado pula a integração.

### Validação e continuidade

Execute `node --test Tools/test-menu.cjs Tools/test-fdg-ground.cjs` para verificar rotas, catálogo, ocupação e regressões do mapa. No Chrome local foram verificados sete tamanhos de tela de 720p a 4K, incluindo ultrawide, além da entrada em Escolta e Treinamento e do retorno do treino com preferências salvas. O console do WebGL ainda registra avisos sobre componentes de colisão ausentes. A validação entre redes distintas permanece pendente.

## Configurações · Fase 2

Entre pela raiz do servidor e abra **Configurações**. Na partida, pressione Esc para liberar o cursor e clique em **Configurações**. Ao terminar, selecione **Ativar câmera**. A partida continua durante a edição. Links legados com `?modo=` carregam o cliente direto com os controles originais.

- Aplique as alterações para gravá-las em `thedrs.preferences.2` no navegador. As mudanças de vídeo precisam de confirmação em 15 segundos. Cancelar descarta a edição. Tela cheia é um comando imediato do navegador.
- Em **Mouse e teclado**, clique no vínculo, pressione a nova tecla ou botão e use Delete para remover. Esc cancela a captura. F3 alterna a telemetria durante a partida. As teclas seguem o perfil ativo. Foram preservados os atalhos de habilidades e personagens do TheDrs.
- A câmera usa deslocamento acumulado em graus por pixel. Sem mira, cada eixo multiplica a sensibilidade livre. Em ADS, cada eixo multiplica a sensibilidade ADS, o multiplicador ADS e um único fator de ampliação. A ampliação corresponde ao valor mais próximo da razão entre as tangentes dos meios ângulos de visão livre e em ADS. O fator de sniper vale para a SR Reaper em ADS. O de habilidades atua durante estados especiais que bloqueiam as armas.
- **Mira** e **Mouse e teclado** aceitam até 20 perfis cada. A prioridade é ADS, arma, personagem e perfil ativo. Selecione o destino e o perfil desejado nos dois campos abaixo do nome. Códigos DRS2 transferem apenas o desenho da mira. A prévia e o jogo compartilham o mesmo desenho em Canvas 2D.
- **Interface** permite arrastar vida, munição e habilidades e ajustar os eixos. **Acessibilidade** inclui filtros de cor, cores das barras, contraste, redução de flashes e movimento. **Áudio** controla os canais existentes. O teste de entrada requer permissão explícita e HTTPS ou localhost. Não envia áudio ao servidor.

### Arquivos e publicação

`Server/Menu/settings.js`, `settings.css`, `options.js` e `controls.js` implementam o painel, validação, persistência, captura e desenho. A integração usa `index.html`, `menu.js`, `engine.js`, `Server/menu.cjs`, `Menu.jslib`, `HumanoidSandbox.Settings.cs`, `HumanoidSandbox.cs`, `SandboxCombat.cs`, `SandboxLighting.cs`, `SandboxMuzzleView.cs` e `Film.shader`. Não há pacotes ou variáveis de ambiente adicionais. Recompile o WebGL e publique junto com o servidor, seguindo os passos acima. O build anterior não possui a ponte de configurações.

### Testes e limites

Execute `node --test Tools/test-menu.cjs Tools/test-settings.mjs Tools/test-fdg-ground.cjs`. Os testes cobrem dados do catálogo, configurações padrão, importação, atalhos, multiplicadores e regressões do mapa. No Chrome local foram verificados painel no menu e treino, conflito de teclas, perfis, persistência após recarregar, confirmação e reversão de vídeo, captura, disparo automático com ADS e movimento. A renovação da captura pelo Unity podia interromper botões segurados. O estado agora é limpo ao perder a captura ou o foco.

Limites de FPS, entrada bruta e MSAA dependem do navegador e da GPU. A resolução interna é limitada a 4096 px por eixo e 8,3 MP. Faltam testes em outras GPUs e com dispositivos físicos de áudio. Permanecem os avisos de colisores do build. Voz em rede, áudio espacial, novos canais de som, legendas de fala, sincronização com conta e efeitos gráficos ausentes do renderizador continuam pendentes. A próxima fase cobre salas e multiplayer básico.


## Partidas personalizadas · Fase 3

### Jogar

1. Exporte o WebGL desta revisão e inicie `node Server/sandbox-pvp.cjs 8767 127.0.0.1`. Abra a raiz em `http://127.0.0.1:8767/`. Não use links com `?modo=` para salas personalizadas.
2. Em **Jogar → Partidas personalizadas**, escolha nome, modo, mapa, capacidade, duração máxima e privacidade. Salas privadas exigem uma senha de pelo menos quatro caracteres e não aparecem na lista pública.
3. Envie o código de seis caracteres ou use **Copiar convite**. Em salas protegidas, o link do anfitrião inclui uma credencial no fragmento após `#` que dispensa digitar a senha. Compartilhe-o apenas com os convidados. Entrar pelo código exige a senha. Cada participante precisa de um nome diferente na sala.
4. Escolha o personagem e a equipe. O anfitrião pode mover ou expulsar participantes, bloquear vagas, ajustar regras, balancear ou embaralhar equipes e transferir a liderança. Balancear ou embaralhar libera as vagas bloqueadas. Para começar, é preciso pelo menos uma pessoa por equipe e todos prontos. Treino livre usa combate individual no estande.
5. Durante o jogo, **Esc → Sala da partida** permite sair ou, para o líder, encerrar a rodada. A vitória do modo, o limite de tempo ou a saída de toda uma equipe também encerram a partida. O navegador recarrega o WebGL para voltar ao mesmo lobby, mostrar abates e mortes e permitir outra partida. A sessão usa `sessionStorage` na mesma aba.

### Servidor e publicação

- Sem dependências novas. A simulação do Node usa `THEDRS_TICK_HZ` opcional, de 30 a 60, com padrão de 30. Essa frequência é independente do envio de comandos HTTP do Unity e da atualização do lobby a cada segundo. `THEDRS_REGION` identifica a região do servidor.
- As salas são mantidas na memória de um processo. Reiniciar o Node remove as salas. Após 30 segundos de inatividade, a vaga é liberada e o próximo participante assume a liderança quando necessário. As sessões são de visitante, sem contas permanentes. Os comandos personalizados usam credencial individual, identificador de rodada e sequência crescente.
- Para acesso externo, publique o build e o servidor juntos conforme a Fase 1 em uma máquina com domínio e HTTPS. Encaminhe todas as rotas ao mesmo processo Node, inclusive `/join/*`, `/lobby`, `/pvp/tick`, `/menu/*` e `/Build/*`. Preserve o caminho, a consulta, os corpos de POST e os cabeçalhos de compressão. Não armazene respostas do lobby ou de partidas em cache. Não exponha a pasta do projeto como diretório estático.
- Exemplo para um proxy Nginx com certificado já configurado, dentro do bloco HTTPS do domínio:

```nginx
location / {
    proxy_pass http://127.0.0.1:8767;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_cache off;
}
```

- Defina `THEDRS_TRUST_PROXY=1` apenas se o Node estiver acessível exclusivamente pelo proxy que sobrescreve `X-Real-IP`. Assim o limite de tentativas considera o IP de origem. Abra o jogo pelo domínio público antes de copiar o convite. Um link com 127.0.0.1 aponta para o próprio computador.

### Integração e validação

- `Server/lobby.cjs` mantém as salas e verifica permissões. `Server/sandbox-pvp.cjs` integra as partidas ao mundo, combate e habilidades. `Server/menu.cjs` atende convites e gera diagramas dos mapas. `Server/Menu/rooms.js`, `rooms.css`, `index.html` e `menu.js` integram a interface. `Assets/Scripts/HumanoidSandbox.Menu.cs`, `HumanoidSandbox.cs` e `SandboxCombat.cs` conectam o Unity à rodada e impedem troca local de modo e equipe.
- Execute `node --test Tools/test-lobby.cjs Tools/test-menu.cjs Tools/test-settings.mjs Tools/test-fdg-ground.cjs`. O teste HTTP abre um servidor temporário em porta dinâmica e verifica disparo, dano, morte, respawn, isolamento de duas partidas 5×5 e transferência de liderança. As demais verificações incluem senhas, limites, sessões, prontidão, encerramento e regressões.
- Dois clientes Chrome/WebGL independentes na mesma máquina validaram a entrada por link, início, encerramento pelo anfitrião, retorno e segunda partida no treino e em Escolta no Forte do Golf. Os avisos anteriores de colisores e cache do Unity permanecem. Ainda falta validação externa entre redes distintas e sob latência real. A simulação limita deslocamentos recebidos do cliente, sem reconciliação completa. Espectadores, bots, modificadores avançados, convites por amizade e voz continuam pendentes.
- A Fase 4 aprofunda seleção de personagens, habilidades, objetivos, placar, HUD, reconexão e compensação de latência.
