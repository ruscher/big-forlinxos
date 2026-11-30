# Remote Play 24 — Segurança e privacidade

## Privilégios no modo Jogo

O Big Remote Play executa poucos comandos como root via `pkexec` (ligar/desligar
`tailscaled`/`zerotier-one` pelo helper `vpn-service-helper.sh`; `tailscale set
--operator`; `zerotier-cli join/leave/listnetworks`; leitura única do token do
ZeroTier). No modo Jogo (cage) **não há agente do PolicyKit** para pedir a
senha, então esses comandos falhariam.

**Decisão:** o launcher pede a **senha do administrador** no teclado da TV e
executa o *mesmo argv* com `sudo -S -k`, a senha pelo stdin (nunca na linha de
comando, que é legível em `/proc`). `PrivilegedRunner` aceita só os programas
que o BRP usa (`PRIVILEGED_PROGRAMS`); qualquer outro é recusado mesmo com a
senha. A senha fica na memória só durante a operação e é apagada em seguida.
Cancelar a tela da senha descarta a ação pendente.

**Alternativa considerada e não instalada:** uma regra do PolicyKit que
liberasse esses comandos exatos *sem senha* para o usuário na sessão local
ativa. Ela foi recusada pela política de segurança desta sessão de
desenvolvimento por reduzir a autorização do aparelho; a escolha entre
conveniência (sem senha) e consentimento (com senha) é do dono do projeto.
O texto da regra está registrado no histórico desta decisão, não no overlay.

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
