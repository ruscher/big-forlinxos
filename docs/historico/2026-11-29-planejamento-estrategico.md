# Planejamento estratégico — Big ForlinxOS

**Data da auditoria:** 29/11/2026 · **Commit auditado:** `e8ac2da` · **Hardware:** OK3576-C (placa em 192.168.0.155, kernel 7.3.6, imagem de desenvolvimento)
**Substitui:** [2026-11-28-planejamento-sistema-de-fabrica.md](2026-11-28-planejamento-sistema-de-fabrica.md) (auditoria do Buildroot de fábrica, antes do Big ForlinxOS existir).

Convenção usada em todo o documento: **[F]** fato verificado (comando, medição ou leitura de código citados), **[H]** hipótese a confirmar, **[O]** opinião/recomendação.

---

## 1. Resumo executivo

O Big ForlinxOS saiu do zero para um sistema que **inicia em 7,3 s (kernel + userspace), roda jogos de 8 consoles, faz Remote Play com decodificação por hardware e tem uma interface de TV própria**, em 38 commits [F]. A engenharia de baixo nível (DTB mainline, cadeia de boot, recuperação por MaskROM, VPU, HDMI) é o ponto mais forte do projeto e foi feita com rigor raro, documentando evidências.

O que impede o projeto de virar produto **não é falta de recursos, é falta de rede de segurança**:

1. **Nada foi publicado.** O branch remoto não existe (`main...origin/main [gone]`). Os 38 commits e o backup de 1,6 GB da eMMC (única cópia do firmware de fábrica) estão num único disco [F]. A CI, desenhada com cuidado, **nunca rodou** — e hoje **falharia** (4 erros do ruff, 1 aviso do shellcheck) [F].
2. **O rollback de kernel nunca foi testado no hardware** [F: `docs/30-PROGRESS.md:19`]. Numa base *rolling* (Arch), o kernel é atualizado com frequência; um kernel ruim hoje significa MaskROM.
3. **A base rolling já quebrou o produto uma vez sem ninguém perceber**: Dreamcast e PS2 "instalados" não abriam nenhum jogo (cores GL × RetroArch GLES) [F]. Sem testes no hardware a cada atualização, isso se repetirá.
4. **A placa recebe o launcher por cópia manual**, fora do pacman [F]: não há como atualizar aparelhos, e a placa já diverge do repositório (`edid-fallback`, `display.conf`) [F].

**Recomendação principal [O]:** antes de qualquer recurso novo, transformar o projeto em algo que *não pode regredir em silêncio*: publicar, CI verde, empacotar tudo, atualizações escalonadas com teste automático no hardware, rollback provado. Isso custa ~2 semanas e multiplica o valor de todo o resto.

---

## 2. Objetivos do projeto (como declarados)

Console de mesa aberto para a OK3576-C: modo Jogo 100 % por controle, emulação local, Remote Play do PC pela VPU, mídia acelerada e desktop leve, sobre Arch Linux ARM e kernel mainline, sem patches de kernel próprios ([00-MASTER-PLAN](../00-MASTER-PLAN.md)).

## 3. Metodologia

| Fonte | O que foi feito |
|---|---|
| Repositório | leitura de `docs/` (14 documentos), `build/`, `rootfs/overlay/`, `packages/`, `launcher/` (3 721 linhas Python, 3 596 QML), CI; `git log` (38 commits), branches e remoto |
| Ferramentas | `ruff`, `shellcheck`, `qmllint` (Qt 6.12), `coverage` + `pytest` (41 testes), mesma seleção de arquivos da CI |
| Placa (ao vivo) | portas abertas, `nft list ruleset`, `sshd -T`, `sudo -l`, unidades com falha, erros do journal, RTC, atualizações, disco, partições, estado do boot |
| Medições desta sessão | FPS/tempo de quadro da interface antes/depois ([ux/20-BENCHMARKS](../ux/20-BENCHMARKS.md)), memória de jogos, testes de cada jogo do SSD do usuário |
| Pesquisa externa | suporte ao RK3576 em Batocera e Armbian (fontes na seção 12) |

**Limitações:** sem acesso ao GitHub (gh não autenticado; não há issues/PRs a ler); sem teste de longa duração nem de carga térmica; sem segundo monitor/TV para o problema do EDID; modo Jogo (cage) não medido nesta auditoria — as medições de interface foram feitas no Xorg em tela cheia.

---

## 4. Diagnóstico do estado atual

### 4.1 Pontos fortes [F]

