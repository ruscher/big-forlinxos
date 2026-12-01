# Loja, Navegador, controle como mouse e controles virtuais

Recursos de 01/12/2026: o que cada um faz, como foi feito e o que foi medido na OK3576-C.

## Menu principal

São oito cartões: Jogos, Remote Play, **Loja**, **Navegador**, Mídia, Desktop,
Sistema e Configurações. Nos cartões estreitos o título diminui para caber, em vez de ser cortado.

## Jogar do PC › Adicionar PC por endereço

É para o PC que a busca não encontra (outra rede, Tailscale, VPN). Aceita:

- IPv4: `192.168.0.10`;
- IPv6, com ou sem colchetes, inclusive com zona: `fd7a::1`, `[fd7a::1]`, `fe80::1%eth0`;
- o nome do PC;
- a porta, opcional: no campo próprio ou junto do endereço (`192.168.0.10:48010`, `[fd7a::1]:48010`).

O launcher valida o endereço (`remote.parse_host`) e roda
`moonlight-bf pair <endereço> --pin NNNN`. O Moonlight mostra o PIN, que você
digita na página web do Sunshine no PC.

A leitura do `Moonlight.conf` passou a considerar as portas (`manualport`,
`localport` etc.) e o endereço IPv6 de cada PC. Um PC com porta diferente da
padrão é transmitido em `endereço:porta`.

## Ponteiro do mouse

- **Launcher.** A seta é desenhada pelo próprio launcher. Ela some em fade
  depois de 10 s parada e volta na hora quando o mouse mexe.
- **Cursor do cage.** O compositor `cage` desenhava o cursor dele no meio da TV
  para sempre, até um programa receber o ponteiro. Agora o `bigforlinx-session`
  passa ao cage o tema invisível `bigforlinx-hidden`, gerado por
  `tools/mkcursor-hidden.py`. Jogos e o navegador recebem de volta o tema
  normal (`XCURSOR_THEME=default`).
- **Modo Desktop.** O `unclutter` esconde o cursor depois de 10 s. No Xorg não
  existe fade de cursor global; o cursor apenas some.

## Saída de um jogo

Ao fechar um jogo, o launcher volta direto para **Jogos**, no jogo que estava
rodando, venha ele da tela inicial, da busca ou da Loja. Nada do menu do
emulador aparece.

## Jogos › opções (SELECT)

Com um jogo selecionado, **SELECT** (ou Delete, ou clique direito) abre as opções:

- favoritar;
- **mover para a lixeira**: recuperável em Configurações › Armazenamento;
- **apagar permanentemente**: pede confirmação, com "Cancelar" já selecionado.

Para os jogos Linux instalados pela Loja, a opção é **Desinstalar**.

## Configurações › Rescanear biblioteca de jogos

Antes, o botão relia só `~/Jogos`. Jogos de um dispositivo entram na
biblioteca como atalhos, criados apenas quando o dispositivo é conectado.
Então um jogo copiado ou baixado depois num dispositivo que já estava
conectado nunca aparecia. Foi o que aconteceu em 01/12 com
`GAMES/Shadow of the Colossus (USA)/…iso`, extraído de um download.

Agora o botão também procura de novo nos dispositivos conectados
(`MediaMonitor.rescanDevices`):

- Os dispositivos que já têm jogos na biblioteca são vasculhados inteiros, com
  identificação pelo conteúdo, e ganham os atalhos que faltam. No SSD de
  teste isso leva cerca de 2 s; arquivos `.7z` são ignorados.
- Um dispositivo conectado que nunca foi importado volta a mostrar a pergunta
  "Procurar jogos?". Ele não entra na biblioteca sem você pedir.
- No fim aparece "N jogos novos" ou "Nenhum jogo novo encontrado".

## Jogos › Linux

Lista os `.desktop` da categoria `Game` instalados, venham da Loja ou de outra
origem. Ficam de fora:

- emuladores (categoria `Emulator`);
- lançadores e clientes (Steam, Heroic, Lutris, Big Game Mode, Moonlight…);
- entradas ocultas e de terminal.

A lista se atualiza sozinha quando um jogo é instalado ou removido. Os jogos
mostram o próprio ícone, ganham tempo de jogo e favoritos como os de console,
e fecham segurando START por 3 s.

