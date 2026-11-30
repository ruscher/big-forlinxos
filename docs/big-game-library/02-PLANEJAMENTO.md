# 02 — Planejamento

Princípio: **o motor de identificação existente fica**; o que falta é a camada
de *organização segura no dispositivo* e a experiência em volta dela.

## Etapas e ordem

| Etapa | Entrega | Critério de aceitação verificável |
|---|---|---|
| 1 | Auditoria | [01-AUDITORIA.md](01-AUDITORIA.md) com evidência |
| 2 | Correções da auditoria A1, A2, A4, A5, A7 | Testes que falham antes e passam depois |
| 3 | `organizer.py` + CLI `bigforlinx-game-library`: busca no volume inteiro, confiança, plano, manifesto aprovado, execução com diário, retomada, desfazer | Testes com volumes sintéticos: idempotência, colisão, interrupção no meio, retomada, desfazer com arquivo alterado depois |
| 4 | Lixeira por jogo (conjunto inteiro), com metadados; listar, restaurar, esvaziar | Restaurar um cue+bin devolve os dois ao lugar |
| 5 | Interface no Modo Jogo: Organizar / Revisar / Jogar sem reorganizar / Copiar; progresso real; Desfazer | Navegável só por controle; ação destrutiva nunca com foco inicial |
| 6 | Diagnóstico de falha de execução (Smart Game Repair): BIOS, emulador, núcleo GLES, arquivo danificado, saída voluntária | Encerramento pelo atalho não vira falha |
| 7 | Armazenamento e jogos (página): dispositivos, lixeira, histórico | — |
| 8 | Modo desktop usando o mesmo backend | Nenhuma regra duplicada |
| 9 | Medidas de desempenho reais na placa | [15-BENCHMARKS.md] com números medidos |

## Decisões

- **Mesmo sistema de arquivos = só `rename`.** Organizar dentro do dispositivo
  nunca copia; se origem e destino estiverem em sistemas diferentes, o item é
  recusado (não existe "mover" por cópia+apagar nesta função).
- **Só confiança alta entra no plano padrão.** Média aparece para o usuário
  marcar; desconhecido, incompatível e danificado nunca são movidos.
- **O diário da operação fica no próprio dispositivo** (`.bigforlinx/`), não no
  eMMC: a retomada acontece quando *aquele* dispositivo volta, e o cartão SD
  do sistema não recebe escritas por arquivo movido.
- **Sem SQLite nesta fase.** O plano é por dispositivo e cabe num JSON;
  o cache incremental (Etapa 10 da especificação) fica para depois de medir
  o tempo real de uma busca na placa.
- **Bases externas (No-Intro, Redump, TOSEC):** não embutidas; licença a avaliar.

## Não incluído agora (registrado em STATUS.md)

Conversão para CHD, capas automáticas, backup de saves, migração entre
dispositivos, banco SQLite incremental.