- **Boot e recuperação** de nível profissional: U-Boot mainline encadeado, trial/fallback escrito, pendrive de resgate, restauração de GPT por MaskROM, backup verificado por SHA-256 nos dois lados ([02](../02-BACKUP-RECOVERY.md)).
- **Aceleração real**: Panfrost (glmark2 726), HEVC 1080p60 pela VPU no Remote Play, HDMI resolvido (VOP herdado do U-Boot), 7,3 s de boot.
- **Segurança de base correta e verificada na placa**: SSH só por chave (`sshd -T`: `PasswordAuthentication no`, `AuthenticationMethods publickey`, `MaxAuthTries 3`), root bloqueado, nftables default-drop carregado (só 22/tcp, 5353/udp, 546/udp, ICMP), assistente de primeiro uso sem senha padrão, mídia montada `nosuid,nodev,noexec`.
- **Honestidade técnica**: a documentação separa medido de esperado; a interface diz por que um jogo não roda.
- **Importador de jogos** robusto e bem testado (85 % de cobertura): identifica por pasta, conteúdo e extensão, MAME por banco de dados, discos danificados, sistemas sem emulador.
- **Interface** com tokens, 5 temas (inclui alto contraste), escala 800×480–4K, 60 fps de mediana em tela cheia a 1080p, pt_BR completo.

### 4.2 Pontos fracos [F]

| # | Fraqueza | Evidência |
|---|---|---|
| W1 | Código e backup sem cópia externa; CI nunca executada | `git status -sb` → `[gone]`; `backup/` (1,6 GB) ignorado pelo git e só neste PC |
| W2 | CI vermelha | `ruff`: `app.py:416` PLW1510, `importer.py:864` SIM102, `importer.py:891` e `tests/test_launcher.py:200` I001; `shellcheck`: `tools/flash-boot-maskrom.sh:24` SC2034 |
| W3 | Rollback de kernel não validado | `docs/30-PROGRESS.md:19`; `bigforlinx-boot status` → `trial state: IDLE`, nunca exercitado |
| W4 | Launcher e overlay fora do pacman | deploy por cópia (`build/mkrootfs.sh:101-104`); `edid-fallback` e `display.conf` diferem entre placa e repositório |
| W5 | Atualizações rolling sem portão de qualidade | Flycast/Play! do ALARM incompatíveis com o RetroArch do ALARM; nenhum teste os pegou |
| W6 | Testes fracos onde o usuário sente | cobertura: `runner.py` 30 %, `gamepad.py` 19 %, `media_prompt.py` 0 %, `app.py` 29 % (total 55 %) |
| W7 | 391 avisos do qmllint | 378 `[unqualified]` (contexto via `setContextProperty`), 6 `[missing-property]`, 4 `[id-shadows-member]` |
| W8 | RTC sem hora válida | `timedatectl` → `RTC time: n/a`; `hwclock -r` falha; journal: `rtc-rx8010 7-0032: hctosys: unable to read the hardware clock` |
| W9 | Documentação contraditória | `00-MASTER-PLAN` ("boot mainline ainda não validado"; "PanVK/Vulkan para emuladores") × realidade (boot validado; panvk recusa a Mali-G52) |
| W10 | Imagem de desenvolvimento em uso diário | `/etc/sudoers.d/90-bigforlinx-dev` → `big` com `NOPASSWD: ALL` |

### 4.3 Problemas e bugs identificados

| ID | Problema | Evidência | Gravidade |
|---|---|---|---|
| B1 | Dois dispositivos com o mesmo rótulo são montados no **mesmo diretório**: o segundo encobre o primeiro e os links da biblioteca passam a apontar para o disco errado | `media-mount`: ponto = rótulo; sem verificação de ponto ocupado | P1 |
| B2 | O Play! (PS2) não encerra com o `QUIT` do RetroArch; o runner precisa de SIGKILL (~8 s), sem salvar o cartão de memória de forma limpa | [ux/20-BENCHMARKS](../ux/20-BENCHMARKS.md) | P2 |
| B3 | `gaming.log` sobrescrito a cada sessão: o log do travamento anterior se perde | `bigforlinx-session` (`>"$logdir/gaming.log"`) | P2 |
| B4 | Picos isolados de 60–100 ms na interface (criação de páginas, troca de console) | [ux/20-BENCHMARKS](../ux/20-BENCHMARKS.md) | P2 |
| B5 | 17 erros `dwhdmiqp i2c read error` por boot (EDID pelo DDC) | journal; pendência antiga | P2 |
| B6 | Erros repetidos do slot SD (hardware defeituoso nesta unidade) poluem o journal | `mmc1: Timeout sending command` ×8 | P3 |
| B7 | `nftables.service` aparece "inactive (dead)" embora as regras estejam carregadas: confunde diagnóstico | `systemctl status nftables` | P4 |
| B8 | Proteção contra loop de sessão volta ao modo Jogo se o perfil Desktop não estiver instalado | `bigforlinx-session` | P3 |
| B9 | Outros cores 3D podem ter o mesmo problema GL × GLES (Mupen64Plus-Next, ParaLLEl, Beetle PSX HW, DuckStation, Dolphin, Kronos) | não verificados [H] | P1 |

### 4.4 Dívidas técnicas

- `setContextProperty` em vez de tipos QML registrados (impede `qmlcachegen`/compilação AOT e a verificação estática) [F].
- `Theme.qml` com `pragma Singleton` mas não declarado no `qmldir` [F: qmllint].
- Launcher sem pacote; overlay sem pacote; local repo sem assinatura nem hospedagem [F].
- Cache do pacman com 1,3 GB numa eMMC 73 % cheia, sem `paccache` [F].
- Teste de interface só em Xvfb (renderização por software); nada roda na GPU real automaticamente [F].

