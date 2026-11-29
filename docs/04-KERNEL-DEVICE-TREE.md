# 04 — Kernel, BSP e Device Tree

## Comparação feita (28/11/2026)

| Critério | BSP Forlinx 6.1.75 (fábrica) | Mainline 7.3.6 (`linux-aarch64` do Arch ARM) |
|---|---|---|
| Boot / PMIC / eMMC / Ethernet | ✅ | ✅ (RK806, sdhci, dwmac-rk) |
| Vídeo (VOP2, HDMI, DP, DSI) | ✅ | ✅ `rk3576-vop`, `rk3576-dw-hdmi-qp`, `rk3576-dp`, `rk3576-mipi-dsi2` |
| GPU | blob Mali (kbase g21p0 + libmali g13p0, só GLES) | **Panfrost** (`arm,mali-bifrost`) → GL 3.1 / GLES 3.1 / Vulkan (PanVK) |
| Decodificação de vídeo | MPP (H.264/H.265/VP9/AV1) | **rkvdec** `rockchip,rk3576-vdec` (V4L2 stateless) |
| Codificação de vídeo | MPP | não no 7.3 (sem `vepu` RK3576) |
| NPU | RKNPU 0.9.7 + librknnrt | `rocket` só RK3588 no 7.3 |
| RGA, CAN-FD | ✅ | não descritos no `rk3576.dtsi` do 7.3 |
| Drivers de controle (xpad, DualSense, Switch) | ❌ ausentes | ✅ módulos |
| PSI, OverlayFS, kexec, cgroup BPF | ❌ | ✅ |
| Manutenção | imagem de 08/2024, sem atualização | atualizado pelo próprio `pacman` |

**Decisão:** mainline para o produto. O BSP fica documentado como "plano B"
para quem precisar de NPU, encoder ou CAN antes do upstream. Nesse caso, o
kernel BSP poderia ser recompilado com a configuração completa e servir de
entrada alternativa no mesmo esquema de boot.

## Device tree da OK3576-C (`board/ok3576-c/dts/`)

O fabricante não publica DTS mainline. O arquivo
`rk3576-forlinx-ok3576-c.dts` foi construído assim:

1. **Base:** `rk3576-evb1-v10.dts` (mainline). A Forlinx derivou a placa da
   EVB1 da Rockchip, e eu confirmei, comparando com o DTB extraído do aparelho:
   - o RK806 tem os mesmos 21 trilhos, na mesma ordem e com os mesmos nomes;
   - os PHYs são RTL8211F (`0x001cc916`, lidos no MDIO);
   - os atrasos RGMII são os mesmos (`tx_delay` 0x21/0x20, `rgmii-rxid`);
   - o LED (GPIO0_B4), o HDMI (GPIO2_B0), o reset da PCIe (GPIO2_B4) e o SD
     (GPIO0_B6, GPIO0_A7) usam os mesmos pinos.
2. **Diferenças da OK3576-C**, aplicadas a partir do DTB da BSP:
   - reset do PHY0 em GPIO4_B2 e do PHY1 em GPIO3_D5;
   - PHY1 no endereço MDIO 2;
   - 3V3 da PCIe controlada por GPIO4_C7;
   - alimentação do slot M.2 em GPIO2_B3;
   - RTC Epson RX8010 em i2c7 (0x32);
   - expansor PCAL6524 em i2c2 (0x23, IRQ GPIO0_A0, borda de descida);
   - UARTs 4, 5 e 6 com os mesmos pinmux.
3. **Removido do DTS:** codec ES8388, Wi-Fi/BT Broadcom, UFS e PCIe1, que são
   da EVB1, além dos periféricos que não responderam no diagnóstico (NAU8822,
   touch FT5x06, IMU, câmeras). Isso elimina os ~195 erros de boot e os ~5 s
   de espera da BSP.
4. **Build autocontido:** os 17 arquivos do kernel v7.3 que o DTS inclui estão em
   `vendor/linux-7.3/`. `make check` gera um DTB idêntico byte a byte ao
   compilado na árvore completa.

### Pendências do DT

| Item | Estado |
|---|---|
| FUSB302 (USB-C PD/DP alt-mode) | não descrito; o USB-C opera como host fixo |
| DisplayPort via USB-C | depende do FUSB302 + `usbdp_phy` alt-mode |
| NAU8822 (áudio analógico) | não respondeu no hardware (seção 7 do relatório) |
| CAN-FD ×2 | sem nó no `rk3576.dtsi` 7.3; acompanhar o upstream |
| Validação no hardware | **pendente**, bloqueada pelo incidente de boot ([02](02-BACKUP-RECOVERY.md)) |

## Cadeia de boot

```
BootROM → idbloader (DDR v1.05 + SPL) → U-Boot 2017.09 (+ BL31 v1.09, OP-TEE v1.02)
  → bootcmd: boot_android; boot_fit; bootrkp; distro_bootcmd (mmc1 mmc0 … usb0 pxe dhcp)
  → BFBOOT (p4, FAT32, legacy_boot) /boot.scr  (board/ok3576-c/boot/boot.cmd)
     → /bf/trial.conf uma única vez se /bftry existir, senão /bf/stable.conf
     → fallback /bf/rescue.conf
```

O U-Boot de fábrica **não é alterado**. Endereços de carga lidos do ambiente
padrão: `kernel_addr_r=0x40400000`, `fdt_addr_r=0x48300000`,
`ramdisk_addr_r=0x4a200000`, `pxefile_addr_r=0x40600000`.
