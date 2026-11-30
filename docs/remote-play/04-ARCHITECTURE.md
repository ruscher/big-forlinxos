# Remote Play 04 — Arquitetura

```mermaid
flowchart LR
  subgraph Launcher["Big ForlinxOS Home (PySide6/QML, usuário big)"]
    Hub["RemotePage.qml<br/>Hub: PC · Rede · Celular · Qualidade · Compartilhar"]
    Entry["RemoteEntryPage.qml<br/>senha do administrador / Network ID"]
    RP["remoteplay.py<br/>RemotePlay (QObject, worker thread)"]
    PR["PrivilegedRunner<br/>pkexec → sudo -S -k (senha no stdin)"]
    R["remote.py<br/>PCs e jogos (cache do Moonlight)"]
  end
  subgraph BRP["big-remote-play (pacote, /usr/lib/big-remote-play)"]
    VPN["utils/vpn_accounts.py<br/>VPNAccountManager"]
    TS["private_network/tailscale.py<br/>parse_status"]
    QR["utils/qr.py"]
  end
  Hub --> RP --> VPN --> PR
  RP --> TS & QR
  Hub --> Entry --> RP
  Hub --> R
  PR -->|"argv fixo"| CLI["tailscale · zerotier-cli · vpn-service-helper.sh"]
  Hub -->|"home.streamApp"| ML["moonlight-bf (VPU)"]
```

Decisões:

1. **Reutilizar, não copiar.** O launcher importa o backend do pacote
   `big-remote-play` (opcional: sem ele, a seção diz o que instalar). Nenhum
   módulo do BRP foi duplicado; melhorias de rede no BRP chegam ao console.
2. **Sem interface GTK sobre o console.** O Hub é QML com os tokens, pílulas e
   painel do resto do launcher. O app GTK continua disponível no modo Desktop
   para o que ainda não foi trazido (pareamento com descoberta, avançado).
3. **Nada bloqueia a interface.** Cada ação roda numa thread; o resultado volta
   por sinal enfileirado. O link de login chega no meio da operação e o QR
   aparece enquanto o Tailscale espera.
4. **Serviços só sob pedido.** `tailscaled`/`zerotier-one` vêm desligados;
   ligam quando a pessoa pede e podem ser desligados no Hub.
5. **Privilégio com consentimento** — ver [24](24-SECURITY-PRIVACY.md).

Arquivos: `launcher/bigforlinx_home/remoteplay.py`, `remote.py` (jogos do PC),
`app.py` (`streamApp`, registro), `qml/pages/RemotePage.qml`,
`qml/pages/RemoteEntryPage.qml`, `tests/test_remoteplay.py`.