### 4.5 Pontos cegos (o que não está sendo olhado)

| Perspectiva | O que sentiria falta / onde tropeçaria |
|---|---|
| **Mantenedor** | *bus factor* 1: tudo num só PC, sem publicação, sem CI ativa. Uma falha de disco apaga o projeto. |
| **Usuário diário** | Não há como atualizar o aparelho sem SSH; atualização do Arch pode quebrar jogos sem aviso (já aconteceu). |
| **Usuário iniciante** | Sem guia de usuário; sem capas (a biblioteca parece vazia de identidade); o "Desktop" é uma saída técnica no meio da Home. |
| **Usuário avançado** | Sem configuração por jogo (emulador, shader, resolução interna); sem forma de importar coleções com mídia de Batocera/EmulationStation (`gamelist.xml`, `images/`). |
| **Hardware limitado** | A meta era 150–250 MiB; o modo Jogo usa ~325 MiB. Ok com 2 GB, mas é a barreira para placas de 1 GB. |
| **Pessoa com deficiência** | Alto contraste e escala existem; faltam tamanho de fonte independente, legendas para sons, redução de movimento separada das animações, leitor de tela. |
| **Especialista em segurança** | Pacotes próprios sem assinatura; nenhuma verificação de integridade do launcher instalado; a imagem de uso diário tem `NOPASSWD: ALL`. |
| **Especialista em desempenho** | Nunca houve teste de carga contínua (térmica, *throttling*) nem de 72 h. O critério de 0.3 ("1080p60 estável por 30 min") não tem medição registrada. |
| **Novo colaborador** | Não há `CONTRIBUTING`, guia de desenvolvimento nem documentação em inglês; o build exige uma placa ARM. |
| **Quem acaba de conhecer** | O README mostra ambição, não o que funciona hoje; não existe uma imagem para baixar e gravar. |
| **Designer** | Só 4 das 9 telas seguem a nova linguagem visual; Remote Play, Mídia, Sistema e Configurações ainda são listas técnicas. |
| **Hardware desta unidade** | RTC sem hora (bateria?), slot SD morto, sem Wi-Fi/BT: problemas físicos que um usuário atribuiria ao software. |

### 4.6 Análise de riscos

| Risco | Probabilidade | Impacto | Mitigação |
|---|---|---|---|
| Perda do disco do PC (código + backup de fábrica) | baixa | **catastrófico** | T01, T02 |
| Kernel do Arch quebra o boot | média | alto (MaskROM) | T03, T09 |
| Atualização do Arch quebra cores/RetroArch | **alta** (já ocorreu) | médio | T09, T12 |
| Superaquecimento em sessões longas | média [H] | alto | T11 |
| Desgaste da eMMC | baixa (zram, journal limitado) | alto | monitorar (T16) |
| Concorrência (Batocera já tem imagem RK3576) | certa | médio | diferenciais (seção 6) |
| Confusão de licenças em capas/metadados de terceiros | média se houver *scraper* | médio | T31 só lê mídia do usuário |

---

## 5. Avaliação de maturidade (0–10)

| Categoria | Nota | Justificativa e evidência | Para chegar a 10 |
|---|---|---|---|
| Arquitetura | **7** | Camadas claras (boot → Arch → sessão → launcher → apps); decisões documentadas; `board/` isolado | pacotes para tudo; contrato QML tipado; A/B ou rollback de sistema |
| Qualidade de código | **6** | Código legível e comentado; ruff vermelho (4), qmllint 391, 55 % de cobertura | CI verde obrigatória; qmllint sem `[missing-property]`; tipos registrados |
| Desempenho | **6** | Boot 7,3 s; UI 60 fps de mediana (tela cheia); picos de 60–100 ms; boot → SSH 28 s | p95 < 20 ms; zero quadros > 50 ms; boot → UI ≤ 15 s medidos no cage |
| Estabilidade | **5** | Sessão com proteção contra loop; watchdog; **rollback nunca testado**; sem teste longo; reboot por OOM causado por teste | rollback provado 20×; teste de 72 h; monitor de processos órfãos |
| Segurança | **7** | Linha de base verificada na placa; primeiro uso bem desenhado; pacotes sem assinatura; imagem dev em uso | repositório assinado; imagem de produção; verificação de integridade |
| Privacidade | **8** | Nenhuma telemetria; tudo offline; nada enviado sem ação do usuário [F: leitura do código] | política escrita; modo convidado |
| UX/UI | **6** | Biblioteca, boas-vindas e central novas e medidas; 5 telas antigas; sem capas | linguagem única em todas as telas; capas do usuário importadas |
| Acessibilidade | **4** | Alto contraste, escala, animações desligáveis, tudo por controle | fonte independente, movimento reduzido, legendas, testes com usuários |
| Funcionalidades | **6** | Emulação (8 consoles validados), Remote Play, mídia, desktop | por jogo, saves, CEC, WoL, atualização pela interface |
| Compatibilidade | **5** | 1 placa; 14 jogos validados; outros cores 3D não verificados | matriz medida por core; 2ª placa RK3576 |
| Escalabilidade | **4** | Biblioteca em JSON reescrito a cada mudança; sem paginação; não medido com 5 000 jogos | benchmark com 10 000 entradas |
| Documentação | **6** | Muito detalhada e honesta (pt_BR); contradições; sem guia do usuário nem inglês | guia de usuário, inglês, docs geradas da CI |
| Testes | **5** | 41 testes bons no domínio; nada de hardware automatizado | testes de runner/gamepad; "smoke test" de cores na placa |
| Automação | **3** | CI escrita, nunca executada; deploy manual | CI verde + build aarch64 + publicação de imagens |
| Manutenibilidade | **6** | Código modular, comentado; *bus factor* 1 | contribuidores, CONTRIBUTING, pacotes |
| Inovação | **7** | Emulação + Remote Play num só lugar; importação inteligente; honestidade de compatibilidade | "jogue pelo PC" automático (T40) |
| Experiência geral | **6** | Boa demonstração; ainda exige SSH para manutenção | zero terminal em todo o ciclo de vida |
| Preparação para produção | **3** | Sem imagem publicada, sem atualização, rollback não provado | imagem assinada, atualizações escalonadas, 72 h |
| Sustentabilidade | **4** | Excelente base técnica; não publicado, uma pessoa | comunidade, upstream do DTS, releases |

