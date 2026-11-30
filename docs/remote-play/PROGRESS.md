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
| Tailscale conectado pelo dono na placa (operador `big`, serviço habilitado) | ✅ no hardware | `tailscale status`: Running |
| Jogar o PC **fora de casa** pelo Tailscale | ✅ no hardware | o launcher só mandava o endereço de casa ao Moonlight. Agora `remote.reachable_address` testa (TCP 47989, em paralelo, 0,8 s) rede de casa → Tailscale do PC (mesmo nome em `tailscale status --json`) → IP público. O Moonlight aceitou o IP Tailscale como o mesmo PC pareado (sem novo PIN). Testes: `tests/test_remote_address.py` |
| Compartilhar este console (Sunshine compilado para aarch64, `packages/sunshine`) | ✅ no hardware | pareamento com PIN digitado na TV (janela abre sozinha); conexão por casa e Tailscale |
| Fluidez medida (cliente 1280x720 60 FPS, codificação libx264 ultrafast) | ✅ no hardware | desktop: TV 1080p 21 FPS/269 ms → TV 720p 50 FPS/38 ms; **com jogo rodando 59 FPS/31 ms**. Modo Jogo: wlroots 24 FPS/146 ms → KMS 42 FPS/46 ms. A TV vai a 720p só durante a transmissão |
| Cliente pedindo a resolução do monitor (3440x1440) | ✅ | menos de 10 FPS na placa: o Big Remote Play passa a limitar a 720p60 hosts só-H.264 ([PR #45](https://github.com/ruscher/big-remote-play/pull/45)) |

Próximo: [30-RECOMMENDATIONS](30-RECOMMENDATIONS.md), itens 1–4.