> Limitação medida na placa: o `cage` não tem Xwayland (`xorg-xwayland` não
> está instalado), então um jogo que só roda em X11 não abre no modo jogo.
> Jogos GTK3/4, SDL2 e Qt usam Wayland e funcionam. Instalar `xorg-xwayland`
> resolve, ao custo de mais memória.

## Loja

**Catálogo.** É a categoria "Início › Jogos" do Pamac: componentes AppStream
com a categoria `Game`, lidos do pacote `archlinux-appstream-data` (é o
mapeamento do libpamac). Só entram os pacotes que existem nos repositórios da
placa. Emuladores e lançadores ficam de fora. Medido na placa: **104 jogos**,
lidos em 3,8 s na primeira vez e depois vindos do cache
(`~/.cache/bigforlinx/store.json`).

**Por que sem o Pamac.** O Pamac não é empacotado para aarch64 no Arch Linux
ARM. A Loja usa a mesma fonte de dados e instala com o pacman.

**Seções.** Todos, as subcategorias do AppStream que têm jogos (Ação,
Aventura, Arcade, Tabuleiro, Cartas, Infantis, Lógica, RPG, Tiro, Simulação,
Esportes, Estratégia) e Instalados. X busca.

**Detalhes de cada jogo.** Ícone, resumo e descrição em português quando o
AppStream traduz, captura de tela (só com internet), licença e o **tamanho com
as dependências** (`pacman -Sp` + `pacman -Si`).

**Ícones.** Os do catálogo Arch são JPEG XL, então o pacote `kimageformats`
foi adicionado (4 MB; o `libjxl` já vinha instalado).

**Instalação.**

1. A pede o dispositivo (pendrive, HD, SSD, cartão SD) e mostra o espaço livre.
   Sem dispositivo, não baixa.
2. Os pacotes vão para `<dispositivo>/BigForlinxOS/Loja` (`pacman --cachedir`)
   e o jogo é instalado no sistema.
3. Antes de começar, a Loja confere se há espaço na memória interna (tamanho
   instalado + 300 MB).

**Segurança.**

- `/usr/lib/bigforlinx/store-helper`, executado via `pkexec`, só aceita duas
  operações:
  - `install <pacote> <pasta em /run/media>`: o pacote precisa ser um jogo do
    catálogo e a pasta precisa estar num dispositivo montado;
  - `remove <pacote>`: só um pacote que o próprio helper instalou (lista em
    `/var/lib/bigforlinx/store-installed`).
- `/usr/share/polkit-1/rules.d/50-bigforlinx-store.rules` libera exatamente
  essas duas linhas de comando, só para o usuário `big` na TV (sessão local e
  ativa).
- O pacman 7 baixa como o usuário `alpm`, que não consegue gravar num exFAT do
  usuário. Por isso o helper usa uma cópia do `pacman.conf` sem
  `DownloadUser`. As assinaturas continuam verificadas.
- Como o download é feito pelo root numa pasta do usuário, um link simbólico
  plantado ali (`pacote.part` → um arquivo do sistema) faria o root gravar
  nesse arquivo. Por isso o pacman baixa numa subpasta privada,
  `.bigforlinx-download`:
  - em sistemas de arquivos com links (ext4, btrfs…), ela é do root e tem modo
    `0700`, e um dispositivo que não aceita isso é recusado;
  - FAT/exFAT não têm links simbólicos, então não há o que plantar;
  - links deixados ali são apagados antes do download;
  - a pasta é passada ao pacman como descritor (`/proc/self/fd/N`), não como
    caminho;
  - no fim, os pacotes são movidos para a pasta visível com `rename`, que não
    segue links.

  Testado na placa com um link plantado num ext4: o link foi removido e o
  arquivo alvo ficou intacto.

**Teste na placa (01/12).**

- Campo Minado (`gnome-mines` + `libgee`) baixado no SSD exFAT `GAMES`,
  instalado e listado em Jogos › Linux sozinho.
- Recusas confirmadas para um pacote do sistema (`pacman`) e para a pasta
  interna.