---

## 6. Comparação com outras soluções

| | Batocera (RK3576: RG Vita Pro) | Armbian (RK3576) | ROCKNIX / Knulli | **Big ForlinxOS** |
|---|---|---|---|---|
| Base | Buildroot, imagem imutável | Debian/Ubuntu | Buildroot/LibreELEC | Arch Linux ARM (rolling) |
| Kernel | BSP/mainline por dispositivo | mainline/edge (7.4 em rebase) | mainline | mainline 7.3 + DTB próprio |
| Interface | EmulationStation | — (genérico) | EmulationStation | launcher próprio QML |
| *Scraping*/capas | **completo** | — | completo | só capas do usuário |
| Remote Play integrado | Moonlight como "sistema" | — | parcial | **integrado, VPU, perfis** |
| Atualização | imagem inteira, simples | apt | imagem | pacman (sem portão de qualidade) |
| Desktop | não | sim | não | **sim (Window Maker)** |
| Honestidade de compatibilidade | wiki | — | — | **na própria interface** |

[O] Aprender: o *scraping* e o `gamelist.xml` do Batocera (formato de fato do ecossistema), a atualização por imagem (simplicidade), as correções RK3576 do Armbian (HDMI áudio 16 bits, CAN-FD, NPU "rocket"). Superar: a integração emulação + streaming e um sistema que diz a verdade. Evitar: depender de *scrapers* online como requisito.

---

## 7. Opinião profissional

1. **Estratégia:** "nada regride em silêncio" primeiro (Fase 1–2), depois "zero terminal no ciclo de vida" (atualizar, diagnosticar, recuperar pela interface), depois diferenciais. Funcionalidade nova sem rede de segurança é dívida.
2. **Imediatamente:** publicar o repositório e uma cópia externa do backup (T01, T02) e deixar a CI verde (T04). Uma tarde.
3. **Diferente:** trataria o Arch rolling como *fonte*, não como *canal*: os aparelhos atualizariam de um snapshot congelado e testado (T09), nunca direto do ALARM.
4. **Manteria:** a arquitetura de boot, o kernel mainline sem patches, o launcher em QML (medido: 60 fps, ~190 MiB), o importador, o modelo de segurança do primeiro uso, a documentação baseada em evidência.
5. **Removeria:** o atalho "Desktop" como bloco principal da Home (vai para a central de controle); a cópia manual do launcher; o relatório de fábrica na raiz do repositório (vai para `docs/historico/`).
6. **Reconstruiria:** a camada de contexto QML (tipos registrados) e o deploy (pacotes).
7. **Substituiria tecnologia?** Não agora. Python + PySide6 custa ~30–40 MiB a mais que C++, mas o gargalo do projeto não é esse. Reavaliar só se o alvo virar placas de 1 GB.
8. **Implementaria:** atualização pela interface com rollback; importação de capas/metadados existentes (`gamelist.xml`); configuração por jogo; "jogue pelo PC" (T40); backup de saves.
9. **Questionaria:** a meta de memória de 150–250 MiB (irreal com Qt; a meta útil é "≥ 1,3 GiB livres para o jogo"); a expectativa de Vulkan na Mali-G52 (não existe); o marco 0.1 dado como "em andamento" quando o critério de rollback nunca foi tentado.
10. **Investiria mais em:** testes no hardware real (um "laboratório" automático na própria placa), atualização segura, capas.
11. **Gasta-se tempo demais em:** documentação narrativa longa repetida em vários arquivos (progresso, plano mestre, UX) que já se contradizem; um índice único com estados resolveria.
12. **Visão:** **6 meses** — imagem pública 0.4 com atualização segura e 50+ jogos validados; **1 ano** — 1.0 em 2–3 placas RK3576, comunidade, DTS no kernel; **3 anos** — a referência aberta de "console Linux ARM honesto", com perfil por placa e Remote Play como recurso de primeira classe.
13. **Inovação transformadora:** **"Jogue pelo PC"** — o importador já detecta jogos de PS3/Xbox/Switch que a placa não roda; o Big ForlinxOS pode oferecer, no mesmo card, iniciar esse jogo no PC pareado via Remote Play. Nenhum concorrente une as duas coisas assim.
14. **Cinco melhorias:** (1) publicar + CI verde; (2) rollback provado; (3) empacotar tudo + snapshot testado; (4) *smoke test* automático de todos os cores na placa; (5) capas a partir da coleção do usuário.
15. **A recomendação mais importante:** o projeto está a duas semanas de deixar de ser "um protótipo impressionante numa mesa" para virar "um sistema que alguém pode usar sem você". Essas duas semanas são de infraestrutura, não de interface.

