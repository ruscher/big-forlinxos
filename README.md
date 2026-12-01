<p align="center"><img src="branding/logo.png" width="150" alt="Big ForlinxOS"></p>

<h1 align="center">Big ForlinxOS</h1>

<p align="center"><b>Small hardware. Big possibilities.</b><br>
Um console de TV aberto para a Forlinx OK3576-C (Rockchip RK3576), sobre Arch Linux ARM e Linux mainline:<br>
🎮 emulação · 📡 streaming de jogos · 🎬 mídia acelerada · 🖥️ desktop leve</p>

<p align="center">
  <a href="https://github.com/ruscher/big-forlinxos/actions/workflows/ci.yml"><img src="https://github.com/ruscher/big-forlinxos/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/vers%C3%A3o-0.3.2-22d3ee" alt="versão 0.3.2">
  <img src="https://img.shields.io/badge/estado-pr%C3%A9--alfa-f59e0b" alt="pré-alfa">
  <img src="https://img.shields.io/badge/placa-OK3576--C%20(RK3576)-a78bfa" alt="OK3576-C">
  <img src="https://img.shields.io/badge/Linux-7.3%20mainline-34d399" alt="Linux 7.3">
  <img src="https://img.shields.io/badge/licen%C3%A7a-GPL--3.0--or--later-60a5fa" alt="GPL-3.0-or-later">
</p>

![Big ForlinxOS: tela inicial](docs/img/home-pt_BR.jpg)

> [!NOTE]
> **Pré-alfa (0.3.2).** A interface, o pipeline de build e o device tree mainline
> funcionam na placa; a validação de longa duração ainda está em curso. Nada aqui
> é apresentado como testado sem evidência: veja
> [docs/30-PROGRESS.md](docs/30-PROGRESS.md) e o
> [planejamento estratégico](docs/PLANEJAMENTO-ESTRATEGICO.md).

## ✨ Destaques

| | |
|---|---|
| 🎮 **Feito para o controle** | Tudo navegável por controle (Xbox, DualSense, Switch, 8BitDo, genéricos USB), teclado ou mouse; cada botão da barra de dicas também é clicável. |
| 🃏 **Tela inicial viva** | Cards que se expandem ao serem selecionados, desenhados na linguagem do papel de parede (hexágonos metálicos com neon), com uma luz que percorre a borda do card escolhido. |
| 🕹️ **Biblioteca com capas** | Os jogos são organizados por console e ganham capas automaticamente (libretro-thumbnails); a sua própria capa sempre tem prioridade. |
| 🎛️ **Um mapeamento, todos os emuladores** | Teste e configure os botões em *Configurações › Controles*; o controle passa a ser visto como um Xbox 360 com o seu layout por RetroArch, PPSSPP, Moonlight e os demais, com vibração. |
| 🛒 **Loja e Navegador** | Jogos para Linux da categoria "Jogos" do Pamac (AppStream), baixados direto para pendrive, HD, SSD ou cartão; Firefox navegável pelo controle, com teclado virtual no estilo do Steam Deck. |
| 📡 **Remote Play e Compartilhar** | Jogue os jogos do PC na TV com o vídeo decodificado pela VPU do RK3576, ou transmita este console para um celular ou TV (Sunshine), com FEC adaptativo. |
| 📊 **Números à vista** | Barra superior com latência, FPS e aparelhos assistindo; MangoHud opcional dentro dos jogos. |
| 🚀 **Boot com a cara do sistema** | Tela de boot (Plymouth) com logo, animação e barra de progresso, que o launcher continua enquanto carrega: sem lixo de vídeo, sem tela preta longa. |
| 🛡️ **Base aberta e atual** | Linux 7.3 mainline, Mesa Panfrost, PipeWire, systemd e pacman; recuperação por MaskROM documentada. |

## 📸 Capturas

| Tela inicial | Biblioteca com capas |
|---|---|
| ![Tela inicial](docs/img/home-pt_BR.jpg) | ![Jogos](docs/img/jogos-pt_BR.jpg) |
| **Controles: assistente de botões** | **Tema claro** |
| ![Controles](docs/img/controles-pt_BR.jpg) | ![Tema claro](docs/img/tema-claro-pt_BR.jpg) |

Capturas reais da placa (1080p), exceto o tema claro (Xvfb).

## 🧩 O que vem no sistema

### 🎮 Modo Jogo
- Interface de TV em PySide6/QML, cinco temas (escuro, claro, gamer, retrô e alto contraste), sons e animações opcionais.
- **Biblioteca** por console, com favoritos, busca, "Continue jogando", reparo inteligente (explica por que um jogo não abriu) e importação de pendrive, cartão ou SSD.
- Ao sair de um jogo (ou segurando START por 3 s) você volta direto à página **Jogos**, no jogo que estava rodando, nunca ao menu do emulador.
- **Apagar um jogo** (SELECT na biblioteca): para a lixeira ou permanentemente, com confirmação. *Configurações › Rescanear biblioteca* procura também jogos novos nos dispositivos já conectados.
- **Jogos › Linux**: os jogos instalados (categoria `Game`), sem emuladores nem lançadores.
- **Loja**: o catálogo de jogos do AppStream (o mesmo do Pamac, que não existe para aarch64), instalado pelo pacman com os downloads num dispositivo de armazenamento.
- **Navegador**: Firefox com perfil próprio, downloads sempre num dispositivo de armazenamento, controle como mouse e teclado virtual.
- O ponteiro do mouse some com um *fade* depois de 10 s parado e volta na hora.
- Quem aperta o botão para abrir o jogo é o **jogador 1**, inclusive um celular conectado por streaming.

