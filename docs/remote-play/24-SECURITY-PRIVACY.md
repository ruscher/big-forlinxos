# Remote Play 24 — Segurança e privacidade

## Privilégios no modo Jogo

O Big Remote Play executa poucos comandos como root via `pkexec` (ligar/desligar
`tailscaled`/`zerotier-one` pelo helper `vpn-service-helper.sh`; `tailscale set
--operator`; `zerotier-cli join/leave/listnetworks`; leitura única do token do
ZeroTier). No modo Jogo (cage) **não há agente do PolicyKit** para pedir a
senha, então esses comandos falhariam.

**Decisão (29/11/2026, autorizada pelo dono do aparelho):** duas camadas.

1. **Regra do PolicyKit** `/etc/polkit-1/rules.d/50-bigforlinx-remoteplay.rules`
   (overlay): sem senha, **só** para o usuário `big` na sessão local ativa
   (a TV), **só** estas linhas de comando exatas: `tailscale set
   --operator=big`, `tailscale down`, `zerotier-cli -j join|leave <16 hex>`,
   `zerotier-cli -j listnetworks`, `zerotier-cli -j info`. Ler o token do
   ZeroTier, qualquer outro argumento ou programa continua exigindo senha.
2. **Senha como reserva:** `PrivilegedRunner` tenta `pkexec
   --disable-internal-agent` primeiro; se o PolicyKit recusar (126/127 sem
   saída), pede a senha do administrador no teclado da TV e executa o *mesmo
   argv* com `sudo -S -k` (senha só no stdin, só os programas do BRP,
   esquecida depois da operação).

**Verificação na placa** (`pkcheck` como chamador confiável, sujeito = processo
do cage na sessão do modo Jogo): os 6 comandos permitidos passam; recusados:
`--operator=root`, `up --exit-node=…`, `zerotier-cli set … allowDefault=1`,
ID com maiúsculas/caractere extra, `join … ; id`, `cat authtoken.secret`,
`bash -c id`, programa trocado; e o comando permitido pedido de fora da
sessão da TV (SSH). Observação de método: `pkcheck` como usuário comum não
pode passar detalhes ("Only trusted callers … can pass details") e por isso
recusa tudo — não é um teste válido da regra.

Para não pedir senha a cada atualização de estado do ZeroTier, a concessão
"Deixar o console gerenciar o ZeroTier" usa o mecanismo do próprio BRP: com a
senha uma vez, o token do serviço é copiado para `~/.zeroTierOneAuthToken`
(0600, escrito pelo usuário, nunca pelo root).

## Login e QR

- O Tailscale é autenticado **na página oficial**, aberta pelo celular a partir
  do QR; o console nunca pede nem vê credenciais da conta.
- Os QR mostram apenas: o link de login que o próprio cliente gerou
  (temporário) e páginas públicas de download. Nenhuma senha, chave ou token
  permanente é codificado.
- Os QR são pretos sobre branco, com zona de silêncio, sem efeito por cima;
  verificados por `zbarimg` (inclusive na tela reduzida a 40 %).

## Testes de recusa (herméticos, `tests/test_remoteplay.py`)

- privilegiado sem senha → nada executa, a interface pede a senha;
- com senha → `sudo -S -k -p "" -- PROGRAMA ARGS`, senha só no stdin;
- programa fora da lista (`/usr/bin/bash`, `bash`) → recusado mesmo com senha;
- Network ID inválido → nenhum comando executa;
- cancelar → nada pendente executa depois.

## Privacidade

Nenhuma telemetria. As capturas de tela feitas no PC de desenvolvimento
mostravam a conta e os dispositivos reais do Tailscale; **não foram
versionadas**.
