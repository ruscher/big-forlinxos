# UX 21 — Bugs encontrados e corrigidos

| # | Sintoma | Causa | Correção | Verificação |
|---|---|---|---|---|
| 1 | A lista de jogos não acompanhava o console selecionado | `Connections` atribuía `currentGames`, quebrando o binding na primeira mudança da biblioteca | binding que relê `home.gameCount`; na tela nova, uma única FocusScope trata as teclas | reproduzido em Xvfb (favoritar e navegar), antes e depois |
| 2 | Abrir Mídia congelava a interface (minutos com um HD de 2 TB) | varredura recursiva de todos os discos montados, na thread da interface | só as pastas de mídia + topo do disco, limite de 20 000 entradas | `tests/test_launcher.py::MediaScanTests`; a página abre em ~2 s |
| 3 | Os testes viam os discos reais do PC | `app.py` lia `/run/media` direto | usa `media.MEDIA_ROOT` (`BIGFORLINX_MEDIA_ROOT`) | captura em Xvfb sem arquivos do PC |
| 4 | B (voltar), Guide (Home) e START (menu) não respondiam com a janela inativa | `Shortcut` no contexto padrão (`WindowShortcut`) exige a janela ativa | `context: Qt.ApplicationShortcut` (o launcher é a única janela da sessão) | Esc e Menu simulados em Xvfb: voltaram a funcionar |
| 5 | O fundo trocava com a cor e a marca d'água do item anterior | `onKeyChanged` disparava antes dos outros bindings | troca adiada com `Qt.callLater` (uma por lote) | captura: GBA com "GAME" |
| 6 | Tema claro: pílula e botão Jogar invisíveis; alto contraste com fundo decorativo | cores fixas (`#ffffff`) | cores de `Theme.text`/`Theme.bg`; sem fundo dinâmico no alto contraste | capturas nos temas claro e alto contraste |
| 7 | Dois `Component.onCompleted` no `Main.qml` | erro meu durante a implementação | unificados | carga sem erros de QML |
