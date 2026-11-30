# UX 01 — Auditoria (29/11/2026)

Ponto de partida da reformulação da interface. Tudo aqui foi conferido no
código ou medido na placa; o que não foi medido está marcado.

## Hardware (OK3576-C)

| Item | Situação | Consequência para a interface |
|---|---|---|
| SoC | Rockchip RK3576: 4× Cortex-A72 + 4× Cortex-A53 | animações na GPU; nada de layout pesado a cada quadro |
| RAM | 2 GB (1,9 GiB úteis) + zram | o frontend precisa caber em ~150–200 MiB e sumir durante os jogos |
| GPU | Mali-G52 (Bifrost), Mesa **Panfrost**: OpenGL ES 3.1 / OpenGL 3.1 | sem desfoque em tela cheia por quadro; só opacidade e transformações |
| Vulkan | **indisponível** (panvk recusa Bifrost v7) | Qt Quick usa OpenGL ES; PPSSPP cai para OpenGL |
| Vídeo | HDMI; VPU com decodificação HEVC/H.264 | fundos animados em vídeo seriam possíveis, mas não necessários |
| LEDs | só `green:heartbeat` (classe LED do kernel, na placa) | **não há hardware RGB**: ver 14-SMART-RGB |
| Rede | 2× Ethernet; sem Wi-Fi nem Bluetooth na placa | Wi-Fi/BT só com adaptador USB (o NetworkManager e o BlueZ já estão prontos) |

## Software

| Camada | Implementação |
|---|---|
| Sessões | greetd → `bigforlinx-session` → modo Jogo (cage, Wayland) ou Desktop (startx + Window Maker) |
| Frontend | **Big ForlinxOS Home**: Python 3 + PySide6 6.12 + QML (Qt Quick), tela cheia, sem navegador |
| Design | `qml/Theme.qml`: tokens de cor, tipografia, espaçamento, raio e duração; 5 temas (escuro, claro, gamer, retrô, alto contraste); escala de 800×480 a 4K |
| Controles | `gamepad.py`: evdev → teclas Qt (D-pad/analógico → setas, A → Enter, B → Esc, X → F3, Y → F2, LB/RB → PgUp/PgDn, Start → Menu, Guide → Home); combinação para sair dos jogos |
| Jogos | `library.py` (biblioteca), `systems.py` (40 plataformas), `runner.py` (um processo por vez; o launcher se esconde e para de desenhar enquanto o jogo roda) |
| Mídia removível | `media.py` + `importer.py` (identifica e liga jogos de SD/USB) |
| Remote Play | `remote.py` + Moonlight (`bigforlinx-moonlight`, decodificação pela VPU) |

## Inventário de funcionalidades (referência contra regressões)

Home (Jogos, Remote Play, Mídia, Desktop, Sistema, Configurações; "Continuar
jogando"; computadores pareados) · Jogos (todas as plataformas, contagem,
emulador disponível, pasta, favoritos, busca, iniciar) · Busca com teclado na
tela · Remote Play (parear por PIN, abrir Moonlight, perfis de qualidade) ·
Mídia (vídeos e músicas, mpv com VPU) · Sistema (CPU, memória, GPU/VPU,
temperaturas, rede) · Configurações (tema, escala, animações, sons, relógio,
sessão inicial, senha, reescanear, BIOS) · Menu rápido (Start) · Assistente
do primeiro acesso · Aviso de dispositivo conectado (procurar, copiar, jogar
do dispositivo, criar pastas, lixeira de danificados) · Toasts · Ponteiro do
mouse que some sozinho.

`tests/` cobre importador, biblioteca, plataformas, BIOS, mídia e opções de
core (41 testes). A interface é renderizada em Xvfb por `tools/ui-screenshot.sh`.

## Métricas de partida

| Métrica | Valor | Fonte |
|---|---|---|
| RAM do launcher (PSS), modo Jogo ocioso, 1080p | ~160 MiB | docs/30-PROGRESS.md |
| RAM em uso no modo Jogo ocioso | ~325 MiB (1,4 GiB livre para jogos) | idem |
| `reboot` → SSH | 28 s | idem |
| FPS da interface na placa | **a medir** (ver 20-BENCHMARKS) | — |

## Problemas encontrados nesta auditoria

| # | Problema | Situação |
|---|---|---|
| 1 | A lista de jogos não acompanhava o console selecionado (binding quebrado) | corrigido |
| 2 | Abrir **Mídia** varria recursivamente todos os discos externos na thread da interface: com um HD de 2 TB conectado, a tela congelava por minutos | corrigido (pastas de mídia + limite de entradas) |
| 3 | A busca de mídia ignorava `BIGFORLINX_MEDIA_ROOT`: os testes viam os discos reais do PC | corrigido |
| 4 | Dreamcast e PS2 não iniciavam (cores pedem OpenGL de desktop; o RetroArch é GLES) | corrigido (`bigforlinx-libretro-gles`) |
| 5 | Biblioteca sem capas nem fundo: só cards coloridos numa lista técnica | reformulada (07-HOME-SCREEN / 10-GAME-LIBRARY) |
| 6 | A referência visual não tem suporte a controle (só mouse) | o comportamento foi reimplementado *controller first* |
