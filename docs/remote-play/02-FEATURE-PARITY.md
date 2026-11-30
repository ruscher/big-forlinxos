# Remote Play 02 — Matriz de equivalência

Legenda: ✅ implementado e testado · 🟢 implementado, falta validar com conta/rede/PC real · 🟡 parcial · ⚪ não implementado · 🔴 bloqueado (hardware/pacote) · ➖ não se aplica ao console.

| Big Remote Play | No Big ForlinxOS | Observação |
|---|---|---|
| **Connect:** transmitir de um PC (Moonlight) | ✅ | HEVC pela VPU; `home.streamApp` |
| Biblioteca de jogos do PC | 🟢 | lida do cache do Moonlight (`remote.paired_hosts()["apps"]`), sem rede; validada com cache sintético |
| Parear com PIN | 🟡 | abre o app do Big Remote Play (Desktop) ou o Moonlight; PIN nativo no Hub ⚪ |
| Descoberta de PCs (mDNS, sub-rede, ZeroTier) | ⚪ | `utils/network.py`, `private_network/discovery.py` prontos para uso |
| Perfis de qualidade | ✅ | seção Qualidade (perfis existentes) |
| Estatísticas de latência medidas | ⚪ | o BRP lê o log do Moonlight; integrar sem apresentar valores configurados como medidos |
| **Share:** servidor Sunshine | 🔴 | sem encoder por hardware nem pacote ([03](03-HARDWARE-ANALYSIS.md)) |
| Game Window, tela virtual, prioridade de entrada do host | ➖/🔴 | recursos de servidor em PC com KWin |
| Pedidos de pareamento, sessões, histórico, encerrar convidado | 🔴 | lado servidor |
| Áudio (pontes PipeWire) | ➖ | lado servidor |
| **Tailscale:** ligar o serviço | ✅ | testado no hardware (com senha), restaurado depois |
| Login por QR (link oficial) | 🟢 | link recebido e QR gerado no hardware; concluir exige a sua conta |
| Pausar, desligar, estado, pares | 🟢 | estado e pares testados no PC de desenvolvimento (rede real) |
| Headscale como servidor de login (cliente) | ⚪ | o backend aceita `login_server`; falta a entrada da URL |
| Chave de pré-autorização | ⚪ | backend pronto (arquivo, nunca argv) |
| Servidor Headscale próprio | ⚪ | exige endereço público (VPS/domínio); não funciona atrás de CGNAT só com a placa |
| **ZeroTier:** ligar/desligar, permitir acesso, entrar, sair | 🟢 | código e testes herméticos; precisa de um Network ID real |
| Gerenciar membros (API) | ⚪ | `zerotier_api.py` existe; exige token da conta do administrador |
| QR Codes | ✅ | `utils/qr.py`; decodificado de volta por `zbarimg`, inclusive da tela reduzida a 40 % |
| QR do APK do Big Remote Play Controller | 🟡 | QR da página oficial de releases; verificação de SHA-256/assinatura ⚪ |
| Diagnóstico de rede | ⚪ | `private_network/diagnostics.py` |
| Backup/restauração | ⚪ | `utils/backup_restore.py` |
| Big Console Companion (web), aprovação pelo celular | ⚪ | ver [30](30-RECOMMENDATIONS.md) |
| Amigos, convites, Big Together | 🔴 | dependem do servidor |
| Wake-on-LAN do PC | ⚪ | o Moonlight guarda o MAC (`remote.paired_hosts()["mac"]`) |
