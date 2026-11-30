# UX 08 — Sistema de movimento

Todas as durações vêm de `qml/Theme.qml` e valem 0 com **Configurações ›
Animações: desligado** (o mesmo interruptor de "movimento reduzido").

| Token | ms | Uso | Curva |
|---|---|---|---|
| `mFocus` | 120 | anel de foco, realce, cor da pílula | linear / OutCubic |
| `mCard` | 170 | card selecionado cresce (0,78 → 1,0) e acende | OutCubic |
| `mCarousel` | 240 | rolagem do carrossel e da fileira de consoles | padrão do ListView |
| `mMenu` | 240 | painéis e menus | OutCubic |
| `mBackdrop` | 420 | fundo: crossfade (420) + assentamento do zoom 1,08 → 1 (672) | OutQuad / OutCubic |
| `mPage` | 280 | transição entre páginas, entrada da Home (escalonada 45 ms por bloco) | OutQuint |
| `mDetail` | 260 | detalhes do jogo reaparecem (opacidade + 14 px) | OutQuint |
| `mLaunch` | 450 | tela "Iniciando…" ao abrir um jogo | OutQuad / OutQuint |

## Regras

1. **Só opacidade e transformações** (`scale`, `x`/`y`, `Translate`): a GPU
   compõe sem refazer layout. Nada de animar `width`/`height` (a referência
   anima, e isso refaz o layout a cada quadro).
2. **Nada entra em fila.** Toda animação disparada por navegação é
   `stop(); start()` a partir do estado atual. Segurar o direcional produz um
   movimento contínuo, e soltar para no lugar certo.
3. **A entrada nunca espera a animação.** As teclas são tratadas na hora; a
   animação só acompanha o estado.
4. **Trocas de fundo em lote.** `Backdrop` adia a troca (`Qt.callLater`) até
   todos os dados do novo item chegarem. Mudar de console troca o fundo
   uma vez, não três.
5. **Sem desfoque por quadro** na Mali-G52. Brilho = retângulo na cor do item
   com opacidade; luz = gradiente radial (`Shape`), desenhado uma vez.
6. **Nada roda escondido.** Enquanto um jogo roda, a janela do launcher fica
   oculta e o Qt para de desenhar. Animações em laço (o "Pressione um botão")
   só rodam enquanto estão visíveis.
