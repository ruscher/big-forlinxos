# 30 — Progresso

Registro do que foi **realmente** feito, testado e medido. Atualizado a cada
etapa.

## 28–29/11/2026 — Sessão 1

### Concluído e verificado

| Item | Evidência |
|---|---|
| Acesso SSH por chave dedicada (sem reutilizar a senha) | chave `bigforlinx_ed25519` instalada; a senha não aparece em nenhum arquivo |
| Backup completo da eMMC (31 GB) + boot0/boot1 + DTB em uso + dmesg | SHA-256 calculado na placa = no PC; rootfs legível dentro da imagem ([02](02-BACKUP-RECOVERY.md)) |
| Análise de U-Boot, partições, FIT e vendor storage | [04](04-KERNEL-DEVICE-TREE.md) |
| Inventário dos pacotes do Arch Linux ARM (aarch64) | todos os pacotes dos perfis existem; nomes de cores e binários conferidos na base de arquivos (`moonlight`, `duckstation_libretro.so`…) |
| Avaliação do kernel mainline 7.3 para o RK3576 | módulos e compatibles conferidos no pacote `linux-aarch64` ([04](04-KERNEL-DEVICE-TREE.md)) |
| DTS mainline da OK3576-C | compila; build autocontido e reproduzível |
| Pipeline de rootfs (`build/mkrootfs.sh`, perfis, overlay) | **executado de ponta a ponta na placa em 29/11** (imagem de produção, perfis base + hw-rk3576 + gaming): ver seção "Build completo da imagem" |
| Seletor de boot com trial/fallback + `bigforlinx-boot` + hooks do pacman | escrito; validação no hardware pendente |
| Pendrive de resgate (diagnóstico + restauração da GPT) | gerado e conferido (aritmética dos LBAs revisada; um erro de hex foi achado e corrigido antes do uso) |
| Big ForlinxOS Home (launcher) | roda no PC; todas as telas renderizadas em Xvfb a 800×480, 1280×720 e 1920×1080, nos 5 temas; navegação por teclas testada; pt_BR completo (130 strings) |
| Identidade visual (logo, wallpaper, ícones, sons) | arte original em `branding/` e `launcher/` |

### Bugs encontrados e corrigidos nesta sessão

1. O foco do controle se perdia quando a biblioteca terminava de carregar, porque
   o modelo dos cartões era recriado. Agora o modelo é estático.
2. Os sinais `left`/`right` do `ListRow` colidiam com as âncoras do `Item` e
   impediam as páginas Remote Play e Configurações de abrir.
3. O chip de controle aparecia sem controle conectado: `names` não era uma
   Property Qt.
4. A ordenação de plataformas era instável e o GBA aparecia antes do SNES.
5. A saudação "Bom dia" aparecia de madrugada.
6. Havia erros de destruição ao sair, porque o engine QML morria depois dos
   objetos que referencia.
7. O nome do core DuckStation e o binário do Moonlight estavam errados. Os
   certos foram conferidos no repositório.
8. O LBA da GPT de backup no script de resgate estava errado (0x39d07df em vez
   de 0x39cffdf). Foi corrigido **antes** do uso.
9. O tipo de núcleo (A72/A53) agora vem do MIDR, não da `cpu_capacity`.


## 29/11/2026 — Big ForlinxOS iniciando no hardware

![Tela real da placa (HDMI, capturada com grim)](img/placa-hdmi-real.png)

### Cadeia de boot validada
`U-Boot Forlinx (trava anticópia OK) → U-Boot mainline 2026.10 (segundo estágio, FIT "kernel")
→ extlinux.conf no Arch → Linux 7.3.6 → systemd → greetd → cage → Big ForlinxOS Home`

### Medições reais (OK3576-C, 29/11/2026)

