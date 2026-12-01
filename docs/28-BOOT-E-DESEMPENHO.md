# Tela de boot e desempenho de PS1/PSP

Trabalho de 01/12/2026 na OK3576-C: o que foi mudado, por quê e o que foi medido.

## PlayStation: núcleo PCSX-ReARMed novo

**Problema.** O `libretro-pcsx-rearmed` do Arch Linux ARM é um build de
**maio de 2016** (r15-542). Com o *Driver (USA)*:

- recusava o `.cue` quando o caminho era longo ("unsupported/invalid CD image"),
  como o `~/Jogos/psx/Driver - You Are the Wheelman (USA) (Rev 1)/…` criado
  pela importação;
- com um caminho curto, carregava e depois caía (SIGSEGV, gravado pelo
  `systemd-coredump`).

**Correção.** O pacote `bigforlinx-libretro-pcsx` compila o PCSX-ReARMed atual
(commit fixo, SHA-256 conferido) com os padrões do upstream para aarch64:
dynarec `ari64`, GPU NEON e renderização da GPU em thread. Ele substitui o
pacote antigo (`provides/conflicts/replaces`). O arquivo do GitHub não traz
os submódulos, então `libchdr` e `libretro-common` entram como fontes
próprias, também com commit fixo.

**Medição** (RetroArch sem tela, sem áudio e sem limite de velocidade,
configuração isolada; *Driver*, 18 000 quadros = 5 min de jogo):

| Núcleo | Quadros/s | Velocidade |
|---|---|---|
| ALARM 2016 | 104 | 174 % (média; com caminho curto) |
| `bigforlinx-libretro-pcsx` | **936** | 1559 % |

O launcher grava, só quando faltam, `pcsx_rearmed_drc = enabled`,
`pcsx_rearmed_gpu_thread_rendering = auto` e `pcsx_rearmed_bios = auto`.

**BIOS.** Não deixa o jogo mais rápido. Sem BIOS, o núcleo usa uma BIOS
emulada (HLE), que roda a maioria dos jogos. Uma BIOS real (`scph5501.bin`,
`scph1001.bin` ou `scph7001.bin`) em `~/Jogos/bios` melhora a
**compatibilidade**: memory card, áudio de CD e alguns travamentos.

## PSP: ajuste do PPSSPP para a Mali-G52

O PPSSPP estava em resolução 2× com filtro anisotrópico 4×. Nesta GPU, os
jogos 3D não chegavam a 60 FPS. O launcher aplica **uma vez** (por versão do
ajuste, em `~/.config/bigforlinx/emulator-tuning.json`):

- resolução 1×, sem filtro anisotrópico e sem MSAA;
- curvas em qualidade baixa e *lazy texture caching*;
- pular quadros só quando um quadro for atrasar.

Uma configuração que você mudar depois no PPSSPP é mantida.

**Medição** (*God of War: Chains of Olympus*, na TV, MangoHud, 68 s por configuração):

| Configuração | FPS mediano | Quadros | p99 do tempo de quadro |
|---|---|---|---|
| anterior (2×, AF 4×) | 48 | 3286 | 23,4 ms |
| ajustada | **60** | 4044 | 19,6 ms |
| ajustada + GPU fixa no máximo | 60 | 4053 | 19,5 ms |
| anterior + GPU fixa no máximo | 48 | 3306 | 23,1 ms |

Fixar a GPU em 950 MHz durante o jogo (governador `performance`) **não
mudou nada**: o `simple_ondemand` já sobe sozinho. Essa parte foi testada e
retirada.

**Transmissão.** Com "Compartilhar este console" ativo, o Sunshine codifica o
vídeo na CPU (cerca de 2,5 núcleos) e disputa com o emulador.

## Tela de boot (Plymouth)

