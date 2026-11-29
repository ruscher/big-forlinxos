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
| Pipeline de rootfs (`build/mkrootfs.sh`, perfis, overlay) | revisado; **não executado** (precisa de ambiente aarch64) |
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
