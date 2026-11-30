# 08 — Smart Game Repair

Quando um jogo não abre, o launcher diz **por quê** e oferece **só o que se
aplica**, com a correção primeiro. Código: `repair.py`, `RepairPrompt.qml`,
`Home._diagnose/repairAction` (`app.py`).

## Evidências

| Fonte | Como |
|---|---|
| Log do emulador | RetroArch roda com `--verbose`; o `Runner` guarda as últimas 300 linhas (stdout+stderr) e continua copiando tudo para o log da sessão |
| Código de saída e tempo | `Runner.finished` |
| Saída voluntária | `Runner.user_quit`: o atalho de saída / `Runner.stop()` |
| Arquivos do jogo | `importer.damage` (vazio, truncado, ilegível, zip corrompido, faixas faltando) |
| Dispositivo | o arquivo (o destino do atalho) existe? |

## Regras (ordem)

1. Saída voluntária → **não é falha**.
2. Arquivo inacessível → `device-gone` (também avisado **antes** de abrir).
3. Linha do log que casa com uma regra → o motivo (`core-files`, `gl-desktop`,
   `core-missing`, `bios`, `memory`, `io`, `video`, `load-failed`).
   Se o jogo rodou 60 s ou mais, o aviso não conta (núcleo com BIOS própria).
4. Sem evidência no log: rodou 20 s ou mais → funcionou; caiu por sinal →
   `crashed`; código ≠ 0 → `failed`; saiu com 0 em menos de 5 s → `failed`.
5. `load-failed`/`failed`/`crashed`/`io` só viram `damaged:<motivo>` quando o
   **arquivo** prova o dano.

Problemas de configuração (`SETUP`) **nunca** oferecem lixeira ou exclusão:
o arquivo do jogo está bom.

## Respostas

| Ação | Quando |
|---|---|
| Tentar corrigir automaticamente | `core-files` (liga os arquivos de dados empacotados) |
| Tentar novamente | sempre, menos dispositivo ausente |
| Testar outro emulador | há mais de um emulador instalado e o motivo é do núcleo |
| Ver detalhes | sempre (últimas 40 linhas do log) |
| Manter e voltar | sempre (B) |
| Ocultar da biblioteca | sempre, menos dispositivo ausente |
| Mover para a lixeira / Excluir permanentemente | só para jogo danificado ou falha sem causa de configuração; excluir pede confirmação com **Cancelar** focado |

A biblioteca guarda `problem`, `problem_emulator` e a data do arquivo do
emulador (`problem_stamp`): uma atualização do emulador dá nova chance;
`worked` marca jogos que já rodaram (os demais aparecem como "não testados").

## Casos reais resolvidos

| Caso | Causa | Correção |
|---|---|---|
| GameCube/Wii parava em "Core file codehandler.bin missing!" | o `libretro-dolphin` do ALARM não traz `Data/Sys` | pacote `bigforlinx-dolphin-sys` (mesmo commit do núcleo; GPL, fontes Apache-2.0) + link automático em `~/Jogos/bios/dolphin-emu/Sys` antes de iniciar o núcleo |
| Double Dragon não aparecia | conjunto MAME descompactado (`ddragon/`) | organização oferece "compactar em .zip" (arquivo novo; a pasta fica) |
