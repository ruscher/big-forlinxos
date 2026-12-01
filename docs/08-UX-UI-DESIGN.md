# 08 — UX/UI: Big ForlinxOS Home

## Princípios

1. **Controle primeiro.** Tudo se faz com D-pad, A e B. Teclado, mouse e toque
   funcionam por cima, nunca são exigidos.
2. **Legível a 3 metros.** O layout é desenhado para 1920×1080 e escala de
   800×480 a 4K com `Theme.px()`. A escala do usuário vai de 70 % a 150 %.
3. **Honestidade.** Só aparecem dados reais. Um emulador ausente diz qual
   pacote instalar, um sensor inexistente diz "indisponível", e a página
   Sistema mostra se a VPU está de fato decodificando.
4. **Custo zero em segundo plano.** Quando um jogo abre, o launcher se esconde,
   para de desenhar e para de consultar o sistema.

## Identidade visual

- **Marca:** "F" geométrico em cinza metálico e ciano → azul sobre um hexágono
  preto (`branding/logo.png`, 30/11/2026). Usado no launcher (barra superior,
  boas-vindas, primeiro uso), no ícone do sistema (hicolor 32–512 px) e no README.
- **Wallpaper:** colmeia de hexágonos metálicos com a marca ao centro
  (`branding/wallpaper-wide.png`, original 3:1). O launcher usa o recorte central
  16:9 em 1920×1080 (`wallpaper.jpg`): a TV corta as laterais de qualquer forma e
  o JPEG decodifica rápido na placa; o desktop usa o mesmo recorte.
- **Tipografia:** Inter (interface) e JetBrains Mono (números e tema retrô).
- **Ícones:** conjunto próprio de traço uniforme, 48×48, em branco, tingido por
  `MultiEffect`.
- **Sons:** três sons sintetizados (mover, selecionar, voltar). São opcionais e
  ficam desligados até o usuário ativar; o QtMultimedia só carrega quando estão
  ligados.

## Temas

| Tema | Fundo | Destaque | Uso |
|---|---|---|---|
| Escuro (padrão) | #070b16 + wallpaper | ciano / violeta | TV, ambiente escuro |
| Claro | #e9eef8 | azul #0062ff | ambiente claro |
| Gamer | quase preto | verde neon / magenta | estilo console |
| Retrô | marrom quente | âmbar CRT, fonte mono | nostalgia |
| Alto contraste | preto | amarelo, foco de 6 px | acessibilidade |

## Navegação

| Controle | Teclado | Ação |
|---|---|---|
| D-pad / analógico | setas | mover (repete ao segurar: 400 ms, depois 110 ms) |
| A / Cruz | Enter | abrir / jogar |
| B / Círculo | Esc | voltar |
| Y (oeste) | F2 | favoritar |
| X (norte) | F3 | buscar / apagar |
| LB / RB | PgUp / PgDn | trocar de seção |
| Start | Menu | menu rápido (Desktop, reiniciar, desligar) |
| Home / PS / Guide | Home | voltar ao início |
| START por 3 s, ou SELECT+START ou HOME por 1 s, **durante o jogo** | — | fechar o jogo e voltar (START sozinho é o que todo cliente tem: no Xbox, o botão guia é do console e o SELECT abre o menu do Moonlight) |

A barra inferior mostra, em cada tela, quais botões valem ali.

## Telas (capturas reais, geradas por `tools/ui-screenshot.sh`)

| Início | Jogos |
|---|---|
| ![Início](img/home-pt_BR.jpg) | ![Jogos](img/jogos-pt_BR.jpg) |
| **Remote Play** | **Tema claro** |
| ![Remote Play](img/remoteplay-pt_BR.png) | ![Claro](img/tema-claro-pt_BR.jpg) |

Tema retrô a 800×480 (tela DSI de 7"):

![Retrô 800x480](img/retro-800x480-pt_BR.png)

As capturas usam arquivos vazios de teste (`tests/fixtures/home`), não jogos
reais.

## Testes de interface

`tools/ui-screenshot.sh out.png "Right,Return" <tema> <WxH> [fixture]` sobe o
launcher num X virtual (Xvfb), com HOME isolado. O script simula as teclas,
salva a imagem e falha se a captura não for gerada. Os logs do Qt vão para o
stderr (`QT_FORCE_STDERR_LOGGING=1`): foi assim que apareceram e foram
corrigidos dois bugs que não davam erro visível ([30-PROGRESS](30-PROGRESS.md)).

## Pendências

- validação no hardware (Panfrost), com medição de FPS da interface (meta: 60
  estáveis em 1080p) e de memória (meta: launcher < 120 MiB);
- capas de jogos opcionais (scraping off-line a partir de pacotes de mídia do
  usuário);
- tradução para outros idiomas (a estrutura `.ts` já existe).
