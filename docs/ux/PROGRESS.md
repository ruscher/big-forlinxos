# UX — Progresso da reformulação da interface

Plano: o prompt mestre de 29/11/2026 (26 seções). Os documentos ficam em
`docs/ux/` porque `docs/00…30` já numeram o projeto do sistema. Cada documento
é criado quando a etapa tem conteúdo real. **Nada em `docs/` é usado em
produção.**

**Decisão de arquitetura:** manter Qt/QML (Qt Quick sobre OpenGL ES no
Panfrost) e evoluir o launcher existente. HTML/CSS exigiria um navegador
(Chromium/Electron: centenas de MB) numa placa de 2 GB, e a interface atual
já tem tokens, temas, escala, controle e testes.

| Etapa | Situação | Documento |
|---|---|---|
| 1 Auditoria | feita | [01-AUDIT](01-AUDIT.md) |
| 2 Referência | feita | [03-REFERENCE-ANALYSIS](03-REFERENCE-ANALYSIS.md) |
| 3 Arquitetura | decidida (acima) | — |
| 4 Design System | tokens de movimento acrescentados aos existentes | [08-MOTION-DESIGN](08-MOTION-DESIGN.md) |
| 6 Introdução | tela de boas-vindas com logo animado, detecção de controles; desligável | `WelcomeOverlay.qml` |
| 7/10 Biblioteca | pílulas de console, fundo dinâmico, detalhes, carrossel, capas do usuário, tela "Iniciando…", memória de seleção | `GamesPage.qml`, `Backdrop.qml`, `CoverCard.qml` |
| 8 Animações | sistema de tokens; entrada escalonada da Home | [08-MOTION-DESIGN](08-MOTION-DESIGN.md) |
| 9 Controles | avisos de controle conectado/desconectado; B/Guide/START funcionam com a janela inativa | `Main.qml`, [21-BUGS-AND-FIXES](21-BUGS-AND-FIXES.md) |
| 12 Central de controle | painel lateral (START): controles, rede, temperatura, CPU/memória, volume (PipeWire), Desktop, reiniciar, desligar | `ControlCenter.qml` |
| 14 Smart RGB | **sem hardware RGB** na placa (só `green:heartbeat`) | [01-AUDIT](01-AUDIT.md) |
| 16 Desempenho | medido na placa: 60 fps de mediana em tela cheia, +7–14 MiB; picos isolados pendentes | [20-BENCHMARKS](20-BENCHMARKS.md) |
| 17 Bugs | 7 corrigidos nesta etapa | [21-BUGS-AND-FIXES](21-BUGS-AND-FIXES.md) |
| 5, 11, 13, 15, 18–20 | não iniciadas | — |
