# 25 — Matriz de compatibilidade de emuladores

Os emuladores abaixo **existem como pacote aarch64 no Arch Linux ARM**
(conferido na base de arquivos do repositório em 28/11/2026). A coluna
"Esperado" é uma **estimativa** e **não** um resultado. Nenhum emulador foi
medido ainda neste hardware. A coluna "Medido" só será preenchida com
números reais: emulador, versão, jogo de teste (homebrew/domínio público),
resolução, FPS médio e mínimo, CPU, RAM e temperatura.

Legenda: Excelente · Jogável · Jogável com ajustes · Experimental · Desempenho
insuficiente · Incompatível · **Não testado**.

| Plataforma | Emulador(es) no repositório | Renderizador | Esperado no RK3576 | Medido |
|---|---|---|---|---|
| NES | Nestopia, Mesen (libretro) | — | Excelente | Não testado |
| SNES | Snes9x, bsnes, Mesen-S (libretro); snes9x-gtk | — | Excelente (bsnes: jogável) | Não testado |
| Game Boy / Color | Gambatte, SameBoy, mGBA | — | Excelente | Não testado |
| Game Boy Advance | mGBA | — | Excelente | Não testado |
| Mega Drive / SMS / Game Gear | Genesis Plus GX, PicoDrive, BlastEm | — | Excelente | Não testado |
| Sega CD / 32X | PicoDrive, Genesis Plus GX | — | Jogável | Não testado |
| PC Engine / CD | Beetle PCE Fast, Beetle PCE | — | Excelente | Não testado |
| Arcade / Neo Geo | MAME (libretro e standalone) | GLES | Jogável (varia por jogo) | Não testado |
| PlayStation | PCSX-ReARMed (dynarec ARM), DuckStation, Beetle PSX HW | GLES/Vulkan | Excelente (PCSX-ReARMed) | Não testado |
| Nintendo 64 | Mupen64Plus-Next, ParaLLEl N64 | GLES 3 | Jogável com ajustes | Não testado |
| Nintendo DS | melonDS, DeSmuME | — | Jogável | Não testado |
| PSP | PPSSPP (standalone) | GLES/Vulkan | Jogável com ajustes | Não testado |
| Dreamcast / Naomi | Flycast | GLES | Jogável com ajustes | Não testado |
| Sega Saturn | Yabause, Kronos | GLES | Experimental | Não testado |
| GameCube / Wii | Dolphin (libretro) | GLES 3/Vulkan | Experimental (jogos 2D/leves) | Não testado |
| PlayStation 2 | Play! (libretro) | GLES/Vulkan | Experimental / insuficiente | Não testado |
| ScummVM | ScummVM | — | Excelente | Não testado |
| MS-DOS | DOSBox 0.74 | — | Jogável | Não testado |
| Atari 2600 / ST | Stella, Hatari | — | Excelente | Não testado |
| Commodore 64 / Amiga | VICE, FS-UAE | — | Excelente / Jogável | Não testado |

## Ausentes no Arch Linux ARM (alternativa: Big Remote Play)

| Plataforma | Projeto | Situação |
|---|---|---|
| 3DS | Azahar / Citra | sem pacote aarch64; o Citra foi descontinuado. O Azahar exige compilação, e com 2 GB a experiência seria limitada |
| Wii U | Cemu | sem pacote aarch64; ARM64 experimental upstream. Use o **Remote Play** |
| PS3 | RPCS3 | ARM64 experimental upstream; inviável com 2 GB. Use o **Remote Play** |
| PS2 (standalone) | PCSX2 | sem ARM64 oficial; o Play! cobre parte |
| Dreamcast/Naomi standalone, DuckStation standalone, melonDS standalone | — | só pelos cores libretro (já cobrem o uso) |
| x86 (Box64/FEX) | Box64, FEX-Emu | sem pacote; opcional, a avaliar só com benchmark que justifique |

## Como o usuário vê isto

Na página **Jogos**, cada plataforma mostra:
- os emuladores **instalados de fato** (verificados em tempo de execução);
- o pacote a instalar, quando falta o emulador;
- "Experimental neste hardware", quando a matriz diz isso.
