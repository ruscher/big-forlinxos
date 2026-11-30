# 02 — Backup e recuperação

## Objetivo

Garantir que qualquer mudança na Forlinx OK3576-C possa ser desfeita, inclusive
a volta ao sistema original de fábrica (Buildroot 2024.02, Linux 6.1.75).

## Backup completo (feito em 28/11/2026, antes de qualquer alteração)

| Arquivo (fora do Git, em `backup/`) | Conteúdo | Verificação |
|---|---|---|
| `emmc-full.img.zst` | Imagem bruta da eMMC inteira, 31 037 849 600 bytes (60 620 800 setores): GPT, idbloader/SPL, U-Boot, misc, boot (FIT), recovery, rootfs, oem, userdata | SHA-256 `d48ffde3…cecfb6`, calculado **na placa** durante a leitura e **no PC** depois de descomprimir. Os dois batem. |
| `mmcblk0boot0.bin`, `mmcblk0boot1.bin` | Partições de hardware boot0/boot1 da eMMC (4 MiB cada) | `backup/SHA256SUMS` |
| `original-live.dtb` | Device tree em uso pelo kernel original (`/sys/firmware/fdt`), com os ajustes do U-Boot | `backup/SHA256SUMS` |
| `dmesg-original.txt` | Log de boot do sistema original | — |
| `gpt-primary.bin`, `gpt-backup.bin` | GPT original: setores 0–33 e 60620767–60620799 | SHA-256 em `backup/pendrive-resgate` |
| `media/` | Vídeos e arquivos de teste que vinham na placa (úteis para benchmark) | — |

Para a captura ser consistente, os sistemas de arquivos foram congelados
(`fsfreeze`) durante a leitura. Um vigia automático os descongelaria se a
conexão caísse.

O ext4 do rootfs original foi reconhecido dentro da imagem, o que prova que a
imagem é legível. O backup antigo `/userdata/claude-backup-20261128/` também
está dentro da imagem completa. Ele só continha configurações; não é uma imagem
de firmware.

## Mapa da eMMC original

| # | Nome | Início (setor) | Tamanho | Conteúdo |
|---|---|---|---|---|
| — | (GPT + idbloader) | 0 / 64 | — | SPL + DDR init (idbloader em 0x8000), "RKVD" vendor storage em 0x380000 (MAC/serial: **não tocar**) |
| 1 | uboot | 16384 | 4 MiB | U-Boot 2017.09 (Rockchip, 14/08/2024) + BL31 v1.09 + OP-TEE v1.02 |
| 2 | misc | 24576 | 4 MiB | BCB Android (zerado) |
| 3 | boot | 32768 | 64 MiB | FIT: kernel 6.1.75 + DTB + resource (logo) |
| 4 | recovery | 163840 | 256 MiB | ramdisk de recuperação Buildroot |
| 5 | backup | 688128 | 32 MiB | vazio |
| 6 | rootfs | 753664 | 14 GiB | Buildroot (ext4) |
| 7 | oem | 30113792 | 128 MiB | arquivos de demonstração |
| 8 | userdata | 30375936 | 14,4 GiB | dados |

## Caminhos de recuperação (do mais simples ao mais completo)

### A. Pendrive de resgate (sem ferramentas, só um pendrive FAT32)

O U-Boot de fábrica tenta, nesta ordem: `boot_android`, `boot_fit` (partição
`boot`), `bootrkp` e depois o distro boot em `mmc1 mmc0 mtd2 mtd1 mtd0 usb0 pxe dhcp`.
**O pendrive (`usb0`) é tentado antes do boot por rede.**

`recovery/usb-rescue/rescue.cmd` vira `boot.scr` com `tools/mkscr.py`. Ele:

1. grava um diagnóstico do que o U-Boot enxerga na eMMC (`bf-env.txt`);
2. confere o tamanho de `gpt-primary.bin` (0x4400) e de `gpt-backup.bin` (0x4200);
3. grava os setores nos LBAs 0 e 0x39cffdf com `mmc write`;
4. reinicia.

Uso: copiar a pasta `backup/pendrive-resgate/` para um pendrive FAT32,
conectar numa porta USB-A da placa e ligar.

Ele só age quando a eMMC não tem nada para iniciar, então pode ficar conectado
como rede de segurança permanente.

### B. Restaurar a imagem completa (Rockusb / MaskROM)

1. Ligue a porta USB-C (OTG) da placa ao PC.
2. Segure o botão RECOVERY e ligue a placa (modo Loader). Para o modo MaskROM,
   use o botão MASKROM.
3. No PC (com `rkdeveloptool`; precisa de root ou de uma regra udev para
   `2207:*`):

```bash
zstd -d backup/emmc-full.img.zst -o /tmp/emmc-full.img
sha256sum /tmp/emmc-full.img       # deve ser d48ffde3…cecfb6
sudo rkdeveloptool ld              # deve listar o dispositivo
sudo rkdeveloptool wl 0 /tmp/emmc-full.img
sudo rkdeveloptool rd
```

No MaskROM, carregue antes o loader do RK3576 (`rkdeveloptool db
rk3576_spl_loader_*.bin`, gerado com `boot_merger` do repositório `rkbin` da
Rockchip).