| Indicador | Resultado | Meta |
|---|---|---|
| Kernel + userspace (`systemd-analyze`) | 1,2 s + 5,0 s = **6,2 s** | — |
| Mesmo, sem o logo do U-Boot de fábrica (`VENDOR_LOGO=no`) | 1,4 s + 6,0 s = **7,5 s**, sem avisos de IOMMU | — |
| `reboot` → SSH respondendo (cadeia completa) | **28 s** | ≤ 15 s até a UI (otimizar U-Boot/EDID) |
| RAM usada, sem interface gráfica | **223 MiB** | — |
| RAM usada, modo Gaming ocioso | **407 MiB** (launcher PSS 163 MiB, cage 47 MiB) | 150–250 MiB: **não atingida** |
| Mesmo, após otimizações (1080p) | ~325 MiB em uso real (anon 143 + shmem/GPU 98 + kernel ~85); launcher PSS 160 MiB, sem o xdg-desktop-portal (−17 MiB); **1,4 GiB livre para jogos** | meta revista: veja a análise abaixo |
| Renderização da interface | **Panfrost (GPU)**, confirmado via fdinfo `drm-driver: panfrost` | GPU |
| Unidades systemd com falha | **0** | 0 |
| Rede | end1 1 Gbit/s DHCP | — |

### Auditoria de avisos e erros (29/11, boot de teste do DTB)

Corrigidos:

| Aviso | Causa | Correção |
|---|---|---|
| Apps em locale "C" (Qt avisava) | o greetd não usa shell de login, e o `/etc/locale.conf` não era lido | `bigforlinx-session` carrega o locale |
| Teclado gráfico sem layout (cairia em inglês) | faltava o `00-keyboard.conf`; o cage não recebia o layout | overlay com `br`/`abnt2` + `XKB_DEFAULT_*` no cage |
| RTKit ausente (PipeWire sem tempo real) | pacote fora do perfil | `rtkit` no `hw-rk3576` |
| UPower ausente (consultas do WirePlumber) | pacote fora do perfil | `upower` no `hw-rk3576` |
| BlueZ indisponível | serviço desativado | `bluetooth` habilitado (sobe sozinho com um dongle USB) |
| xdg-desktop-portal-gtk em loop | o D-Bus não sabia qual era o display | `dbus-update-activation-environment` nas duas sessões |
| zram: "zstd not recognised" | o kernel só oferece `lzo-rle`/`lzo` | `lzo-rle` |
| Ethernet: `rx_delay`, `phy-supply`; PCAL6524 sem `vcc` | propriedades ausentes no DTS (também no de fábrica) | declaradas, com o mesmo comportamento |
| Confirmar um DTB novo recopiava kernel e módulos (17 s, 943 MiB) | o snapshot tratava DTB e kernel juntos | só o DTB é atualizado (224 ms) |

Restantes, sem ação possível do nosso lado (documentados):

- **HDMI i2c / "doesn't support RGB" no boot**: leitura de EDID pelo DDC (pendência conhecida). O EDID substituto entra logo depois.
- **rockchip-pm-domain "Failed to create device link"**: mensagem do kernel upstream para o RK3576, inofensiva.
- **usb "device descriptor read/64, error -32"**: o controle Xbox recusa a primeira leitura e enumera na segunda (comportamento do firmware do controle).
- **rkvdec "Long and short term RPS not set"**, **sai "TX FIFO Underrun"**, **pl330 "usage count underflow"**: mensagens dos drivers upstream no início e no fim de streams. Decodificação e áudio funcionam.
- **sdhci "Can't reduce the clock below 52MHz"**, **"forbid DMA for kernel console"**, **módulo fora da árvore**: informativos.
- **dbus-broker "Service file ... not named after the D-Bus name"** (dunst, thunar, tumbler): empacotamento upstream.

### Build completo da imagem (29/11)

Rodado na própria placa, numa imagem ext4 em arquivo, **sem `--dev`** (produção):
`build/build-packages.sh` + `sudo build/mkrootfs.sh -t /mnt/bfroot -p "base hw-rk3576 gaming" -r repo/aarch64`.

Resultado: 489 pacotes, 4,1 GiB. Com o perfil `desktop`: 591 pacotes, 4,43 GiB
instalados (não coube no arquivo de teste de 5 GB; na eMMC sobra espaço). A
imagem foi inspecionada item a item:
- flag de primeiro uso presente; senhas de `big` e root bloqueadas;
- sudoers `440 root`, sem a regra de desenvolvimento; `visudo -c` OK;
- os 4 pacotes `bigforlinx-*` instalados do repositório local;
- os 3 módulos DKMS compilados dentro da imagem;
- softdep do VOP; DTB pertencente ao pacote;
- serviços habilitados; `graphical.target`; locale pt_BR; teclado ABNT2;
- zram `lzo-rle`; nenhuma chave SSH sem `-k`.

