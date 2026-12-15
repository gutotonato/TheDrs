# Mapas do TheDrs

| Modo | Mapa Clássico (TF2Maps) | Mapa Alpha |
| --- | --- | --- |
| Mover o Payload (Carga) | `PLMalaria/pl_scarlatine_a2_p1.vmf` | `Mapa reconstruído.blend` (`reconstruido.json`) |
| Zona de Conflito | `KOTHCojiQC/koth_coji_qc.vmf` | `Mapa reconstruído.blend` (`reconstruido.json`) |

Os dois VMFs vêm da coleção de mapas do próprio autor, sob os termos descritos no `README.md` do pacote TF2Maps. Os termos permitem usar, modificar e distribuir os arquivos em trabalhos que não sejam vendidos. Este porte de teste preserva essa condição.

`import_vmf.py` converte os sólidos, áreas de nascimento e entidades de objetivo para os recursos JSON do Unity. O TheDrs aplica o [pacote de texturas dos mapas](Texturas-dos-mapas.md) a partir dos nomes de material dos sólidos.

`import_blend.py` converte as coleções jogáveis (`01` a `06`) de `Mapa reconstruído.blend` em malha indexada + colisão (`reconstruido.json`), incluindo rota da carga na avenida nordeste (3 checkpoints com spawns dinâmicos por estágio) e zona de conflito na praça central.
