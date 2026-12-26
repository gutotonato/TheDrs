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
