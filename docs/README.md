# Documentação do Big ForlinxOS

| Documento | Assunto |
|---|---|
| [00-MASTER-PLAN](00-MASTER-PLAN.md) | arquitetura, decisões, marcos e análise crítica (as 15 perguntas) |
| [02-BACKUP-RECOVERY](02-BACKUP-RECOVERY.md) | backup completo, mapa da eMMC, caminhos de recuperação, incidente de boot |
| [hardware/OK3576-C](hardware/OK3576-C.md) | referência da placa: interfaces, Wi-Fi/BT onboard, links oficiais da Forlinx |
| [04-KERNEL-DEVICE-TREE](04-KERNEL-DEVICE-TREE.md) | BSP × mainline, DTS da OK3576-C, cadeia de boot |
| [06-GPU-VPU-NPU](06-GPU-VPU-NPU.md) | aceleração por hardware medida: Panfrost, VPU (V4L2 Request), NPU, térmica |
| [08-UX-UI-DESIGN](08-UX-UI-DESIGN.md) | identidade visual, temas, navegação por controle, capturas |
| [09-BIG-REMOTE-PLAY](09-BIG-REMOTE-PLAY.md) | streaming: arquitetura, perfis, validação |
| [19-SECURITY](19-SECURITY.md) | linha de base de segurança |
| [25-COMPATIBILITY-MATRIX](25-COMPATIBILITY-MATRIX.md) | emuladores disponíveis, expectativas e o que já foi medido |
| [26-JOGOS-BIBLIOTECA](26-JOGOS-BIBLIOTECA.md) | biblioteca de jogos e importação de SD/USB |
| [27-LOJA-NAVEGADOR-CONTROLE](27-LOJA-NAVEGADOR-CONTROLE.md) | Loja de jogos, Navegador, controle como mouse/teclado, controles virtuais, ponteiro |
| [28-BOOT-E-DESEMPENHO](28-BOOT-E-DESEMPENHO.md) | Tela de boot (Plymouth), PS1/PSP fluidos, medições |
| [30-PROGRESS](30-PROGRESS.md) | o que foi feito, testado, bloqueado e próximos passos |
| [PLANEJAMENTO-ESTRATEGICO](PLANEJAMENTO-ESTRATEGICO.md) | **índice central**: auditoria de 30/11, notas de maturidade, prioridades e roadmap |
| [historico/](historico/) | planejamentos anteriores (29/11: primeira auditoria do Big ForlinxOS; 28/11: sistema de fábrica) |
| [ux/](ux/PROGRESS.md) | reformulação da interface de console |

O diagnóstico original da placa (sistema de fábrica) está em [`historico/relatorio-ok3576.html`](historico/relatorio-ok3576.html).

Os documentos descrevem o projeto. Nenhum componente do sistema depende deles
para funcionar.
