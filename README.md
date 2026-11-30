<p align="center"><img src="branding/logo-mark.svg" width="120" alt="Big ForlinxOS"></p>

<h1 align="center">Big ForlinxOS</h1>
<p align="center"><b>Small hardware. Big possibilities.</b><br>
Arch Linux ARM para a Forlinx OK3576-C (Rockchip RK3576): streaming de jogos, emulação, mídia e desktop leve.</p>

![Big ForlinxOS Home](docs/img/home-pt_BR.png)

> **Estado: pré-alfa (0.1 Foundation em andamento).** O launcher, o pipeline de
> build e o device tree mainline estão prontos. A validação no hardware está em
> curso; veja [docs/30-PROGRESS.md](docs/30-PROGRESS.md). Nada aqui é
> apresentado como testado sem evidência.

## O que é

- **Modo Jogo**: interface de TV navegável por controle (Xbox, DualSense,
  Switch, 8BitDo, genéricos), com biblioteca de jogos retrô, Remote Play e mídia.
- **Remote Play**: rode os jogos pesados no seu PC (Sunshine) e jogue na TV pela
  placa, com o vídeo decodificado pela VPU do RK3576. Integra o
  [Big Remote Play](https://github.com/ruscher/big-remote-play).
- **Modo Desktop**: Window Maker leve, baseado no
  [Big WindowMaker](https://github.com/big-windowmaker), com aplicativos essenciais.
- **Base aberta e atual**: Linux mainline 7.3, Mesa Panfrost (OpenGL 3.1 /
  GLES 3.1; o Vulkan do PanVK ainda recusa a Mali-G52), PipeWire, systemd, pacman.

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `board/ok3576-c/` | device tree mainline da placa, script de boot do U-Boot |
| `build/` | `mkrootfs.sh` (rootfs reproduzível por `pacstrap`), configuração |
| `profiles/` | listas de pacotes: base, hw-rk3576, gaming, desktop, dev |
| `rootfs/overlay/` | configurações de sistema: segurança, rede, zram, sessão, boot |
| `launcher/` | Big ForlinxOS Home (PySide6/QML) |
| `packages/` | PKGBUILDs dos pacotes próprios |
| `recovery/` | pendrive de resgate do U-Boot |
| `tools/` | `mkscr.py` (boot.scr sem uboot-tools), `ui-screenshot.sh` |
| `branding/` | logo e wallpaper (CC-BY-SA-4.0) |
| `docs/` | planejamento, decisões, progresso |

## Construir

Em qualquer Arch Linux ARM aarch64 (a própria placa, runner ARM64 ou QEMU):

```bash
# 1. pacotes próprios (FFmpeg com V4L2 Request, Moonlight, DTB, módulos DKMS)
#    para o repositório local repo/aarch64 — como usuário comum, nunca root
build/build-packages.sh
# 2. rootfs a partir dos perfis + repositório local
sudo build/mkrootfs.sh -t /mnt/bfroot -p "base hw-rk3576 gaming desktop" \
    -r "$PWD/repo/aarch64" -k ~/.ssh/id_ed25519.pub
```

Sem `-r`, os perfis `hw-rk3576` e `gaming` não resolvem: eles dependem dos
pacotes `bigforlinx-*`.

Device tree (em qualquer máquina com `dtc` e `cpp`):

```bash
make -C board/ok3576-c/dts check
```

Testar a interface no PC (sem hardware):

```bash
cd launcher && python3 -m bigforlinx_home --windowed
tools/ui-screenshot.sh /tmp/home.png            # captura em X virtual
```

## Documentação

Comece por [docs/README.md](docs/README.md).

## Licença

GPL-3.0-or-later. O device tree é GPL-2.0+ OR MIT. A arte é CC-BY-SA-4.0. Veja
[CREDITS.md](CREDITS.md). O Big ForlinxOS não distribui ROMs nem BIOS.
