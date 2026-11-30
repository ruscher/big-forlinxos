# Remote Play 00 — Plano mestre e auditoria (29/11/2026)

**Referências auditadas:** Big ForlinxOS `121799b` · Big Remote Play `c104e30` (pacote `26.11.29-1440`, idêntico ao commit salvo o carimbo de versão) · placa OK3576-C, kernel 7.3.6.

## O que o Big Remote Play já é

Aplicativo Python 3.11 + GTK 4/libadwaita (71 721 linhas) com regras próprias
(`AGENTS.md`). O que importa para nós: **a lógica já está separada da
interface**. São GTK-free: `utils/vpn_accounts.py` (todas as chamadas de
Tailscale/Headscale/ZeroTier, executor injetável, extração do link de login),
`private_network/` (status, APIs, diagnóstico, descoberta), `host/pairing_requests.py`
(pedidos de PIN do Sunshine), `host/sunshine_sessions.py`, `utils/connection_health.py`,
`utils/qr.py` (QR sem dependências). Privilégios por helpers PolicyKit de
argumentos fixos. Só `utils/network.py` e `utils/secret_store.py` importam
`gi` sob demanda.

## Viabilidade nesta placa (medida)

| Papel | Situação | Evidência |
|---|---|---|
| **Cliente** (jogar os jogos do PC) | ✅ excelente | HEVC 1080p60 pela VPU, validado ([09](../09-BIG-REMOTE-PLAY.md)) |
| Rede privada (Tailscale/ZeroTier/Headscale cliente) | ✅ viável | pacotes aarch64 no ALARM; fluxo do Tailscale testado no hardware até o link de login |
| **Servidor** (transmitir os jogos da placa) | 🔴 bloqueado | **sem encoder por hardware** (só `rkvdec` no kernel 7.3); **Sunshine sem pacote aarch64** no ALARM; x264 em software: 720p ≈ 79 fps com 4 núcleos, 1080p ≈ 69 fps com 8 ([03](03-HARDWARE-ANALYSIS.md)) |

**Consequência:** "compartilhar meu console", Big Together (amigos jogando
*na* placa), sessões e convites de acesso à placa dependem do servidor. Ficam
planejados, não prometidos, até existir encoder (driver rkvenc mainline) ou
uma decisão consciente por 720p em software.

## Fases e estado

| Fase | Conteúdo | Estado |
|---|---|---|
| 1 Fundação | auditoria, hardware, matriz, arquitetura, backend do BRP instalado na placa | ✅ |
| 2 Cliente | Hub nativo; biblioteca do PC (cache do Moonlight); jogar um jogo específico; perfis | ✅ implementado · biblioteca 🟢 (precisa de um PC com jogos no Sunshine) |
| 3 Conectividade | Tailscale (QR de login, pausa, desligar, pares), ZeroTier (ligar, permitir, entrar, sair) | 🟢 Tailscale testado até o link; login e ZeroTier precisam da sua conta/rede |
| 3b | Headscale cliente (URL + chave), Network Doctor (módulo `diagnostics` do BRP), descoberta de PCs na VPN | ⚪ |
| 4 Celular | QR do APK (página oficial) ✅; Big Console Companion (painel web) ⚪; aprovação pelo celular ⚪ | 🟡 |
| 5 Multiplayer | amigos, convites, Big Together | 🔴 depende do servidor |
| 6–7 | refinamento, validação longa | ⚪ |

Documentos: [02 matriz](02-FEATURE-PARITY.md) · [03 hardware](03-HARDWARE-ANALYSIS.md) ·
[04 arquitetura](04-ARCHITECTURE.md) · [24 segurança](24-SECURITY-PRIVACY.md) ·
[30 recomendações](30-RECOMMENDATIONS.md) · [progresso](PROGRESS.md).
