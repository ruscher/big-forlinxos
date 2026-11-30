# Remote Play — Progresso

## 29/11/2026

| Item | Estado | Evidência |
|---|---|---|
| Auditoria dos dois projetos e do hardware | ✅ | [00](00-MASTER-PLAN.md), [03](03-HARDWARE-ANALYSIS.md) |
| Big Remote Play 26.11.29-1440 instalado na placa + tailscale, zerotier-one, libadwaita, jq | ✅ | `pacman -Q`; backend importável pelo Python isolado do launcher |
| Serviços de VPN desligados por padrão | ✅ | `systemctl is-enabled` = disabled |
| Hub nativo (5 seções) | ✅ | renderizado em Xvfb (dados reais do PC de desenvolvimento) |
| Biblioteca do PC + jogar um jogo específico | 🟢 | teste com cache sintético |
| Tailscale: senha → serviço → link oficial → QR | ✅ no hardware | serviço restaurado depois (disabled/inactive) |
| QR legível | ✅ | `zbarimg` decodifica a tela, inclusive a 40 % |
| Privilégios com senha (sem regra sem senha) | ✅ | 4 testes de recusa |
| Testes | ✅ | `tests/test_remoteplay.py`: 10 testes |

Próximo: [30-RECOMMENDATIONS](30-RECOMMENDATIONS.md), itens 1–4.
