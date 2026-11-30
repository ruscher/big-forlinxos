# 00 — Plano mestre do Big ForlinxOS

> **Small hardware. Big possibilities.** Arch Linux ARM especializado em
> streaming de jogos, emulação, multimídia e desktop leve para a Forlinx
> OK3576-C (Rockchip RK3576).

## Arquitetura escolhida

```mermaid
flowchart TB
  subgraph UX["Experiência"]
    H["Big ForlinxOS Home<br/>(PySide6/QML, controle, TV)"]
    D["Desktop<br/>(Window Maker / Xorg)"]
  end
  subgraph APPS["Aplicativos"]
    ML["Moonlight-qt<br/>(Remote Play)"]
    RA["RetroArch + cores<br/>PPSSPP, ScummVM…"]
    MPV["mpv (mídia)"]
  end
  subgraph SES["Sessão"]
    G["greetd → bigforlinx-session"]
    C["cage (kiosk Wayland)"]
  end
  subgraph OS["Arch Linux ARM aarch64"]
    P["pacman · systemd · PipeWire · NetworkManager · nftables · zram"]
    M["Mesa 26 Panfrost (GL 3.1/GLES 3.1)"]
    V["V4L2 stateless (rkvdec) · DRM/KMS (VOP2)"]
  end
  subgraph K["Linux mainline 7.3 (linux-aarch64)"]
    DT["DTB próprio OK3576-C"]
  end
  BOOT["U-Boot Rockchip de fábrica → BFBOOT (boot.scr) → trial/stable"]
  H --> ML & RA & MPV
  G --> C --> H
  G --> D
  APPS --> M & V
  OS --> K --> BOOT
```

### Decisões principais

| Decisão | Escolha | Por quê | Alternativa descartada |
|---|---|---|---|
| Base | Arch Linux ARM aarch64, construído por `pacstrap` a partir de perfis | Pacotes atuais (Mesa 26.3, Qt 6.12, Moonlight 6.2), rolling, sem alterações manuais | Buildroot de fábrica: não tem gerenciador de pacotes |
| Kernel | **Mainline 7.3** (`linux-aarch64`) + DTB próprio | Panfrost (OpenGL 3.1, GLES 3.1), rkvdec por V4L2 (H.264/HEVC), drivers de controle (xpad, hid-playstation, hid-nintendo), PSI, OverlayFS, cgroups/BPF, atualizações do próprio Arch | BSP 6.1.75: blob Mali só com GLES, sem kexec, sem drivers HID de controle, sem PSI. Fica como plano B para NPU (RKNN) |
| GPU | Mesa Panfrost | Pilha aberta e mantida. **Vulkan só experimental:** o PanVK recusa a Mali-G52 (Bifrost v7) por padrão e expõe Vulkan 1.3 com `PAN_I_WANT_A_BROKEN_VULKAN_DRIVER=1` (30/11; candidato para o ARMSX2, T43); o RetroArch do ALARM é GLES; os cores que pedem GL de desktop são recompilados para GLES (`bigforlinx-libretro-gles`) | libmali: preso ao kernel BSP, sem GL desktop |
| Vídeo | V4L2 stateless (rkvdec) + FFmpeg/mpv `hwdec` | Caminho upstream, zero-copy por DRM-PRIME | MPP/rkmpp: exige o kernel BSP |
| Sessão Gaming | greetd → cage → launcher | Um único app em tela cheia, sem desktop por trás, ~20 MB | gamescope: precisa de Vulkan 1.3 completo, arriscado na G52 |
| Sessão Desktop | Window Maker (Xorg + glamor) | É o mais leve, aproveita o Big WindowMaker | KDE Plasma: pesado demais para 2 GB como padrão |
| Boot | U-Boot de fábrica + distro boot + `boot.scr` com trial/fallback | Não reescreve o bootloader (sem risco de bricking) e dá rollback de kernel | Trocar o U-Boot: risco alto, sem ganho imediato |
| Atualizações | pacman + snapshot do kernel "known-good" + boot de teste único | Coerente com a base Arch; o kernel é a peça crítica | A/B de imagem: fica para o "modo appliance" (fase 2) |

## Estado real (ver [30-PROGRESS.md](30-PROGRESS.md))

Atualizado em 29/11/2026 (o índice de estados é o
[PLANEJAMENTO-ESTRATEGICO](PLANEJAMENTO-ESTRATEGICO.md)):
- **validado no hardware:** boot mainline (7,3 s), HDMI, Panfrost, VPU,
  Remote Play HEVC 1080p60, emulação de 8 consoles, launcher, recuperação por
  MaskROM;
- **ainda não validado:** o rollback automático de kernel (trial/fallback),
  o EDID pelo DDC, testes longos/térmicos e a maior parte dos cores 3D.

## Marcos

