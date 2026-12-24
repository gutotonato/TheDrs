# TheDrs · Pacote de texturas dos mapas

Sete texturas difusas de 1024 × 1024, em JPEG, da biblioteca [Poly Haven](https://polyhaven.com/textures), sob [CC0](https://polyhaven.com/license).

| Arquivo | Origem | Superfície |
| --- | --- | --- |
| ConcreteWall.jpg | [Concrete](https://polyhaven.com/a/concrete) | Paredes dos mapas |
| ConcreteFloor.jpg | [Hangar Concrete Floor](https://polyhaven.com/a/hangar_concrete_floor) | Pisos de concreto |
| Wood.jpg | [Wood Plank Wall](https://polyhaven.com/a/wood_plank_wall) | Tábuas, vigas e divisórias |
| Metal.jpg | [Metal Plate](https://polyhaven.com/a/metal_plate) | Chapas, portas e escadas |
| Bricks.jpg | [Mixed Brick Wall](https://polyhaven.com/a/mixed_brick_wall) | Paredes de tijolo |
| Tiles.jpg | [Worn Tile Floor](https://polyhaven.com/a/worn_tile_floor) | Pisos e painéis de cerâmica |
| Terrain.jpg | [Gravel Concrete](https://polyhaven.com/a/gravel_concrete) | Cascalho e terreno áspero |

No TheDrs, as imagens ficam em `Assets/Resources/TheDrs/Maps/Textures` e os materiais são atribuídos pelas referências de superfície dos VMFs. A projeção em escala métrica é feita pelo shader dos mapas. Água e vidro têm acabamentos no próprio shader.

A licença CC0 cobre as sete imagens deste pacote. A geometria dos mapas tem seus próprios termos, registrados em [Mapas.md](Mapas.md).

## Materiais e ilumina??o do Forte do Golf

Ao alterar uma textura de base, execute `python Tools/build_surface_maps.py` na raiz do projeto com Pillow instalado. O script usa a luminosidade da textura para estimar o relevo. Os par?metros de cada material ficam em `profiles`. Os arquivos `*Detail.png` j? est?o versionados e podem ser usados diretamente na compila??o.

| Canal linear | Uso em MapSurface |
| --- | --- |
| R e G | Inclina??o nos dois eixos da textura, com 0,5 como valor neutro |
| B | Rugosidade seca, reduzida nas faces expostas ? chuva |
| A | Oclus?o local das cavidades do material |

Mantenha sRGB desativado, repeti??o nas duas dire??es e mipmaps. A oclus?o em tela complementa a oclus?o da textura em ?reas de contato.

A c?mera local ativa `SandboxLighting` no mapa `alpha`. O mapa de sombras usa 1024 ? 1024 pixels e at? 24 capturas por segundo. A c?mera de reflex?o usa 512 ? 288 pixels e at? 15 capturas por segundo. A camada 30 identifica a grama que fica fora dessas capturas. H? uma reflex?o planar por quadro, com prioridade para as piscinas externas. Ao alterar o n?vel da ?gua, revise os limites e as alturas em `OnPreCull`. O reflexo pr?-calculado da piscina continua dispon?vel ? dist?ncia.

O shader `Film` usa a textura de profundidade da c?mera para amostrar a neblina e calcular a oclus?o. Sem suporte a essa textura, o mapa conserva a neblina de dist?ncia. O brilho usa um quarto da resolu??o em cada eixo. A curva de tons ? uma aproxima??o filmic de ACES. A transmiss?o nas folhas e na grama aproxima o espalhamento subsuperficial em materiais finos.

Para conferir no navegador, alterne os tr?s climas com **L**, olhe a ?gua em ?ngulo rasante e caminhe sob as ?rvores. Troque para Treino e volte ao Forte do Golf para conferir a recria??o das c?meras auxiliares e a leitura do HUD.