---

## 8. Etapas: concluídas e pendentes

Legenda: ✅ concluída e validada · 🟢 implementada, falta validar · 🟡 parcial · 🔵 em desenvolvimento · ⚪ não iniciada · 🔴 crítica/bloqueada · 🟣 nova recomendação · ⚫ obsoleta

| Área | Estado | Observação / evidência |
|---|---|---|
| Backup e recuperação (MaskROM, GPT, pendrive) | ✅ | testado no incidente de 29/11 |
| DTB mainline + boot encadeado | ✅ | boot 7,3 s, 13 boots registrados |
| Trial/fallback de kernel | ✅ | provado no hardware: fallback automático, confirmação e 20/20 boots (T03); limite: travamento antes do systemd (T03b) |
| Panfrost / VPU / HDMI | ✅ | medidos ([06](../06-GPU-VPU-NPU.md)) |
| EDID pelo DDC | 🟡 | contornado por EDID substituto (T17) |
| Remote Play (Moonlight + VPU) | ✅ | HEVC 1080p60 validado |
| Big Remote Play empacotado para ARM | 🟢 | pacote `any` instalado na placa; Hub nativo ([remote-play](../remote-play/PROGRESS.md)) |
| Critério 0.3 "1080p60 por 30 min" | 🟢 | sem medição registrada (T11) |
| Emulação: 8 consoles do SSD do usuário | ✅ | capturas na placa |
| Outros cores 3D (N64, PS1 HW, GC, Saturn) | 🔴 | possível GL × GLES (T12) |
| Importador e montagem automática | ✅ | rótulo duplicado corrigido e testado na placa (T07) |
| Interface: biblioteca, boas-vindas, central | ✅ | medidas na placa ([ux](../ux/PROGRESS.md)) |
| Interface: demais telas | ⚪ | T23 |
| Segurança de base | ✅ | verificada ao vivo |
| Imagem de produção | 🟢 | build sem `--dev` inspecionado em 29/11; a placa usa imagem dev (T05) |
| Repositório assinado / SBOM | ⚪ | [19](../19-SECURITY.md) (T09) |
| CI | ✅ | verde no GitHub ([46334964651](https://github.com/ruscher/big-forlinxos/actions/runs/46334964651), [46335505851](https://github.com/ruscher/big-forlinxos/actions/runs/46335505851)) |
| Publicação do código | ✅ | `main` publicado em 29/11 (T01) |
| Plano de 28/11 (sistema de fábrica) | ⚫ | arquivado em `historico/` |
| `relatorio-ok3576.html` | ✅ | movido para `docs/historico/` (T14) |

---

## 8.1 Execução (29/11/2026, depois da auditoria)

| Tarefa | Estado | Evidência |
|---|---|---|
| T04 CI verde | ✅ local | ruff, shellcheck, `bash -n`, unittest (62), traduções, DTB, EDIDs, boot.scr e 6 renderizações passam; `evdev` incluído na CI para os testes de controle |
| T07 rótulo duplicado | ✅ | disco de teste "GAMES" montado em `GAMES-DE97FE7B` com o SSD "GAMES" intacto e 0 links quebrados |
| T13 logs de sessão | ✅ | sessão atual + 3 anteriores (`gaming.log.1..3`) |
| T14 contradições | ✅ | Vulkan/PanVK corrigido em README, 00 e 06; "Estado real" atualizado; 0 links locais quebrados |
| T19 testes | 🟡 | `runner.py` 30 → 90 %, `gamepad.py` 19 → 49 % (o resto é leitura de dispositivo); `media_prompt.py` ainda 0 % |
| T20 cache do pacman | ✅ | `paccache.timer` (2 versões; 1 330 → 1 237 MB: o cache é quase todo a versão atual, mantida de propósito para rollback offline) |
| B7 nftables "inactive" | ✅ | `RemainAfterExit=yes`: "active"; regras idênticas |
| Remote Play | 🟢 | [remote-play/PROGRESS](../remote-play/PROGRESS.md); regra do PolicyKit autorizada e verificada |
| T01 publicar | ✅ | push de 46 commits; CI verde no GitHub |
| T02 backup externo | ✅ | 2 cópias (HD do PC e SSD da placa), 37/37 arquivos conferidos; imagem íntegra |
| T03 rollback de kernel | ✅ | teste negativo (fallback sozinho), positivo (confirmação) e 20/20 boots — [02](../02-BACKUP-RECOVERY.md) |
| T03b watchdog nos trials | 🟣 | travamento antes do systemd não reinicia; `wdt start` + `watchdog.open_timeout` (precisa do console serial) |

Bugs novos encontrados durante a execução e corrigidos:

| Bug | Correção | Verificação |
|---|---|---|
| A remoção de um dispositivo desmontava o mesmo ponto duas vezes ("no mount point specified") | alvos deduplicados (`sort -u`) | remoção limpa na placa |
| `flush ruleset` no firewall apagava as tabelas do Tailscale/ZeroTier a cada recarga | `destroy table inet filter` (só a nossa tabela) | tabela de terceiros sobrevive ao `restart`, a nossa fica idêntica |
| Sons da interface nunca tocavam no modo Jogo (`QtMultimedia` ausente) | `qt6-multimedia` + `qt6-multimedia-ffmpeg` no perfil `gaming` e na placa | `SoundsImpl.qml` carrega sem erro |
| Aviso `Conflicting properties 'visible' and 'visibility'` a cada abertura | `visible: true` redundante removido | renderização sem avisos |
| **Kernel 7.3 (dw_hdmi_qp):** fechar o áudio HDMI lê um registrador de bloco desligado ("synchronous external abort"); o PipeWire morre segurando uma trava e a placa trava minutos depois (30/11 01:14, 1 vez em 12 boots) | mitigação: o WirePlumber não suspende mais a saída HDMI (`50-bigforlinx-hdmi-keep-open.conf`), então os sons da interface não abrem/fecham o dispositivo. **Correção real pendente no driver** (T41) | saída fica IDLE (aberta) após o silêncio; 0 aborts |
| Relógio sem hora válida a cada boot (T06) | `bigforlinx-rtc-sync.timer` grava a hora do NTP no RTC | boot de 30/11: "setting system clock" pelo RTC, sem aviso de hora inválida |

Observado no uso real (log do modo Jogo): Shenmue jogado 261 s e encerrado
limpo pelo launcher; o Play! encerrado por SIGKILL (B2, esperado).

## 9. Matriz de prioridades

```mermaid
quadrantChart
    title Impacto x esforço
    x-axis Pouco esforço --> Muito esforço
    y-axis Pouco impacto --> Muito impacto
    quadrant-1 Planejar
    quadrant-2 Fazer já
    quadrant-3 Se sobrar tempo
    quadrant-4 Repensar
    T01 publicar: [0.08, 0.97]
    T02 backup externo: [0.06, 0.9]
    T04 CI verde: [0.12, 0.8]
    T03 rollback: [0.35, 0.92]
    T07 rotulo duplicado: [0.18, 0.55]
    T08 empacotar: [0.5, 0.82]
    T09 snapshot testado: [0.7, 0.88]
    T12 cores 3D: [0.4, 0.7]
    T31 capas do usuario: [0.35, 0.65]
    T40 jogue pelo PC: [0.55, 0.75]
    T23 demais telas: [0.6, 0.5]
    T36 NPU: [0.85, 0.3]
```

**Quick wins (< 2 h cada):** T02 backup externo · T04 CI verde · T07 rótulo duplicado · T13 logs rotacionados · T20 `paccache` · T14 corrigir contradições e mover o relatório · B7 `RemainAfterExit` no nftables.

---

## 10. Roadmap

```mermaid
flowchart LR
  F0["Fase 0<br/>Diagnóstico ✅"] --> F1["Fase 1 · P0<br/>Rede de segurança<br/>T01–T04"]
  F1 --> F2["Fase 2 · P1<br/>Estabilidade<br/>T05–T13"]
  F2 --> F3["Fase 3 · P1/P2<br/>Distribuição<br/>T08, T09, T16"]
  F2 --> F4["Fase 4 · P2<br/>Desempenho e dívidas<br/>T15–T22"]
  F3 --> F5["Fase 5 · P3<br/>UX completa<br/>T23–T31"]
  F4 --> F5
  F5 --> F6["Fase 6 · P4<br/>Recursos<br/>T32–T35"]
  F6 --> F7["Fase 7 · P5<br/>Inovação<br/>T36–T40"]
```

### Fase 1 — Rede de segurança (P0)

| ID | Título | Problema / evidência | Solução | Esforço | Aceite | Rollback |
|---|---|---|---|---|---|---|
| **T01** | Publicar o repositório | `origin/main [gone]`; 38 commits só locais | `git push -u origin main` (**ação externa: precisa da sua autorização**); ativar a CI no GitHub | 15 min | branch remoto = local; CI executa | apagar o branch remoto |
| **T02** | Cópia externa do backup da eMMC | `backup/` 1,6 GB, única cópia, ignorado pelo git | copiar para um disco externo **e** um armazenamento remoto privado; conferir SHA-256 | 30 min | duas cópias externas com SHA-256 igual ao `emmc-full.local.sha256` | — |
| **T03** | Provar o trial/fallback de kernel | `30-PROGRESS.md:19` | com a UART de debug ligada: (a) kernel bom → confirma; (b) kernel sabotado (initramfs inválido) → volta ao known-good sozinho; repetir 20× por script | 1 dia | 20/20 boots corretos, 2/2 fallbacks; procedimento em `docs/02` | MaskROM (já provado) |
| **T04** | CI verde | ruff 4 erros, shellcheck 1 aviso | corrigir os 5 apontamentos; adicionar `ruff` e `shellcheck` a um *pre-commit* local | 30 min | `ci.yml` passa localmente e no GitHub | `git revert` |

~~Até T03 terminar: `IgnorePkg`~~ — **T03 provado em 29/11**: atualizações de kernel podem seguir com o trial; o caso de travamento antes do systemd fica coberto quando T03b entrar.

### Fase 2 — Estabilidade (P1)

| ID | Título | Problema / evidência | Solução | Esforço | Aceite |
|---|---|---|---|---|---|
| T05 | Imagem de produção para uso diário | `90-bigforlinx-dev` (`NOPASSWD: ALL`) | gerar/gravar a imagem sem `--dev`; manter a dev só para desenvolvimento, com aviso visível na interface ("imagem de desenvolvimento") | 2 h | `sudo -l` sem `NOPASSWD: ALL` no aparelho de uso |
| T06 | RTC sem hora válida | `RTC time: n/a`, `hctosys` falha | [H] bateria ausente/descarregada ou flag VLF do RX8010; medir a bateria; se ok, investigar o driver DKMS (inicializar o RTC quando VLF=1) e `hwclock --systohc` após o NTP | 2–4 h | após desligar 10 min sem rede, a hora volta certa |
| T07 | Rótulo duplicado na montagem | `media-mount` (seção 4.3, B1) | se o ponto existir, usar `<RÓTULO>-<UUID curto>`; teste com dois volumes de mesmo rótulo | 1 h | dois pendrives "GAMES" montam em pontos distintos, links corretos |
| T10 | Play! não fecha com QUIT | B2 | investigar o `retro_unload_game` do Play! (thread do emulador); se não houver correção, o runner envia QUIT + espera 10 s antes de SIGTERM só para o Play! e avisa o usuário | 4 h | cartão de memória salvo ao sair |
| T11 | Teste de carga contínua e 72 h | nenhum registro | roteiro na placa: 2 h de Shenmue/God of War em laço + temperatura/frequência a cada 10 s; 72 h com a interface em navegação automática | 3 dias (máquina) | sem *throttling* abaixo de X MHz, sem OOM, RSS estável ±5 % |
| T12 | *Smoke test* de todos os cores na placa | B9 | script que abre cada core com um homebrew de domínio público por 20 s, procura "HW context" no log e captura `import -window root`; rodar após cada atualização | 1 dia | relatório verde para todos os cores do perfil `gaming` |
| T13 | Logs de sessão preservados | B3 | `gaming.log` → `gaming.log.1` antes de cada sessão (manter 3) | 30 min | log do travamento anterior disponível |

### Fase 3 — Distribuição (P1/P2)

| ID | Título | Solução | Esforço | Aceite |
|---|---|---|---|---|
| T08 | Empacotar launcher e overlay | pacotes `bigforlinx-home` (launcher) e `bigforlinx-base` (overlay); `mkrootfs` passa a instalá-los; `pacman -Qkk` verifica | 1 dia | placa = repositório por `pacman -Qkk`; atualização do launcher por `pacman -U` |
| T09 | Atualizações escalonadas e assinadas | repositório `[bigforlinx]` assinado (chave do projeto) **+ snapshot congelado do ALARM** testado por T12 antes de liberar; o aparelho aponta para o snapshot | 3–5 dias | uma atualização do ALARM que quebre um core é barrada antes de chegar ao aparelho |
| T16 | Diagnóstico e atualização pela interface | "Sistema › Atualizações" (pacman do snapshot, com progresso real) e "Sistema › Relatório" (gera um arquivo com journal, versões e `bigforlinx-boot status`) | 3 dias | ciclo completo sem SSH |

### Fase 4 — Desempenho e dívidas (P2)

| ID | Título | Solução | Aceite |
|---|---|---|---|
| T15 | Picos de quadro da interface | medir no **cage** com `QSG_RENDER_TIMING=1`; suspeitas: criação síncrona de delegates e `MultiEffect` na 1ª exibição | zero quadros > 50 ms no roteiro de [ux/20](../ux/20-BENCHMARKS.md) |
| T17 | EDID pelo DDC | seguir a investigação de [06](../06-GPU-VPU-NPU.md); comparar com as correções RK3576 do Armbian 7.4 | EDID real lido; 0 `i2c read error` |
| T18 | Tipos QML registrados | trocar `setContextProperty` por `QmlElement`/singletons; declarar `Theme` no `qmldir` | qmllint sem `[unqualified]` nem `[missing-property]` |
| T19 | Testes onde o usuário sente | `runner` (QUIT → SIGTERM → SIGKILL), `gamepad` (combinação de saída, repetição, *hotplug* com evdev simulado), `media_prompt` | cobertura ≥ 75 % nesses módulos |
| T20 | Espaço da eMMC | `paccache.timer` (manter 2 versões) | cache < 300 MB |
| T21 | Ruído do slot SD | opção no DTS por unidade (`status = "disabled"` quando o slot é defeituoso) — decisão por placa | journal sem erros de mmc1 nesta unidade |
| T22 | Partição de fábrica de 14 GB (`p6`) | **decisão sua**: (a) manter como volta ao sistema de fábrica; (b) virar slot B para atualização A/B do sistema inteiro; (c) virar armazenamento de jogos. Backup verificado existe (T02 antes) | decisão registrada em `docs/02` |

### Fase 5 — UX completa (P3)

| ID | Título | Descrição |
|---|---|---|
| T23 | Demais telas na nova linguagem | Remote Play (PCs como cards com estado), Mídia (capas de vídeo do mpv), Sistema, Configurações, Busca |
| T24 | Central de controle também no Guide (segurar) | sem conflito com o jogo; notificações na central |
| T25 | Identidade sonora completa | sons originais por evento, volume da interface separado, sem sobreposição |
| T26 | Perfis gráficos | Automático / Cinematográfico / Equilibrado / Desempenho / Acessibilidade, mapeados para os tokens existentes |
| T27 | Big Remote Play para ARM | empacotar; lista de PCs, latência, reconexão na interface |
| T28 | Armazenamento | espaço, dispositivos e cópias em andamento (o progresso real já existe no importador) |
| T29 | Acessibilidade | tamanho de fonte independente, "reduzir movimento" separado, legendas de sons |
| T30 | Documentação para pessoas | guia do usuário (pt_BR + inglês), CONTRIBUTING, docs em inglês |
| T31 | Capas da coleção do usuário | importar `gamelist.xml`/`images/` (Batocera/EmulationStation) e `libretro-thumbnails` **locais**; nada baixado sem consentimento |

### Fase 6 — Recursos (P4)

T32 configuração por jogo (emulador, resolução interna, shader) · T33 backup de saves (rede/Syncthing) · T34 HDMI-CEC (controle remoto da TV) · T35 Wake-on-LAN do PC no Remote Play.

### Fase 7 — Inovação (P5)

T36 NPU pelo driver mainline "rocket" (acompanhar o Armbian 7.4) para *upscaling* · T37 RetroAchievements · T38 enviar o DTS da OK3576-C ao kernel · T39 segunda placa RK3576 (aprender com os perfis do Batocera/Armbian) · **T40 "Jogue pelo PC"**: para jogos detectados que a placa não roda (PS3, Xbox, Switch), oferecer no card iniciar no PC pareado via Remote Play.

---

## 11. Métricas de sucesso e validação

| Métrica | Hoje | Meta 0.4 | Como medir |
|---|---|---|---|
| CI | nunca rodou | verde em todo commit | GitHub Actions |
| Rollback de kernel | não testado | 20/20 + 2/2 fallbacks | script de T03 com log da UART |
| Cores validados na placa | 9 (do SSD) | todos do perfil `gaming` | T12 |
| Quadros > 50 ms na interface | presentes | 0 | `BIGFORLINX_FPS_TRACE=1` |
| Boot → interface pronta | não medido (28 s até SSH) | ≤ 15 s | `systemd-analyze` + 1º quadro do launcher |
| Memória livre para o jogo | ~1,4 GiB | ≥ 1,3 GiB | `free -m` no modo Jogo ocioso |
| Atualizações que quebram algo e chegam ao aparelho | 1 conhecida | 0 | T09 + T12 |
| Manutenção que exige SSH | toda | nenhuma | T16 |

**Checklist de cada tarefa ao concluir:** [ ] código + teste automatizado · [ ] CI verde · [ ] validado na placa (com captura ou log) · [ ] documento afetado atualizado · [ ] estado atualizado nesta página.

---

## 12. Próximos passos e fontes

**Ordem recomendada:** T01 + T02 (hoje, precisam da sua autorização por serem cópias externas) → T04 → T03 → T07, T13, T20 (quick wins) → T12 → T08 → T09.

**Decisões que dependem de você:** publicar o repositório (T01); onde guardar o backup (T02); destino da partição de fábrica (T22); se a placa de uso diário deve ser regravada com a imagem de produção (T05).

**Ainda a investigar:** bateria do RTC (T06); comportamento no cage (as medições de interface foram no Xorg); térmica sob carga; os cores 3D não verificados.

Fontes externas consultadas em 29/11/2026:
- [Batocera — tabela de imagens (RK3576: Anbernic RG Vita Pro)](https://batocera.org/download/table)
- [Suporte RK3576 incorporado ao Batocera (PR #16586, via rastreador da comunidade)](https://github.com/Owen-Boardcon/bsp-rk3576/issues/47)
- [Armbian 26.8 — notas de versão (placas RK3576)](https://docs.armbian.com/releases/26.8/)
- [Armbian: kernel Rockchip rebaseado no 7.4, retrabalho "rk3576-rocket"](https://fosswire.org/news/armbian-updates-kernel-branches-and-expands-support-for-rock)