Bugs que só apareceram rodando o build de verdade (todos corrigidos):
1. **`--overwrite` não resolve dois pacotes da mesma transação** (`libretro-core-info` × `libretro-pcsx-rearmed`): o segundo vai numa transação própria, dentro da imagem.
2. `--hookdir` apontava para um diretório inexistente: a segunda transação agora roda com `arch-chroot`.
3. O `arch-chroot` monta um tmpfs novo em `/tmp`: a configuração temporária vai em `/var/tmp`.
4. `gpg-agent` órfão do `pacstrap -K` prendia a imagem após uma falha: `mkrootfs` o encerra ao sair.
5. **Grave:** o `bigforlinx-boot` calculava o setor do estado de boot dentro da imagem (dispositivo loop, sem início de partição) e gravava `bf_state_lba=0x2b0d78`, um setor de **outra partição da eMMC**, que o U-Boot **escreve** numa atualização de kernel. Agora o setor só é calculado numa partição eMMC real. Sem isso, não existe `bootstate.env`, e o U-Boot não grava nada até o primeiro boot no aparelho, quando o serviço de confirmação o recalcula. Verificado: mesmo valor de antes na placa (`0x319a080`) e arquivo removido na imagem.
6. O `[aur]` padrão do Arch Linux ARM gerava avisos sem banco de dados: desativado na imagem.

Requisito para o futuro instalador: o `ROOT=PARTUUID=...` de
`/etc/bigforlinx/boot.conf` é o desta placa. O instalador precisa gravar o
PARTUUID da partição de destino (e rodar `bigforlinx-boot extlinux`).

### Cartão SD (slot TF) não responde: hardware (29/11)

O cartão é detectado na inserção, mas nunca responde a comandos (CMD8/CMD55 →
`-110`). Testado:

| Configuração / ambiente | Resultado |
|---|---|
| Linux, regulador GPIO ativo em alto + `cd-gpios` (modelo EVB1) | detecta, não responde |
| Linux, `PWREN`/`CDETECT` nativos do controlador (modelo do BSP) | idem |
| Linux, regulador ativo em baixo | idem |
| U-Boot mainline 2026.10 (`mmc dev 1`) | `Card did not respond to voltage select! -110` |
| **SPL de fábrica da Forlinx** (tenta o SD a cada boot) | `Card did not respond to voltage select!` `-95` |

Pinos, *pull*, *drive strength* e tensão de I/O (`vccio_sd_s0` = 3,3 V) são
idênticos aos de fábrica. Como **o próprio bootloader de fábrica também não lê
o cartão**, a causa é o cartão ou o slot físico, não software. Isso também
explica a falha do cartão como mídia de resgate no início do projeto. O DTS
ficou como antes.

Alternativas: pendrive USB (montado e importado do mesmo jeito) ou cópia
pela rede.

### Biblioteca de jogos: importação automática (29/11)

`bigforlinx-import-games` + montagem automática de SD/USB: ver
[26](26-JOGOS-BIBLIOTECA.md). Testado na placa com um cartão FAT simulado:
- inserção → montagem → importação por atalhos → o launcher passa de 0 para 4
  jogos sozinho;
- remoção → 0 jogos;
- reinserção → 4 jogos.

Bugs encontrados e corrigidos no teste:
- cartuchos zipados não apareciam na biblioteca;
- `.m3u` de Saturn/Sega CD seriam classificados como PS1;
- o relatório da importação saía do log do serviço (sessão PAM do `runuser`);
- a reinserção não atualizava o launcher.

### Memória do modo Gaming: análise

- O sistema base (systemd, NetworkManager, sshd, journald, PipeWire) mais o
  Qt/Mesa já ocupam perto de 250 MiB. A meta original de 150–250 MiB para o
  sistema inteiro não é realista com um launcher em Python + Qt Quick.
- Aplicado:
  - o brilho dos cards (blur) e a colorização dos ícones só são criados
    quando usados;
  - `MALLOC_ARENA_MAX=2` e sem o xdg-desktop-portal, apenas no processo do
    launcher (os jogos mantêm o padrão).
- Próximo salto possível: reescrever o launcher em C++/QML (−30 a 40 MiB).
  Por ora não vale o custo: sobra 1,4 GiB para os emuladores.