### 🎛️ Controles
- **Testar os botões**: um desenho do controle acende ao vivo (segure B para sair).
- **Configurar os botões**: um assistente pede cada botão, direcional, gatilho e analógico; o que o controle não tiver é pulado sozinho.
- O mapeamento é aplicado pelo serviço `bigforlinx-padmap`, que troca o controle por um Xbox 360 virtual idêntico ao do driver `xpad`, de modo que todos os emuladores o reconhecem sem configuração. O controle original deixa de ser anunciado como joystick aos jogos (regra udev `75-bigforlinx-padmap`), então ele não ocupa uma porta "morta" no RetroArch: o jogador 2 é mesmo o segundo controle.
- **Controles virtuais**: lista os controles criados por software (gêmeos Xbox 360, jogadores remotos do Sunshine), ativos ou inativos, com a data do último uso; apaga um a um ou todos de uma vez.
- **Modo Desktop**: o controle vira mouse (cliques esquerdo e direito, rolagem) e abre o teclado virtual.

### 📡 Streaming
- **Remote Play**: Moonlight compilado com FFmpeg V4L2 Request (decodificação na VPU, cópia zero para a GPU). Um PC fora da busca automática entra por endereço IPv4, IPv6 ou nome, com porta.
- **Compartilhar este console**: Sunshine para aarch64 com captura KMS, áudio que continua na TV, 60 FPS / 8 Mbps e FEC que aumenta quando o cliente perde quadros. A escolha é lembrada depois de reiniciar, e um compartilhamento que já estava ativo quando o launcher abriu também passa a ser lembrado como ligado. Quando um aparelho sai sem encerrar a transmissão, o launcher encerra o app do Sunshine depois de 20 s sem ninguém assistindo: o controle virtual dele é removido (sem controle "fantasma" nos jogos), a TV volta à resolução normal e a próxima conexão começa do zero, com um controle novo.

### ⚙️ Configurações
Tema, tamanho da interface, data e hora pela internet, fuso horário, barra superior, MangoHud, capas pela internet, armazenamento (lixeira, histórico de organização, jogos ocultos), controles, BIOS e senha de administrador.

## 🗺️ Compatibilidade

A [matriz de compatibilidade](docs/25-COMPATIBILITY-MATRIX.md) separa o que é **esperado** do que foi **medido** neste hardware. Resumo honesto:

| Plataformas | Situação |
|---|---|
| Mega Drive, Master System, SNES, GBA, arcade (MAME) | abrem pelo launcher e chegam ao jogo |
| Nintendo DS, Dreamcast | abrem e chegam ao jogo; desempenho ainda não medido |
| PlayStation | **roda**: *Driver* a 936 quadros/s sem limite (15× a velocidade real) com o PCSX-ReARMed novo (`bigforlinx-libretro-pcsx`) |
| PSP | **60 FPS** no *God of War: Chains of Olympus* com o ajuste do launcher (resolução 1×) |
| Nintendo 64, GameCube | ainda não testados neste hardware |
| PlayStation 2 | **insuficiente** com o Play! (Black: 8,4 FPS, um núcleo saturado); avaliação do ARMSX2 (JIT ARM64 + Vulkan/PanVK) em andamento |

## 🏗️ Estrutura

| Pasta | Conteúdo |
|---|---|
| `board/ok3576-c/` | device tree mainline da placa, script de boot do U-Boot |
| `build/` | `mkrootfs.sh` (rootfs reproduzível por `pacstrap`), `build-packages.sh` |
| `profiles/` | listas de pacotes: base, hw-rk3576, gaming, desktop, dev |
| `rootfs/overlay/` | configurações de sistema: segurança, rede, zram, sessão, boot, serviços |
| `launcher/` | Big ForlinxOS Home (PySide6/QML) |
| `packages/` | PKGBUILDs próprios: `bigforlinx-home`, Moonlight, Sunshine, MangoHud, cores GLES, PCSX-ReARMed, perfis de controle… |
| `recovery/` | pendrive de resgate do U-Boot |
| `tools/` | capturas de tela, shaders, arte dos cards, tema do Plymouth, EDID, boot.scr |
| `branding/` | logo e papel de parede (CC-BY-SA-4.0) |
| `docs/` | planejamento, decisões, progresso |

## 🔧 Construir

Em qualquer Arch Linux ARM aarch64 (a própria placa, runner ARM64 ou QEMU):

```bash
# 1. pacotes próprios para o repositório local repo/aarch64 (como usuário comum, nunca root)
build/build-packages.sh
# 2. rootfs a partir dos perfis + repositório local
sudo build/mkrootfs.sh -t /mnt/bfroot -p "base hw-rk3576 gaming desktop" \
    -r "$PWD/repo/aarch64" -k ~/.ssh/id_ed25519.pub
```

Sem `-r`, os perfis `hw-rk3576` e `gaming` não resolvem: eles dependem dos pacotes `bigforlinx-*`.

Device tree (em qualquer máquina com `dtc` e `cpp`):

```bash
make -C board/ok3576-c/dts check
```

Testar a interface no PC, sem hardware:

```bash
cd launcher && python3 -m bigforlinx_home --windowed
tools/ui-screenshot.sh /tmp/home.png            # captura em X virtual
python3 -m unittest discover -s tests           # testes (também rodam na CI)
```

## 📚 Documentação

Comece por [docs/README.md](docs/README.md). O índice central de prioridades e próximos passos é o
[planejamento estratégico](docs/PLANEJAMENTO-ESTRATEGICO.md).

## 📄 Licença

GPL-3.0-or-later. O device tree é GPL-2.0+ OR MIT. A arte é CC-BY-SA-4.0; os ícones dos cards
são Phosphor Icons (MIT). Veja [CREDITS.md](CREDITS.md). O Big ForlinxOS não distribui ROMs nem BIOS.
