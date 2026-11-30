# UX 03 — Análise da referência

**Fully Interactive PS5 UI Concept** (CodePen dok92/gOXEPJz, fork de
RaduBratan/mdVXvov). Cópia local analisada:
`~/Downloads/fully-interactive-ps5-ui-concept-interfaces/` (HTML 13 KB, SCSS
33 KB, JS 28 KB).

**Licença:** MIT (aviso de copyright exigido em cópias). **Nenhuma linha
foi copiada**: o Big ForlinxOS é QML, e o comportamento foi reimplementado.
**Nenhum recurso** da referência foi usado: os fundos e as imagens vêm de
`raw.githubusercontent.com/maxym11/ps5-ui-assets` (arte de jogos comerciais) e
os ícones são símbolos da Sony.

## Como cada comportamento foi feito lá, e o que fizemos aqui

| Comportamento | Na referência | No Big ForlinxOS |
|---|---|---|
| Introdução | logo por 3 s (`setTimeout`), depois "aperte o botão" com fade (`reveal 2s`); clique esconde com `hide 1s` | tela de boas-vindas que espera um botão do controle, sem tempo artificial (06-BOOT-EXPERIENCE) |
| Entrada da interface | ~20 classes `*_anim` adicionadas e removidas após 600 ms (animações CSS de 400 ms, `ease-in-out`) | uma animação QML reiniciável por bloco; nada de remover classes por `setTimeout` |
| Abas no topo | pílula `tab_indicator` com `transition: 0.4s` em `left` | pílulas de console: `ListView` com `highlight` animado (240 ms); LB/RB trocam de console |
| Carrossel | Flickity (`selectedAttraction 0.2`, `friction 0.8`: mola) + `reposition()` por 10 quadros após cada `settle` | `ListView` com `StrictlyEnforceRange` e `highlightMoveDuration`: o próprio Qt faz o movimento, sem laço de `requestAnimationFrame` |
| Card selecionado | cresce de 200 para 300 px (`transition 0.2s` em width/height/margin) e ganha um "brilho" (a capa desfocada atrás, `filter: blur(12px)`) | `scale` 0,78 → 1,0 (170 ms, OutCubic): só transformação, sem reflow; brilho = retângulo na cor do jogo (sem blur por quadro) |
| Troca de jogo | troca `background-image` + `background-size` 110% → 100% em 400 ms; detalhes reanimados | fundo com **crossfade real** entre duas camadas (a referência troca a imagem de uma vez) + assentamento 1,08 → 1,0; detalhes reaparecem (260 ms) |
| Legibilidade | gradiente `0deg` preto 15% → transparente | gradientes da esquerda (detalhes) e de baixo (carrossel) |
| Fundo animado | ícones SVG aleatórios reiniciados em `animationend` | não adotado: custo contínuo de GPU sem informação nova |
| Relógio | `setTimeout` a cada 6 s | já existia (TopBar) |
| Controle | **inexistente** (só mouse/clique) | tudo por controle, com o mouse ainda funcionando |

## Problemas da referência que não foram herdados

- Animações acumulam: cada troca adiciona classes e um `setTimeout` de 400 ms; trocas rápidas deixam estados intermediários. Aqui toda animação é `stop(); start()`.
- `reposition()` roda por 10 quadros a cada troca (custo de CPU). Aqui o movimento é declarativo.
- Imagens de 1920 px carregadas da internet a cada troca. Aqui só há arte local (a capa do usuário ou uma gerada), com o fundo em meia resolução.
