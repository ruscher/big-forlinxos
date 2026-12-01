# 25 — Matriz de compatibilidade de emuladores

Os emuladores abaixo **existem como pacote aarch64 no Arch Linux ARM**
(conferido na base de arquivos do repositório em 28/11/2026). A coluna
"Esperado" é uma **estimativa** e **não** um resultado. Nenhum emulador foi
medido neste hardware até 29/11/2026. Desde então, "Inicia" quer dizer que o
jogo abriu pelo mesmo comando do launcher e chegou à tela do jogo (captura
conferida), sem medição de FPS. Números de desempenho só entram com emulador,
versão, jogo, resolução, FPS médio e mínimo, CPU, RAM e temperatura.

**RetroArch do Arch Linux ARM = OpenGL ES.** Ele recusa cores que pedem
OpenGL de desktop ("Requesting OpenGL context, but RetroArch is compiled
against OpenGLES"). O Flycast e o Play! do ALARM pedem, por isso o pacote
`bigforlinx-libretro-gles` os recompila para GLES 3 (mesmos commits). Os
outros cores 3D (Mupen64Plus-Next, ParaLLEl, Beetle PSX HW, DuckStation,
Dolphin, Kronos) ainda precisam ser conferidos com um jogo.

Legenda: Excelente · Jogável · Jogável com ajustes · Experimental · Desempenho
insuficiente · Incompatível · **Não testado**.

| Plataforma | Emulador(es) no repositório | Renderizador | Esperado no RK3576 | Medido |
|---|---|---|---|---|
| NES | Nestopia, Mesen (libretro) | — | Excelente | Não testado |
| SNES | Snes9x, bsnes, Mesen-S (libretro); snes9x-gtk | — | Excelente (bsnes: jogável) | Não testado |
| Game Boy / Color | Gambatte, SameBoy, mGBA | — | Excelente | Não testado |
| Game Boy Advance | mGBA | — | Excelente | **Inicia** (29/11): Doom, SSF2 Turbo Revival |
| Mega Drive / SMS / Game Gear | Genesis Plus GX, PicoDrive, BlastEm | — | Excelente | **Inicia** (29/11): Streets of Rage 2, Alex Kidd |
| Sega CD / 32X | PicoDrive, Genesis Plus GX | — | Jogável | Não testado |
| PC Engine / CD | Beetle PCE Fast, Beetle PCE | — | Excelente | Não testado |
| Arcade / Neo Geo | MAME (libretro e standalone) | GLES | Jogável (varia por jogo) | **Inicia** (29/11): Robocop, Robocop 2 (MAME 0.289) |
| PlayStation | PCSX-ReARMed (`bigforlinx-libretro-pcsx`, dynarec ARM64), DuckStation, Beetle PSX HW | GLES/Vulkan | Excelente (PCSX-ReARMed) | **Roda** (01/12): Driver (USA), sem tela e sem limite **936 FPS** de média em 5 min de jogo (o `libretro-pcsx-rearmed` do ALARM, de 2016: 104 FPS, recusa o `.cue` num caminho longo e caiu com falha de segmentação). BIOS emulada (HLE) quando não há `scph5501.bin` em `Jogos/bios` |
| Nintendo 64 | Mupen64Plus-Next, ParaLLEl N64 | GLES 3 | Jogável com ajustes | Não testado |
| Nintendo DS | melonDS, DeSmuME | — | Jogável | **Inicia** (29/11) com a FreeBIOS: Duke Nukem Critical Mass, TMNT. Toque pelo controle: analógico direito + R3 (`melonds_touch_mode = Joystick`, posto pelo launcher) |
| PSP | PPSSPP (standalone) | OpenGL (o Vulkan não abre na Mali-G52) | Jogável com ajustes | **Chega ao menu** (29/11): God of War Chains of Olympus e Ghost of Sparta, Dante's Inferno, Def Jam Fight for NY. **60 FPS** (01/12) no God of War CoO com o ajuste do launcher (resolução 1×, sem filtro anisotrópico); 48 FPS com 2× + AF 4× |
| Dreamcast / Naomi | Flycast (**bigforlinx-libretro-gles**) | GLES 3 | Jogável com ajustes | **Inicia** (29/11): Shenmue (3 discos em CHD + .m3u), sem BIOS (reios). O `libretro-flycast` do ALARM **não inicia**: pede OpenGL de desktop, e o RetroArch do ALARM é GLES |
| Sega Saturn | Yabause, Kronos | GLES | Experimental | Não testado |
| GameCube / Wii | Dolphin (libretro) | GLES 3/Vulkan | Experimental (jogos 2D/leves) | Não testado |
| PlayStation 2 | Play! (libretro, `bigforlinx-libretro-gles`) | GLES 3 | Experimental / insuficiente | **Desempenho insuficiente** (30/11): Black (USA), resolução 1x, **8,4 FPS** no logo de abertura; 1 núcleo A72 a 98 %, os outros 7 ociosos (o Play! não paraleliza o EE) |
| ScummVM | ScummVM | — | Excelente | Não testado |
| MS-DOS | DOSBox 0.74 | — | Jogável | Não testado |
| Atari 2600 / ST | Stella, Hatari | — | Excelente | Não testado |
| Commodore 64 / Amiga | VICE, FS-UAE | — | Excelente / Jogável | Não testado |

## Ausentes no Arch Linux ARM (alternativa: Big Remote Play)

| Plataforma | Projeto | Situação |
|---|---|---|
| 3DS | Azahar / Citra | sem pacote aarch64; o Citra foi descontinuado. O Azahar exige compilação, e com 2 GB a experiência seria limitada |
| Wii U | Cemu | sem pacote aarch64; ARM64 experimental upstream. Use o **Remote Play** |
| PS3 | RPCS3 | ARM64 experimental upstream; inviável com 2 GB e sem Vulkan na Mali-G52. Use o **Remote Play**. O importador reconhece ISOs e pastas de PS3 e avisa |
| Xbox / Xbox 360 | xemu / Xenia | sem build ARM64; o xemu exige OpenGL 4. O importador reconhece `default.xbe`/`.xex` e ISOs XDVDFS e avisa |
| Switch | — | nenhum emulador viável nesta GPU; `.nsp`/`.xci` são reconhecidos e avisados |
| PS2 (standalone) | **ARMSX2 2.9.7** (`packages/armsx2`, compilado do código na CI ARM64) | **instalado e abrindo** (30/11): a interface Big Picture roda em tela cheia no modo Jogo com Vulkan no PanVK (`PAN_I_WANT_A_BROKEN_VULKAN_DRIVER=1`); o launcher o oferece no PS2 quando há BIOS. **Comparação com o Play! pendente: precisa do BIOS do próprio usuário em `~/Jogos/bios`** (o projeto não distribui BIOS) |
| Dreamcast/Naomi standalone, DuckStation standalone, melonDS standalone | — | só pelos cores libretro (já cobrem o uso) |
| x86 (Box64/FEX) | Box64, FEX-Emu | sem pacote; opcional, a avaliar só com benchmark que justifique |

## Como o usuário vê isto

Na página **Jogos**, cada plataforma mostra:
- os emuladores **instalados de fato** (verificados em tempo de execução);
- o pacote a instalar, quando falta o emulador;
- "Experimental neste hardware", quando a matriz diz isso.
