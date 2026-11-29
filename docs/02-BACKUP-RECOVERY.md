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

## Incidente registrado (29/11/2026)

O primeiro teste do caminho de boot novo usou o kernel BSP, um kernel conhecido,
lançado pelo `boot.scr` na partição BFBOOT. A placa não voltou. O U-Boot caiu no
PXE: um DHCP com o MAC da eth1 apareceu em 192.168.0.150 e não respondia a ping.
Ou seja, o distro boot na eMMC não iniciou nada.

- A placa está íntegra. Só a GPT (nomes e atributo de p3/p4) e o conteúdo de p4
  mudaram.
- A recuperação é o caminho A, que já está pronto.
- O diagnóstico gravado pelo pendrive vai mostrar a causa, entre estas hipóteses:
  `part list -bootable` não suportado, numeração `mmc` diferente, FAT32 ou
  `sysboot`/`booti`.
- Lição: mudanças no caminho de boot exigem um fallback automático **antes** do
  teste. O pendrive de resgate passa a ser parte do procedimento padrão.