### C. Desfazer só a mudança de boot do Big ForlinxOS

Pelo sistema original, por SSH:

```bash
parted -s /dev/mmcblk0 name 3 boot name 4 recovery set 4 legacy_boot off
dd if=<recovery-original> of=/dev/mmcblk0p4   # extraído de emmc-full.img, setor 163840, 524288 setores
```

## Incidente de 29/11/2026: causa raiz e resolução

**Sintoma.** Depois de renomear `boot` → `bsp_boot` e reformatar `recovery` como
BFBOOT, a placa não iniciou mais. A tela ficou preta e o LED verde, fixo. O
pendrive, o SD e o USB-C foram ignorados.

**Causa (encontrada pelo console serial e pela análise do U-Boot).** O U-Boot da
Forlinx tem uma trava anticópia em `board_init` (endereço 0x402044a0):

1. lê o número de série do SoC (OTP);
2. lê 16 bytes de uma EEPROM I2C (barramento 1, endereço 0x51, offset 4);
3. se a leitura falhar ou os valores não baterem, entra em laço infinito com
   `WARRNING: Please contact Forlinx !!` (a 115200 baud).

O DTB embutido no U-Boot **não tem I2C**. O U-Boot só fala com a EEPROM usando o
DTB do kernel, que ele carrega das partições chamadas `boot`/`recovery`. Sem
elas, a trava falha. Isso acontece **antes** do distro boot, por isso SD e USB
nunca eram lidos.

**Resolução (sem tocar na EEPROM nem no bootloader).**

1. Console serial pela porta USB-C **DEBUG** (CP2102N, `/dev/ttyUSB0`, 115200).
2. O SPL aceita o atalho **Ctrl+B** pela serial
   (`SPL Hotkey: ctrl+b → Bootrom download!`), que leva ao MaskROM
   (`tools/send-hotkey.py`).
3. Pela porta **Type-C** (OTG): `rkdeveloptool db rk3576_loader_v1.13.109.bin`
   (rkbin oficial, `boot_merger`), `ppt` para conferir e `wl 0 gpt-primary.bin`.
   A releitura foi idêntica.
4. O loader USB não alcança os últimos setores (lê `0xCC`). A GPT de backup e a
   partição `recovery` foram restauradas pelo Linux (`dd`), já com a placa no
   ar.
5. Verificação final: SHA-256 dos setores 0–753663 da placa igual ao do backup
   (`587e223b…`).

**Regras que valem a partir de agora para esta placa:**

- **Nunca** renomear, remover ou reformatar `boot` e `recovery`, nem tirar o
  DTB do kernel BSP deles: o U-Boot depende disso para passar pela trava.
- Toda mudança no boot é feita com o console serial gravando e o caminho de
  MaskROM (Ctrl+B) disponível.
- Recuperação completa em um comando: `sudo recovery/maskrom-restore-gpt.sh`
  (só a GPT) ou `sudo recovery/restore-emmc-usb.sh` (imagem inteira).

## Rollback de kernel testado no hardware (29/11/2026)

| Teste | Procedimento | Resultado |
|---|---|---|
| A — kernel que falha | `bigforlinx-boot arm-trial` + entrada `current` com `init=/bf-rollback-test-no-such-init` (pânico garantido, kernel intacto) e reboot | a placa voltou **sozinha** pela entrada `known-good`; estado `FAIL`; o `boot-confirm` registrou "the last kernel update failed to boot"; `reset` + `extlinux` restauraram o normal |
| B — kernel bom | `arm-trial` e reboot | `TRY2` logo após o boot, `trial boot confirmed` pelo timer (60 s), estado `IDLE` |
| 20 boots seguidos | reboot em laço | **20/20** na entrada `current`, `IDLE`, 0 unidades com falha, `graphical.target` ativo; **22–23 s** do reboot ao SSH |

**Limite conhecido:** o fallback depende de a placa **reiniciar**. Um kernel em
pânico reinicia (`panic=10`); um kernel que **trava antes do systemd** (ex.:
`rootwait` sem disco) não, porque o watchdog de hardware só é armado pelo
systemd (`RuntimeWatchdogSec=30s`). Correção proposta (T03b, exige o console
serial para validar o U-Boot): nos boots de trial, `wdt start` no `boot.cmd` e
`watchdog.open_timeout=120` na entrada `current` — se o systemd não assumir o
watchdog em 2 min, a placa reinicia e o U-Boot cai no `known-good`.

**Para capturar o console serial no PC** (não foi possível neste teste):
`sudo usermod -aG uucp $USER` e uma nova sessão; depois `tools/uconsole.py`.

## Backup externo (29/11/2026)

O backup de fábrica (1,6 GB) tem duas cópias externas, cada uma conferida
arquivo por arquivo (`sha256sum -c`, 37/37): no HD "Novo volume" do PC
(`Backups/big-forlinxos/emmc-fabrica-2026-11-28/`) e no SSD "GAMES" da placa
(`Backups/emmc-fabrica-2026-11-28/`). A imagem descomprimida confere com o
SHA-256 registrado na placa e no PC (`d48ffde3…cecfb6`).