- `pkcheck` no processo da TV: libera `install …/run/media/big/…` e
  `remove pacote`; recusa `/tmp` e argumentos extras.

## Navegador

O Firefox roda com um perfil próprio (`~/.local/share/bigforlinx/browser`),
reescrito a cada abertura (`browser.py`):

- os downloads vão direto para `<dispositivo>/Downloads`, sem diálogo e sem
  "abrir com";
- sem dispositivo, vão para uma pasta somente leitura, então o download falha
  em vez de encher a memória interna;
- o zoom acompanha a altura da tela (1,5× em 1080p, 1× em 720p);
- não há páginas de primeira execução nem "restaurar sessão".

Ao abrir, o launcher pergunta onde salvar e mostra os comandos do controle:

| Controle | Ação |
|---|---|
| analógico esquerdo | ponteiro |
| A / RT | clique |
| LT | clique direito |
| analógico direito | rolagem |
| B | voltar página |
| X | teclado |
| SELECT | barra de endereço + teclado |
| LB / RB | abas |
| START segurado 3 s | fecha o navegador |

## Controle como mouse e teclado virtual (`bigforlinx-padmouse`)

`padmouse.py` cria um mouse e um teclado virtuais (uinput), então funciona no
Xorg e no Wayland. Usa dois perfis:

- **desktop** (iniciado pelo `desktop-session`):
  - A/RT clique esquerdo, B/LT clique direito, R3 clique do meio;
  - X teclado, Y Enter, START Esc;
  - SELECT menu de aplicativos (F12), LB/RB janela anterior/próxima;
  - **HOME** ou **SELECT + START** liga/desliga o mouse, para jogar.
  - O menu do Window Maker ganhou "Teclado virtual" e "Controle como mouse"
    (sinais `SIGUSR2` e `SIGUSR1`).
- **browser**: veja a tabela acima. Ele é iniciado e encerrado junto com o
  Firefox.

O teclado é o do launcher (`OnScreenKeyboard`), com uma camada de acentos
(á à â ã é ê í ó ô õ ú ü ç ñ…). Ele tem dois modos:

- **Ao vivo** (Xorg, estilo Steam Deck): uma faixa no rodapé que nunca recebe
  o foco. Cada tecla é digitada na hora no programa (`xdotool`), com
  LB/RB movendo o cursor do texto.
- **Compor** (modo jogo, cage): o cage dá foco a toda janela nova, então o
  texto é escrito no teclado e digitado no Firefox quando ele fecha (`wtype`).
  O botão ↵ envia com Enter; START envia sem Enter (ou com Enter, na barra de
  endereço).

Sem `xdotool`/`wtype`, digita só letras, números e símbolos que ficam no mesmo
lugar no layout US e no ABNT2.

## Configurações › Controles › Controles virtuais

Mostra os controles criados por software:

- o "gêmeo" Xbox 360 de um controle com botões salvos;
- os jogadores remotos do Sunshine, inclusive o controle **ocioso** que o
  Sunshine mantém de quem saiu (a causa de "o 2º/3º controle não funciona");
- os de outros programas.

Para cada um aparecem **Ativo/Inativo** (usado nos últimos 2 minutos) e a data
do último uso ou da criação. Também aparecem os **botões salvos** de cada
controle, com a data.

Ações:

- **Apagar** um controle:
  - gêmeo: apaga os botões salvos;
  - remoto: encerra a sessão do Sunshine, que libera todos os controles
    remotos de uma vez;
  - de outro programa: reinicia os serviços.
- **Apagar todos e religar**: reinicia `bigforlinx-padmap` e o compartilhamento
  (se estiver ligado). Voltam só os controles realmente conectados, e os
  botões salvos são mantidos.

Aviso mostrado na tela: um controle desconectado e conectado de novo é criado
novamente.

## Pacotes

`bigforlinx-home` passou a levar o helper da Loja, a regra do PolicyKit e
`/usr/bin/bigforlinx-padmouse` (pasta `launcher/system`), para placas já
instaladas receberem tudo pelo pacman. Novos pacotes nos perfis:

- `gaming`: `archlinux-appstream-data`, `kimageformats`, `firefox`, `wtype`;
- `desktop`: `xdotool`, `unclutter`, `libnotify`.