### Bugs encontrados no hardware e corrigidos
1. O FIT tinha os dados desalinhados de 512 bytes, e o U-Boot lia o resource deslocado. Correção: `tools/mkfit.py`.
2. O U-Boot da Forlinx entrega ao kernel o DTB do resource e verifica o SHA-1 de cada entrada RSCE. Isso exigiu `tools/rkresource.py` e levou à decisão de encadear um U-Boot mainline.
3. O I2C7 estava no grupo de pinos errado (M0) e tirava os pinos da eMMC. Correção: M1 + `tools/check-pinconflicts.py` no build.
4. Faltavam as regiões reservadas de TF-A/OP-TEE no DTB.
5. O rootfs não confiava nas chaves do Arch Linux ARM, e toda atualização falhava.
6. O `umask 077` do sistema de fábrica foi herdado pelo build. Arquivos de sistema e o banco do pacman ficaram restritos ao root; `/etc/resolv.conf` em 600 quebrava o NTP. Os scripts agora fixam `umask 022`, e a placa foi reparada.
7. Conflito de arquivos upstream (`libretro-core-info` × `libretro-pcsx-rearmed`): resolvido com `--overwrite` explícito.
8. Compilar com `-j8` (8 núcleos, 2 GB) esgotou a memória. A placa ficou travada por cerca de 13 minutos até um reset forçado, e o reset deixou arquivos `.o` vazios no diretório de build. Correção: `makepkg` usa 1 job a cada ~600 MB de RAM (3 na OK3576-C), e o `systemd-oomd` mata o processo culpado quando o swap zram ou a memória da sessão se esgota, sem derrubar o sistema.
9. O logo do U-Boot da Forlinx deixava o VOP ativo, e o kernel registrava *timeouts* de IOMMU e *flip_done*. Com `VENDOR_LOGO=no`, esses avisos sumiram e o boot ficou mais rápido.

