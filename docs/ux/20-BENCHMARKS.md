# UX 20 — Medições

## Interface (29/11/2026, OK3576-C, 1920×1080, Panfrost, Xorg)

Medidor embutido: `BIGFORLINX_FPS=1` registra o intervalo entre quadros
apresentados (`frameSwapped`) e imprime um resumo ao sair;
`BIGFORLINX_FPS_TRACE=1` lista *quando* ocorreram os quadros lentos. O Qt só
desenha quando algo muda: intervalos acima de 100 ms são ociosidade, não
lentidão. Roteiro: biblioteca real de 14 jogos, mesma sequência de 21 teclas
(Jogos, carrossel, troca de console, voltar, Home), HOME isolada.

| Versão | Modo | Mediana | p95 | Pior | > 33 ms | Pico PSS |
|---|---|---|---|---|---|---|
| antes (4eb249e) | tela cheia | 16,8–17,0 ms (59–60 fps) | 33,6–34,1 ms | 41–87 ms | 11–14 de ~91 (12–15%) | — |
| depois | tela cheia | 16,8 ms (60 fps) | 34,0–34,4 ms | 78–100 ms | 17–31 de ~190 (9–16%) | — |
| antes | janela | 33,1 ms (30 fps) | 33,9–34,5 ms | 34–40 ms | 20–21 de ~72 | 177–185 MiB |
| depois | janela | 33,3 ms (30 fps) | 36–41 ms | 77–81 ms | 44–53 de ~128 | 191–192 MiB |

Leitura:
- **60 fps de mediana em tela cheia** nas duas versões; a nova anima o
  dobro de quadros com proporção de quadros lentos equivalente.
- Em **janela** no Xorg as duas ficam em 30 fps também a 720p: é a
  apresentação por cópia (sem *page flip*), não a GPU. O launcher roda em
  tela cheia (cage no modo Jogo).
- **Picos isolados de 60–100 ms** aparecem nas duas versões, na criação de
  páginas e na primeira troca de console. Experimentos que **não** os
  eliminaram: sem o fundo dinâmico, sem os textos gigantes, `Shape`
  assíncrona e pré-aquecimento da segunda camada (mantidos por não piorarem).
  Pendente: perfil com `QSG_RENDER_TIMING` no cage.
- **RAM:** +7 a 14 MiB (pico ~191 MiB), dentro da meta de 100–200 MiB.

## Jogos (mesmo dia, comando idêntico ao do launcher)

| Jogo | Emulador | Memória em uso | Fecha com o QUIT do launcher |
|---|---|---|---|
| Shenmue (DC, CHD + m3u) | Flycast GLES | ~390 MiB (shmem da GPU 199 MiB) | sim, memória toda devolvida |
| Action Replay NFSU2 (PS2) | Play! GLES | ~760 MiB (shmem 530 MiB: buffer de 8192×8192) | **não**: o runner usa SIGKILL após ~8 s |

## Armadilhas de medição encontradas

- `QScreen::grabWindow` de uma janela OpenGL em tela cheia no Xorg devolve um
  quadro antigo: as capturas pareciam "animações congeladas". Use
  `import -window root` (captura do servidor X) na placa.
- Um script de teste que matava só o subshell (`coproc` + `kill`) deixou
  RetroArchs órfãos segurando memória da GPU até a placa travar e o watchdog
  reiniciá-la. Teste com o PID do próprio processo (`exec`) e confira que ele
  terminou.
- Uma janela de diálogo do desktop por cima da janela em tela cheia faz o Qt
  apresentar poucos quadros. Meça sem diálogos abertos.
