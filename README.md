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