### Pendências abertas (próximas)
- EDID do HDMI não é lido pelo kernel mainline (o U-Boot de fábrica lê). Contornado com EDID substituto em 1080p. Falta a correção do DDC.
- Memória do launcher (meta 150–250 MiB).
- ~~Tempestade de interrupções `POST_BUF_EMPTY`~~ **resolvida**: era o VOP deixado ligado pelo U-Boot de fábrica. Ver [06](06-GPU-VPU-NPU.md). Histórico da investigação:
- **(histórico) Tempestade de interrupções `POST_BUF_EMPTY` no VOP (vp0):** cerca de 92 mil interrupções/s, ou ~40 % de um núcleo, enquanto a saída HDMI está ligada.
  - Testado: o mesmo com e sem a interface, em 640×480 e 1024×768, com plano Cluster ou Esmart. O AXI do VOP está em 702 MHz, o que descarta falta de banda.
  - É um defeito do VOP2 mainline: ao limpar o bit, ele volta a disparar enquanto a porta de vídeo está em *underflow*.
  - Correção upstream em andamento ([OpenWrt PR #26622](https://github.com/openwrt/openwrt/pull/26622), "drm/rockchip: vop2: Report POST_BUF_EMPTY once per configuration"). Quando entrar no kernel do Arch, resolve; se demorar, a opção é um kernel próprio com o patch.
  - O *underflow* contínuo também pode vir do EDID não lido. A testar com outro monitor ou cabo.
- Perfil desktop, Remote Play com decodificação por hardware, benchmarks.

### Incidente de boot: resolvido (29/11, 05:05)

A placa voltou ao estado de fábrica, verificado por SHA-256. A causa (trava
anticópia da Forlinx dependente das partições `boot`/`recovery`), o
procedimento e as novas regras estão em
[02-BACKUP-RECOVERY](02-BACKUP-RECOVERY.md).

Novos recursos:
- console serial (`tools/uconsole.py`);
- atalho para MaskROM (`tools/send-hotkey.py`);
- restauração da GPT por MaskROM (`recovery/maskrom-restore-gpt.sh`).

### Bloqueado (histórico)

| Item | Motivo | Ação necessária |
|---|---|---|
| Toda validação no hardware | o primeiro teste do caminho de boot (kernel BSP via `boot.scr`) não iniciou; o U-Boot caiu no PXE | **usuário:** pendrive de resgate (2 min). Ver [02](02-BACKUP-RECOVERY.md) |
| Cartão SD 64 GB | o slot indica "presente", mas o cartão não responde nem a 187 kHz (kernel BSP). O DT mainline usa regulador por GPIO como a EVB1; retestar | conferir o encaixe do cartão |
| Compilar o `rkdeveloptool` | ação negada pelo modo automático | opcional: o pendrive dispensa |

### Próximos passos (em ordem)

1. Ler `bf-env.txt` do pendrive e corrigir o caminho de boot.
2. Validar o boot via `boot.scr` com o kernel BSP. Só depois ativar o trial com
   o mainline.
3. Bootstrap do Arch na placa (`/opt/alarm`) → `mkrootfs.sh` na partição
   userdata.
4. Boot mainline em modo trial → rede, GPU, VPU → benchmarks antes/depois.
5. Sessão Gaming no hardware: cage + launcher + controles reais.

## 29/11/2026 — SSD de jogos do usuário: análise e correções

Teste com os jogos reais de um SSD (exFAT, USB 3), cada jogo aberto na placa
pelo mesmo comando do launcher, com captura de tela conferida.

| Problema | Causa | Correção |
|---|---|---|
| A lista de jogos não acompanhava o console selecionado | `Connections` atribuía `currentGames`, quebrando o binding na primeira mudança da biblioteca (varredura, favorito, volta de um jogo) | binding que relê `home.gameCount` (reproduzido em Xvfb: favoritar e navegar) |
| Dreamcast e PS2 não iniciavam | o RetroArch do ALARM é GLES; o Flycast e o Play! do ALARM pedem OpenGL de desktop (o Play! derrubava o RetroArch com SIGSEGV) | pacote `bigforlinx-libretro-gles` (mesmos commits, `USE_GLES=ON`) |
| Jogos de DS que pedem toque não andavam com controle | o melonDS usa o mouse por padrão | o launcher acrescenta `melonds_touch_mode = "Joystick"` (analógico direito + R3) sem sobrescrever a escolha do usuário |
| `.7z` de Dreamcast viravam "jogos de MAME" | `.7z` só tinha o MAME como dono | arquivo compactado na pasta de um console de disco: motivo `packed` |
| Disco de PS2 em CD (cue/bin) identificado como PS1 | supunha-se que todo PS2 é DVD | lê o `SYSTEM.CNF` (`BOOT2`) também em imagens raw; `.cue` aceito no PS2 |
| ISO incompleto (56 de 506 MB) entrava na biblioteca e travava no "LOADING" | só se conferia o tamanho múltiplo de 2048 | compara com o tamanho declarado no ISO9660 (motivo `truncated`) |
| PS3 e Xbox: centenas de "não identificados" | sem detecção | ISO de PS3 (`PS3VOLUME`/`PS3_GAME`), pastas com `default.xbe`/`default.xex`/`PS3_GAME`, ISOs XDVDFS: um aviso por jogo, com o título real (certificado XBE, `PARAM.SFO`) |
| Reorganizar as pastas do SSD tirava os jogos da biblioteca | o link antigo, já quebrado, contava como "nome já usado" e depois era apagado | link quebrado é substituído |
| `Streets of Rage 2 (USA).md` sumia | `.md` estava na lista de "nunca é jogo" (Markdown) | aceito na pasta do console ou com o cabeçalho `SEGA` |
| 26 frases sem tradução | trabalho anterior sem pt-BR | traduzidas; `tools/i18n.py --check` passa |

Resultado no SSD: 14 jogos na biblioteca, organizados em `Jogos/<console>/`.
Shenmue foi convertido de 3 × `.7z` (cue/bin) para 3 CHDs verificados
(3,6 → 1,2 GB) com `.m3u`. Sistemas sem emulador viável nesta placa (PS3,
Xbox, Switch) ficaram em `Outros sistemas (não rodam na placa)/`, fora da busca.

## 01/12/2026 (noite) — 0.3.2: o controle virtual sai junto com o aparelho

| Entrega | Evidência |
|---|---|
| O Sunshine guarda o app "Desktop" e o controle virtual de quem sai sem encerrar (`input::terminate_gamepads` só roda sem app aberto). Controles "fantasma" se acumulavam (2 às 16:53) e disputavam o jogador 1. O launcher agora vê "app aberto e nenhuma sessão" (`serverinfo` → `currentgame`; porta UDP de controle 47999 fechada) e, após 20 s, encerra o app pela API: controle removido, TV volta à resolução, Sunshine livre | na placa: os 2 controles sobrando sumiram; transmissão do PC por 34 s não foi interrompida; Moonlight morto à força → app encerrado 23 s depois (`[share] a device left…`, "Executing Undo Cmd"); `tests/test_share.py` |

## 01/12/2026 (tarde) — 0.3.1: acesso remoto e controles

| Entrega | Evidência |
|---|---|
| `ruscher.dpdns.org` parou de responder após reinícios: o compartilhamento estava gravado como desligado enquanto o Sunshine rodava. O launcher agora grava como ligado todo compartilhamento que encontra rodando | `tests/test_share.py`; após o reinício forçado das 14:52 o Sunshine voltou sozinho em ~15 s |
| Pareamento de um amigo pela internet: "Falha ao se conectar" logo após o PIN. Causa do lado do cliente: uma "bigforlinx" antiga salva no Moonlight dele (certificado velho → HTTPS recusado → tratado como offline, sem pedir o PIN). Excluir o PC no Moonlight e parear de novo resolveu | log detalhado do Sunshine; pareamento conferido com um cliente de pareamento próprio pelo domínio |
| Controle mapeado em *Controles* virava jogador 3: o RetroArch dava uma porta ao controle original capturado pelo `bigforlinx-padmap`. Regra udev `75-bigforlinx-padmap` + `padmap-hidden` (pacote `bigforlinx-home`) tiram `ID_INPUT_JOYSTICK` dele | na placa: o controle original some da lista de joysticks, o virtual e o do Sunshine continuam; Zikway virou jogador 2 no Streets of Rage 2; `tests/test_padmap.py` |
| Ponteiro do mouse parado no meio do jogo (RetroArch carrega sempre o tema "default"): emuladores recebem `XCURSOR_PATH=/usr/share/bigforlinx/cursors-hidden`, onde "default" é o tema invisível; navegador, jogos Linux e Moonlight seguem com ponteiro | captura da TV com o ponteiro sobre o Final Fight 2; na placa o "default" desse caminho carrega o cursor 1×1 transparente; `tests/test_launcher.py` |
| Mapeamento salvo/apagado com o controle plugado e vários usuários (revisão do CodeRabbit) | `padmap-hidden` usa só o usuário ativo do seat (`sd_seat_get_active`); `bigforlinx-padmap-udev.path` reaplica a regra só nos controles cujo estado mudou (o RetroArch trata "change" como desplugar e plugar) |
| Controle do jogador remoto "virava mouse": opção *Usar o controle para mover o mouse* do Moonlight (segurar START ~1 s), ligada por padrão no Big Remote Play | só pacotes de mouse chegavam à placa; com o modo controle o Top Gear respondeu |
| Dois reinícios forçados pelo watchdog (14:52 e 14:58) | o segundo registrou dezenas de `mmc0: running CQE recovery` (eMMC) durante leitura pesada; correção (desligar o CQE do eMMC) pendente de autorização |

## 01/12/2026 — 0.3.0: Loja, Navegador, controle como mouse, boot com splash, PS1/PSP fluidos

| Entrega | Evidência |
|---|---|
| Loja (catálogo AppStream "Game", instalação pelo pacman com downloads num dispositivo), Jogos › Linux | Campo Minado baixado no SSD exFAT e listado sozinho; recusas e regra do PolicyKit conferidas com `pkcheck`; [27](27-LOJA-NAVEGADOR-CONTROLE.md) |
| Navegador (Firefox), controle como mouse/teclado (`bigforlinx-padmouse`), teclado virtual com acentos | `tests/test_browser_padmouse.py`; uso real pela TV ainda a conferir |
| Controles virtuais (ativo/inativo, data, apagar, apagar todos e religar) | `tests/test_virtualpads.py` |
| Apagar jogo, PC por endereço IPv4/IPv6 + porta, ponteiro com *fade*, saída do jogo direto para Jogos | testes; [27](27-LOJA-NAVEGADOR-CONTROLE.md) |
| *Rescanear biblioteca* procura também nos dispositivos conectados | Shadow of the Colossus apareceu; `tests/test_rescan_devices.py` |
| PS1: `bigforlinx-libretro-pcsx` (PCSX-ReARMed atual) | Driver: 936 × 104 quadros/s sem limite; o núcleo antigo recusava o `.cue` e caía; [28](28-BOOT-E-DESEMPENHO.md) |
| PSP: ajuste único do PPSSPP para a Mali-G52 | God of War CoO: 48 → 60 FPS (MangoHud); GPU fixa no máximo não mudou nada e foi descartada |
| Tela de boot: Plymouth (tema `bigforlinx`), driver de vídeo cedo, EDID por firmware (1080p desde o início), splash continuado pelo launcher | vídeo zerado aos 3,1 s (era 5,2 s); tela preta antes do launcher 1,6 s (era ~6 s); [28](28-BOOT-E-DESEMPENHO.md) |
| `bigforlinx-rtc-sync.path` falhava em todo boot (`PathExists` em laço) | `PathChanged`; 0 unidades com falha |

## 30/11/2026 — 0.2.0: interface nova, controles universais, estabilidade

| Entrega | Evidência |
|---|---|
| Cards expansíveis na linguagem do papel de parede (shader único, reflexo na borda), ícones Phosphor | capturas na placa (`docs/img/home-pt_BR.jpg`) |
| Capas automáticas (libretro-thumbnails), também em "Continue jogando" | 32 capas baixadas na placa; `tests/test_covers.py` |
| *Configurações › Controles*: teste ao vivo, assistente de 21 etapas, Xbox 360 virtual para todos os emuladores (`bigforlinx-padmap`) | ponta a ponta com controles sintéticos na placa; `tests/test_padmap.py` |
| Controle de quem joga por streaming: perfil próprio do Sunshine (15 botões) e jogador 1 = quem abriu o jogo | log do RetroArch: "Remote player (Xbox 360 layout) conectado na porta 1" |
| Controles USB genéricos (`BTN_TRIGGER…`) navegam e aparecem em Controles | "Controle conectado: USB Gamepad" na placa |
| Sair do jogo volta ao sistema (RetroArch e PPSSPP) | `quit_on_close_content`, `PauseMenuExitsEmulator` |
| Compartilhamento lembrado após reiniciar | voltou sozinho após reinício da placa |
| `vm.min_free_kbytes` 64 MiB e UAS desligado para o SSD RTL9210 (`usb-storage.quirks=0bda:9210:u`) após 3 travamentos com reinício pelo watchdog | SSD em `usb-storage` após reiniciar; exFAT limpo; prova pendente: T42 do [planejamento](PLANEJAMENTO-ESTRATEGICO.md) |
| PS2 medido: Black a 8,4 FPS no Play! (1 núcleo a 98 %) | [25](25-COMPATIBILITY-MATRIX.md); ARMSX2 a testar (T43) |
| TV por Wi-Fi: rádio mudo ~260 ms a cada ~500 ms | `ping -D -i 0.01`; recomendação: cabo |
| Pacote `bigforlinx-home` 0.2.0 e PKGBUILD do MangoHud | build do MangoHud pendente (T44) |

### 30/11/2026 (tarde) — Rede e Wi-Fi, pacotes na CI, Wi-Fi onboard investigado

| Entrega | Evidência |
|---|---|
| *Configurações › Rede e Wi-Fi*: redes por perto (sinal, segurança, banda, canal), conexão com senha (sem a senha na linha de comando), WPA2, WPA3, aberta, oculta, corporativa (PEAP/TTLS, não testada sem RADIUS); redes salvas; país do Wi-Fi; por conexão (Wi-Fi ou cabo): conectar sozinho, DHCP ou IP fixo, máscara, gateway, DNS, IPv6, MTU, MAC privado | backend validado na placa contra pontos de acesso reais (`mac80211_hwsim` + `hostapd`): 13/13 + rede oculta; conexão pela tela com o teclado virtual; `tests/test_network.py` |
| Fila de tarefas de rede (uma ação nunca é descartada durante uma varredura) e `StableListView` (o foco não pula para a 1ª linha quando a lista se atualiza) | bugs encontrados no teste pela tela: um pedido de conexão perdido e um Enter que desligou o Wi-Fi |
| `wireless-regdb` + `iw` no perfil base | sem eles o rádio fica no domínio mundial e não vê redes de 5 GHz |
| Pacotes na CI ARM64 (`packages.yml`) | 4 min; MangoHud 0.8.4 instalado na placa e conferido num jogo |
| Wi-Fi onboard (AW-CM358SM, 88W8987) | SDIO habilitado; módulo não responde: [hardware](hardware/OK3576-C.md), T52 |