| Versão | Conteúdo | Critério de aceite |
|---|---|---|
| 0.1 Foundation | backup, recuperação, rootfs Arch, boot mainline, SSH, rede, pacman | boot repetível 20×, `pacman -Syu` sem quebrar, rollback de kernel testado |
| 0.2 Hardware Acceleration | Panfrost, rkvdec, áudio HDMI, benchmarks | glmark2 ≥ 800 (fábrica: 996 no blob), decode 1080p HEVC por hardware comprovado no `SystemPage`/`v4l2` |
| 0.3 Remote Gaming | Moonlight com hwdec, perfis, controles, latência | 1080p60 estável por 30 min, decode < 5 ms, sem frames perdidos acima de 0,5 % |
| 0.4 Retro Gaming | RetroArch, biblioteca, matriz de compatibilidade | matriz preenchida com medições reais |
| 0.5 Desktop | Window Maker, apps, central de configurações | RAM ociosa < 350 MiB |
| Beta / RC / 1.0 | instalador, atualizações, testes de 72 h | todos os critérios anteriores + 72 h sem falha + recuperação testada |

## Minha opinião profissional (as 15 perguntas)

1. **O que está esquecendo?** A recuperação física. Sem console serial nem
   cabo OTG ligado ao PC de desenvolvimento, cada erro de boot vira uma ida à
   bancada. Recomendo deixar ligados um adaptador USB-TTL na UART de debug
   (1 500 000 baud) e o cabo USB-C OTG. Isso multiplica a velocidade de
   desenvolvimento.
2. **Para onde não está olhando?** Para a alimentação e a térmica em carga
   contínua: emulação e streaming deixam a placa em 100 % por horas. Faltam um
   dissipador ou ventoinha e uma fonte com folga. Falta também a latência fim a
   fim do streaming (rede + decode + display), que importa mais que FPS.
3. **Recursos faltando:** suspensão/retomada rápida, Wake-on-LAN do PC host,
   CEC no HDMI (controlar pela TV), perfis por jogo sincronizados e backup de
   saves na rede.
4. **Arquitetura ideal:** a deste documento. Kernel e userspace upstream,
   launcher próprio leve, apps maduros (Moonlight, RetroArch, mpv) e nada
   reinventado onde há projeto melhor.
5. **Mais eficiente:** um único processo de UI que dorme durante o jogo (já
   implementado), zram em vez de swap em eMMC, e nenhum daemon de IA ou indexação
   rodando em segundo plano.
6. **Tecnologias que eu trocaria:** o blob Mali pelo Panfrost e o MPP pelo
   V4L2 upstream. Mais tarde, a camada Python do launcher por C++ se a medição
   mostrar que vale. O QML já roda acelerado.
7. **Reaproveitamento:** Big Remote Play (pareamento e rede privada), as
   configurações do Big WindowMaker, as regras de segurança do instalador do
   BigFoston e o RetroArch com cores do repositório Arch ARM.
8. **Otimizações que fazem diferença no RK3576:**
   - fixar os emuladores pesados nos núcleos A72 (cpu4–7);
   - governador `schedutil` com `uclamp` para o processo do jogo;
   - HEVC no streaming, porque o decode por hardware é mais eficiente que H.264;
   - zram zstd;
   - evitar composição extra (cage com scanout direto).
9. **Superar outras distros ARM de jogos:** juntar emulação local e streaming no
   mesmo lugar ("este jogo é pesado demais → jogue pelo PC"), com a
   expectativa de desempenho mostrada antes de instalar.
10. **Experiência inesquecível:** boot direto na TV em segundos, navegação 100 %
    por controle, nenhum terminal necessário e um aviso honesto quando algo não
    é possível.
11. **Maiores riscos técnicos:**
    - suporte mainline incompleto do RK3576 (sem NPU, encoder e CAN no 7.3);
    - o U-Boot de fábrica, que é antigo e fechado em comportamento;
    - 2 GB de RAM para navegador e emuladores de 6ª geração;
    - a térmica.
12. **Futuras placas Rockchip:** isolar tudo que é da placa em `board/<placa>/`
    (DTB, boot, perfil de pacotes). O resto já é genérico (RK3588/RK3566 usam
    a mesma pilha mainline).
13. **Reconhecimento internacional:** imagens reproduzíveis com SBOM, matriz de
    compatibilidade pública e medida, documentação em inglês e português, e
    contribuição upstream do DTS da OK3576-C para o kernel.
14. **Sustentável e fácil de manter:** zero patches de kernel próprios
    (DTB apenas), pacotes do Arch, tudo gerado por script e CI.
15. **Opcional por padrão:** desktop completo e navegador, NPU/Big AI Edge,
    Sunshine (modo host), Box64/FEX, Flatpak, Bluetooth (só sobe com
    adaptador presente) e serviços de compartilhamento de arquivos.
