# Planejamento estratégico — Forlinx OK3576-C

**Data da auditoria:** 28/11/2026
**Relatório completo:** [../relatorio-ok3576.html](../../relatorio-ok3576.html) (benchmarks, evidências, notas de maturidade e opinião profissional)
**Alvo:** placa Forlinx OK3576-C (RK3576, 2 GB, eMMC 32 GB), Buildroot 2024.02, Linux 6.1.75, IP 192.168.0.149 (eth1 DHCP 192.168.0.188)

## Resumo executivo

- **Hardware principal funcional e com bom desempenho:** CPU, RAM, eMMC, GPU, NPU (217 FPS MobileNet), VPU (4K H.265 ~136 fps), GbE (~940 Mbit/s), 2× CAN-FD, HDMI, USB 3, RTC.
- **Periféricos que não respondem (exige bancada):** Wi-Fi/BT 88W8987, codec NAU8822, touch, IMU e câmeras.
- **Segurança de fábrica crítica, já corrigida:** havia RCE root via HTTP, ADB TCP sem autenticação e FTP anônimo.
- **Bugs de sistema corrigidos:** rota default numa interface sem link (50% de perda de pacotes), relógio em 1970 por ~25 min após cada boot, log crescendo em RAM e ausência de swap.

## Estado das etapas

| ID | Estado | Item |
|----|--------|------|
| C1–C10 | ✅ Concluído e validado após reboot | Correções aplicadas (ver seção 6 do relatório) |
| R-02 | 🔴 Crítico | Trocar a senha root e usar chave SSH (a senha foi exposta em conversa) |
| R-03 | 🔴 Bloqueado (físico) | Bancada: Wi-Fi, NAU8822, barramento i2c-5 |
| R-04 | ⚪ Não iniciado | Separar sub-redes de eth0 e eth1 |
| R-05 | ⚪ Não iniciado | Firewall default-deny |
| R-06 | 🟣 Recomendação | Alimentar o watchdog de hardware |
| R-07 | 🟣 Recomendação | Logs persistentes com limite + pstore |
| R-08 | 🟣 Recomendação | Device tree próprio (remove ~195 erros de boot e ~5 s de PCIe) |
| R-09 | 🟣 Recomendação | Build reprodutível sem a demo (Buildroot/Yocto + CI) |
| R-10 | 🟣 Recomendação | OTA A/B com rollback |
| R-11 | 🟣 Recomendação | Rootfs somente leitura |
| R-12 | 🟣 Recomendação | Secure boot + dm-verity |
| R-13 | 🟣 Recomendação | Kernel com OverlayFS/veth/bridge/TUN (containers) |
| R-14 | 🟣 Experimental | Kernel mainline / PREEMPT_RT |
| — | ⚫ Remover em produção | matrix-gui, lighttpd/PHP, matrix-browser, vsftpd, rockchip-test, ADB |

## Fases

```mermaid
flowchart LR
  F0[Fase 0<br/>Diagnóstico ✅] --> F1[Fase 1<br/>Hardening ✅ + R-02]
  F1 --> F2[Fase 2<br/>Bancada R-03 / Rede R-04]
  F2 --> F3[Fase 3<br/>Firewall, watchdog, logs<br/>R-05..R-07]
  F3 --> F4[Fase 4<br/>Build reprodutível + DT<br/>R-08, R-09]
  F4 --> F5[Fase 5<br/>OTA A/B + RO rootfs<br/>R-10, R-11]
  F5 --> F6[Fase 6<br/>Secure boot / containers<br/>R-12, R-13]
  F6 --> F7[Fase 7<br/>Pesquisa: mainline / RT<br/>R-14]
```

## Quick wins (menos de 1 h cada)

- [ ] R-02 chave SSH + nova senha
- [ ] R-04 remover `gateway` de eth0 em `/etc/network/interfaces` (ou mudar a sub-rede)
- [ ] R-06 `busybox watchdog -t 10 -T 30 /dev/watchdog` num init script

## Rollback das correções

No dispositivo: `sh /userdata/claude-backup-20261128/ROLLBACK.sh && reboot`

## Critérios de sucesso

- `nmap` vindo da LAN mostra só a porta 22, com login apenas por chave.
- `dmesg` limpo, sem erros de periféricos ausentes.
- 72 h de estresse sem falha; 100 cortes de energia sem corrupção.
- Atualização OTA interrompida volta sozinha à versão anterior.