**Problema.** O U-Boot da Forlinx (primeiro estágio, que não pode ser
trocado) sempre liga o HDMI para o logo da Rockchip e deixa o VOP lendo essa
memória. O Linux reaproveita a memória, e a TV mostrava lixo colorido até o
driver de vídeo assumir, aos ~5 s. Depois disso, a tela ficava preta até o
launcher aparecer.

**O que foi feito.**

1. **Driver de vídeo mais cedo.** O `rockchipdrm` foi para o
   `modules-load.d` do `bigforlinx-ok3576c-dkms`. O VOP é zerado aos **3,1 s**
   (antes, 5,2 s) e o vídeo sobe aos 4,4 s.
2. **Já em 1080p.** O kernel não lê o EDID desta placa. Antes, o HDMI subia em
   1024×768 e trocava para 1080p aos 5,3 s, e a TV ressincronizava. Agora, quando
   uma tela é encontrada sem EDID legível, o `bigforlinx-edid-fallback` grava o
   EDID substituto também em `/usr/lib/firmware/edid/bigforlinx-fallback.bin`.
   Uma tela que informa o próprio EDID nunca gera esse arquivo; para voltar a
   ler o DDC, basta apagá-lo. O `boot.conf` passa
   `drm.edid_firmware=HDMI-A-1:edid/bigforlinx-fallback.bin`. O vídeo nasce em
   1080p, e os avisos "HDMI Sink doesn't support RGB" sumiram.
3. **Plymouth com o tema `bigforlinx`**
   (`rootfs/overlay/usr/share/plymouth/themes/bigforlinx`; imagens geradas por
   `tools/make-plymouth-theme.py`):
   - logo com brilho ciano;
   - barra de progresso que só avança;
   - arco girando e o texto "Iniciando o Big ForlinxOS";
   - no desligamento, "Desligando…" ou "Reiniciando…".

   Linha de comando: `quiet splash plymouth.ignore-serial-consoles logo.nologo
   vt.global_cursor_default=0`. O console serial continua com as mensagens.
4. **Sem tela preta antes do launcher.**
   - O `plymouth-quit` usa `--retain-splash`: o último quadro fica na tela até
     o cage assumir.
   - O launcher mostra o mesmo desenho (`qml/BootSplash.qml`, com as imagens
     do tema), criado por `splash.early()` antes dos imports do launcher. O
     arco e o brilho da barra são *Animators* (thread de renderização), então
     continuam se mexendo enquanto o Python carrega a janela principal.
   - O `gaming.log` registra `[boot] splash on screen` e `[boot] launcher on screen`.

**Linha do tempo medida** (segundos desde o início do kernel):

| Momento | Antes | Agora |
|---|---|---|
| VOP zerado (fim do lixo do U-Boot) | 5,2 | **3,1** |
| Primeira imagem do Linux | 5,3 (console, 1024×768) | **4,4** (splash, 1080p) |
| Splash do Plymouth animado | — | 4,4 → 5,4 |
| Último quadro do Plymouth retido | — | 5,4 → 7,9 |
| Tela preta (cage → Qt) | ~6 s | **1,6 s** |
| Splash do launcher | — | 9,5 → 12,3 |
| Launcher | 12,9 | 12,3 |

**O que ainda não dá para resolver sem tocar no U-Boot.** O lixo entre o logo
da Rockchip e os 3,1 s vem da memória do logo sendo reutilizada, talvez já pelo
U-Boot mainline do segundo estágio, que se realoca para o topo da RAM. Para
eliminá-lo, seria preciso regravar a partição `boot` com:

- um U-Boot que preserve essa região;
- ou o logo do Big ForlinxOS no lugar do da Rockchip.

Isso só com autorização explícita, porque um erro ali exige recuperação por
MaskROM.

## Outras correções

**`bigforlinx-rtc-sync.path`.** O `PathExists=` disparava o serviço de novo a
cada término (5 vezes em 1 s), e o limite de partidas do systemd deixava os
dois em **falha a cada boot**. Agora é `PathChanged=`: o serviço roda uma vez
quando o NTP sincroniza, e o timer cobre o resto.
