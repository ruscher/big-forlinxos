# Planejamento estratégico — Big ForlinxOS

**Data da auditoria:** 30/11/2026 · **Commit auditado:** `6fe1f83` + alterações desta sessão (versão **0.2.0**) · **Hardware:** OK3576-C (192.168.0.155, kernel 7.3, imagem de desenvolvimento), TV LG por Wi-Fi, PC Manjaro na mesma rede
**Substitui:** [historico/2026-11-29-planejamento-estrategico.md](historico/2026-11-29-planejamento-estrategico.md) (auditoria de 29/11, cujas tarefas T01–T41 continuam valendo onde não foram concluídas).

Convenção: **[F]** fato verificado (comando, medição, log ou leitura de código citados) · **[H]** hipótese a confirmar · **[O]** opinião/recomendação.

---

## 1. Resumo executivo

Em 24 horas o projeto ganhou o que a auditoria de 29/11 pedia: código publicado, CI verde, rollback de kernel provado, backup externo [F]. Na sequência veio uma onda de recursos visíveis:
- capas automáticas;
- cards de vidro expansíveis;
- configurador de controles para todos os emuladores;
- compartilhamento do console com FEC adaptativo;
- barra de estatísticas;
- data e hora pela internet [F].

A interface ficou à altura de um produto. **A fundação, não.** O uso real de hoje expôs três problemas que nenhum recurso novo resolve:

1. **A placa travou três vezes num dia** (10:10, 11:06 e 11:48 de 30/11). Nas três, o watchdog de hardware reiniciou a placa e não houve registro de pânico [F: `journalctl --list-boots`; pstore vazio]. O padrão foi o mesmo: pressão de memória (o shrinker do Panfrost purgando buffers) no instante em que um stream do Sunshine começava [F: últimas linhas do kernel antes de cada queda]. A reserva `vm.min_free_kbytes` era de 5,5 MiB e foi elevada para 64 MiB. Depois apareceu um suspeito mais forte [F/H]:
   - dois travamentos (11:06 e 11:48) começaram segundos depois de uma compilação iniciar numa imagem montada em loop sobre o **SSD USB**, um adaptador Realtek RTL9210 em modo **UAS** com exFAT;
   - os compiladores já tinham sido vistos em estado "D" (espera de disco; o swap é zram, na RAM).

   O UAS foi desligado para esse adaptador (`usb-storage.quirks=0bda:9210:u` no `boot.conf`; o SSD agora usa `usb-storage`) e o exFAT foi verificado (limpo). **Nenhuma das duas correções está provada ainda** (T42).
2. **O controle de quem joga por streaming não funcionava nos jogos** [F]. O perfil errado do RetroArch embaralhava Start, Select e os ombros, e um controle USB ligado na placa roubava o jogador 1. Está corrigido e verificado no log do RetroArch, mas a correção só foi validada com dispositivos sintéticos.
3. **O PS2 é insuficiente.** O Black roda a 8,4 FPS no Play!, com um núcleo A72 a 98 % e sete ociosos [F]. A alternativa (ARMSX2, JIT ARM64 + Vulkan) existe e é a escolha do ROCKNIX para este mesmo SoC, mas ainda não foi testada aqui.

Há também um limite de ambiente que o software não resolve. **A TV deixa de escutar a rede ~260 ms a cada ~500 ms no Wi-Fi** [F: `ping -D -i 0.01`]. Os engasgos na TV vêm daí, e a solução é o cabo.

**Recomendação principal [O]:** congelar recursos novos até três coisas estarem verdes:
- **estabilidade provada** (T42): 30 inícios de stream sob carga sem travar;
- **pacotes compilados fora da placa** (T44): a CI ARM64 acaba com builds de 1 GB na RAM da placa, que causaram dois dos travamentos;
- **testes de hardware automáticos** (T47).

Isso custa cerca de uma semana. Sem isso, cada recurso novo é mais uma coisa que pode travar a placa diante do usuário.

---

## 2. Objetivos do projeto

Console de mesa aberto para a OK3576-C: modo Jogo 100 % por controle, emulação local, Remote Play do PC pela VPU, compartilhamento do console, mídia acelerada e desktop leve, sobre Arch Linux ARM e kernel mainline ([00-MASTER-PLAN](00-MASTER-PLAN.md)).

## 3. Metodologia

| Fonte | O que foi feito |
|---|---|
| Repositório | 89 commits; 27 à frente de `origin/main`; 8 295 linhas de Python e 5 417 de QML no launcher; 18 arquivos de teste (152 testes); `ruff` limpo; CI do GitHub verde no último push (run 46391988818) |
| Placa, ao vivo | journal de 3 boots com travamento, `/proc/bus/input/devices`, `lsusb`, `vulkaninfo`, `sysctl`, `zramctl`, logs do RetroArch e do Sunshine |
| Medições | FPS do Black (Play!) e uso de CPU por thread; latência e jitter de ping para roteador, placa e TV; perfil de botões do controle virtual do Sunshine (pad virtual no PC → Moonlight → placa) |
| Testes ponta a ponta | mapeamento de controle (dispositivo sintético → Xbox 360 virtual), assistente completo (21 etapas), jogador 1 por streaming, capas, cards na placa |
| Pesquisa externa | emuladores de PS2 para aarch64 (seção 12) |

**Limitações:** sem pstore nem netconsole (o firewall do PC bloqueia UDP de entrada; não há console serial ligado), então a causa exata dos travamentos é inferida. Rodar o ARMSX2 baixado do GitHub foi bloqueado pela política de segurança desta sessão e precisa da autorização explícita do dono. Nenhum controle físico Xbox, DualSense ou 8BitDo foi testado. O controle USB da placa (Zikway/GameSir) mudou de modo durante a sessão e deixou de ser um gamepad (`3537:2106`). Não há teste de longa duração.

---

## 4. Diagnóstico

### 4.1 Pontos fortes [F]

- **Rede de segurança de 29/11 entregue:** publicação, CI verde, rollback de kernel 20/20, backup em dois lugares.
- **Interface:**
  - cards expansíveis num único shader (`shaders/glass.frag`), barato para a Mali-G52;
  - só o card selecionado anima;
  - capas reais na biblioteca e em "Continue jogando";
  - foco pelo mouse só com movimento real;
  - pt_BR completo.
- **Controles:**
  - um mapeamento vale para todos os emuladores, pelo Xbox 360 virtual idêntico ao `xpad` (perfis do RetroArch conferidos: botão 0=A, 2=X, eixo 2=LT, eixo 3=RX);
  - vibração repassada;
  - controles sem mapeamento não são tocados.
- **Streaming:** Sunshine com FEC adaptativo, estatísticas e captura KMS; compartilhamento lembrado após reiniciar.
- **Honestidade:** a matriz de compatibilidade agora tem um número real e negativo (PS2) e o README diz o que não funciona.

### 4.2 Problemas encontrados nesta auditoria

| ID | Problema | Evidência | Estado |
|---|---|---|---|
| A1 | Travamentos totais com reinício pelo watchdog | 3 boots encerrados sem desligamento em 30/11; "Purging" do Panfrost e início de stream logo antes; 2 deles segundos após uma compilação começar no SSD USB (RTL9210, UAS), com processos em estado "D" | 🟢 mitigado (`vm.min_free_kbytes = 65536` e UAS desligado para o RTL9210), **não provado** (T42) |
| A2 | Controle por streaming sem Start/Select/ombros | O Sunshine expõe 15 botões no barramento Bluetooth; o RetroArch escolhia o perfil xpadneo de 11 botões | ✅ perfil próprio (`bigforlinx-joypad-autoconfig` pkgrel 3); log: "Remote player (Xbox 360 layout) conectado na porta 1" |
| A3 | Controle da placa roubava o jogador 1 do celular | "Zikway HID gamepad … porta 1", Sunshine na porta 2 | ✅ reserva de dispositivo; log: "is reserved for player 1, updating" |
| A4 | Controles USB genéricos (`BTN_TRIGGER…`) ignorados pelo launcher | `gamepad.is_gamepad` exigia `BTN_SOUTH` | ✅ aceitos, com o layout comum (banco do SDL); a tela de Controles se atualiza sozinha |
| A5 | Compartilhamento desligado após reiniciar a placa | nada persistia `setSharing` | ✅ lembrado (`sharing` em `home.json`) e verificado após reiniciar |
| A6 | Sair de um jogo caía no menu do RetroArch/PPSSPP | `quit_on_close_content = "0"`; `PauseMenuExitsEmulator` ausente | ✅ |
| A7 | Capas quase não baixavam | índice do GitHub > 4 MB por sistema; falha de índice gravada como "sem capa" por 7 dias | ✅ nome exato direto no raw + só a pasta `Named_Boxarts`; 32 capas |
| A8 | PS2 insuficiente | Black 8,4 FPS, 1 núcleo a 98 % | 🔴 T43 |
| A9 | Engasgos na TV | TV muda ~260 ms a cada ~500 ms (Wi-Fi); placa e PC no cabo a < 1 ms | ⚪ ação do usuário (cabo) + T50 |
| A10 | Laço de controles em streaming bidirecional | placa transmitindo do PC enquanto o PC transmite da placa: 13 controles virtuais em segundos | ⚪ T46 (cenário raro, mas trava jogos) |
| A11 | MangoHud "instalado por padrão" sem pacote pronto | o build na placa morreu nos reinícios | ✅ construído na CI ARM64 e instalado; overlay conferido num jogo (60 FPS, gráfico de quadros) |
| A12 | Documentos diziam que o PanVK recusa a Mali-G52 | `vulkaninfo` com `PAN_I_WANT_A_BROKEN_VULKAN_DRIVER=1` → Vulkan 1.3, "Mali-G52 r1 MC3" | ✅ T49 |
| A13 | Controle Zikway/GameSir em modo não-gamepad | `lsusb` 3537:2106, só `hidraw` | ⚪ T51 (orientação na interface) |
| A15 | Quarto travamento (12:29) 25 s após uma compilação começar no SSD, já com UAS desligado | journal: fim abrupto durante a extração/geração de shaders | 🟢 compilações saíram da placa (T44); a escrita intensa em loop → exFAT → USB segue suspeita (T42) |
| A16 | Wi-Fi onboard não habilitado | o DTS não tinha o `sdio`; o "slot SD morto" é o TF com detecção suspeita, não o Wi-Fi | 🔴 T52 |
| A17 | Sem tela de rede | — | ✅ *Configurações › Rede e Wi-Fi* (WPA2/WPA3/aberta/oculta/corporativa, IP fixo, DNS, IPv6, MTU, MAC privado, país do Wi-Fi); backend validado com rádios virtuais |
| A14 | Instalação na placa por cópia manual | pacote `bigforlinx-home` criado nesta sessão, ainda não instalado na placa | 🟡 T08 |

### 4.3 Dívidas técnicas

- `setContextProperty` em vez de tipos QML registrados: sem `qmlcachegen` nem verificação estática (T18).
- Overlay (`rootfs/overlay`) ainda fora do pacman (T48).
- Ferramentas de teste de hardware criadas nesta sessão (pad sintético, assistente, jogador 1 por streaming, `keywatch`) vivem fora do repositório (T47).
- O Sunshine é compilado na placa: 50 min e 1,1 GB de RAM, o que contribuiu para um travamento (T44).
- Patches do Sunshine sem testes automatizados (FEC, estatísticas, captura).

### 4.4 Pontos cegos

| Perspectiva | O que sentiria falta / onde tropeçaria |
|---|---|
| **Usuário diário** | A placa reinicia sozinha às vezes, e a interface não diz por quê. Nada mostra "a TV está com Wi-Fi ruim"; a culpa recai no sistema. |
| **Quem joga pelo celular** | Até hoje o controle não funcionava nos jogos (A2/A3). Com vários celulares conectados, o jogador 1 é escolhido por nome, e todos os controles do Sunshine têm o mesmo nome. |
| **Usuário iniciante** | Controle genérico sem botão "A" conhecido: o assistente precisa de teclado ou mouse para começar. Controle num modo errado (A13) parece "quebrado". |
| **Usuário avançado** | Sem escolha de emulador por jogo na interface (T32); sem indicação de "PS2 é experimental" antes de abrir o jogo. |
| **Mantenedor** | Testes de hardware são manuais e vivem num diretório temporário; o build pesado acontece na placa de uso. |
| **Especialista em desempenho** | O gargalo do PS2 é um núcleo; ninguém fixa threads nos A72 (`taskset 4-7`) nem mede o efeito. Nenhum teste de 72 h. |
| **Especialista em segurança** | Usuários do grupo `input` leem todos os dispositivos de entrada (inclusive teclado); o `padmap` precisa disso, e o modelo deve ser documentado. As capas enviam nomes de jogos ao GitHub (opt-out existe e está escrito na tela). |
| **Hardware limitado** | Com jogo + Sunshine + launcher, a placa de 2 GB vive no limite (A1). |
| **Pessoa com deficiência** | O assistente de controles depende de ver o desenho; não há leitura por voz nem tempo ajustável. |
| **Novo colaborador** | Não há CONTRIBUTING nem docs em inglês; o build dos pacotes exige ARM. |

### 4.5 Riscos

| Risco | Prob. | Impacto | Mitigação |
|---|---|---|---|
| Travamento diante do usuário | **alta** (3×/dia) | alto | T42 |
| Atualização do ALARM quebra emuladores | alta | médio | T09, T12 |
| Corrupção de arquivos no travamento | média [F: perfil gravado segundos antes se perdeu; `e2fsck` corrigiu a imagem de build] | alto | T42; `sync` após instalar; ext4 com `commit=` menor nas partições de dados [H] |
| PanVK instável derruba o sistema ao testar o ARMSX2 | média [H] | alto | testar com watchdog ativo e `MemoryMax` (T43) |
| Divergência placa × repositório | média | médio | T08/T48 |

---

## 5. Maturidade (0–10), com a variação desde 29/11

| Categoria | Nota | Δ | Justificativa e evidência | Para chegar a 10 |
|---|---|---|---|---|
| Arquitetura | 7 | = | Camadas claras; `padmap` como serviço separado do launcher | overlay empacotado; tipos QML registrados |
| Qualidade de código | 7 | +1 | `ruff` limpo, 152 testes, CI verde | `qmllint` sem `[missing-property]`; cobertura ≥ 75 % nos módulos de entrada |
| Desempenho | 6 | = | Interface fluida na placa; PS2 a 8 FPS; stream limitado pela rede da TV | PS2 jogável (T43); p95 de quadro < 20 ms no cage |
| Estabilidade | **4** | −1 | 3 travamentos num dia | 30/30 inícios de stream sob carga (T42); 72 h |
| Segurança | 7 | = | Linha de base mantida; `uinput` pelo grupo `input` | imagem de produção (T05); modelo de entrada documentado |
| Privacidade | 7 | −1 | Capas enviam nomes de jogos (opt-out visível) | capas locais primeiro; aviso no primeiro uso |
| UX/UI | 7 | +1 | Cards expansíveis, capas, Controles, data e hora, mouse | demais telas na nova linguagem (T23); avisos de rede |
| Acessibilidade | 4 | = | Alto contraste preservado; assistente só visual | fonte independente, voz, tempos ajustáveis |
| Funcionalidades | 7 | +1 | Controles universais, capas, estatísticas, MangoHud (opcional) | escolha de emulador por jogo; PS2 |
| Compatibilidade | 5 | = | PS2 medido como insuficiente; streaming corrigido | matriz medida por core (T12) |
| Escalabilidade | 4 | = | Não medido com coleções grandes | benchmark com 10 000 jogos |
| Documentação | 7 | +1 | README com capturas reais; matriz com números | inglês; guia do usuário; contradições do PanVK (T49) |
| Testes | 6 | +1 | Lógica de controles 100 % testável sem hardware | testes de hardware na placa (T47) |
| Automação | 6 | +3 | CI verde em todo push | pacotes ARM64 na CI (T44); publicação de imagem |
| Manutenibilidade | 6 | = | Código modular, comentado | CONTRIBUTING; menos build manual |
| Inovação | 8 | +1 | "Um mapeamento, todos os emuladores"; FEC adaptativo; cards num shader | "Jogue pelo PC" (T40) |
| Experiência geral | 6 | = | Bonito e útil, mas trava às vezes | zero travamentos e zero SSH |
| Preparação para produção | 3 | = | Sem imagem publicada; travamentos | T42, T44, T09, imagem assinada |
| Sustentabilidade | 5 | +1 | Publicado, CI | colaboradores; DTS upstream |

---

## 6. Comparação (o que mudou)

| | ROCKNIX (RK3576) | Batocera | **Big ForlinxOS** |
|---|---|---|---|
| PS2 | **ARMSX2 padrão** desde 2026-10 | PCSX2 (x86) / AetherSX2 não | Play! (insuficiente); ARMSX2 a testar |
| Capas | scraper completo | scraper completo | libretro-thumbnails automático, opt-out |
| Mapeamento de controle | por emulador | por emulador (EmulationStation) | **uma vez, para todos** (Xbox 360 virtual) |
| Streaming do console | não | não | **Sunshine integrado, FEC adaptativo** |

[O] Aprender com o ROCKNIX: o ARMSX2 já resolveu a parte difícil do PS2 neste SoC, e as notas de versão 2.9.6 citam otimizações para PanVK em Bifrost (G52). Diferencial a proteger: controles universais e o streaming nos dois sentidos.

---

## 7. Opinião profissional

1. **Estratégia:** "não trava, não regride, não exige SSH", nesta ordem, antes do próximo recurso.
2. **Imediatamente:** provar o A1 com um teste de estresse (T42) e tirar os builds da placa (T44).
3. **Diferente:** compilaria tudo na CI ARM64 do GitHub (runners `ubuntu-24.04-arm` gratuitos para repositórios públicos, num contêiner Arch Linux ARM) e nunca na placa de uso.
4. **Manteria:** o shader único dos cards, o `padmap` como serviço, a matriz honesta, a política de "medido × esperado".
5. **Removeria:** a dependência de builds e instalações manuais por SSH.
6. **Reconstruiria:** o caminho de instalação: `bigforlinx-home` e `bigforlinx-base` por pacman, com repositório assinado (T08/T09/T48).
7. **Tecnologia:** manteria PySide6. Para o PS2, adotaria o ARMSX2 se o teste confirmar ganho. Avaliaria compilar o RetroArch com Vulkan só para cores que exigem (ARMSX2 libretro), mantendo o GLES no resto.
8. **Implementaria:**
   - aviso de "rede instável" quando o RTT do cliente oscila (T50);
   - escolha de emulador por jogo (T32);
   - relatório de diagnóstico pela interface (T16).
9. **Questionaria:** colocar o MangoHud "por padrão" antes de existir um pacote construído e testado. Ele deve entrar quando a CI o produzir, não antes.
10. **Investiria em:** testes de hardware automáticos com dispositivos sintéticos (`uinput`), como os desta sessão.
11. **Tempo gasto sem retorno:** depurar travamentos sem console serial nem ramoops. Um cabo UART ou um `ramoops` no DTS paga-se no primeiro travamento.
12. **Visão:**
    - **6 meses:** 0.4 com imagem pública, zero travamentos em 72 h e PS2 jogável em títulos leves;
    - **1 ano:** 1.0 em duas placas RK3576;
    - **3 anos:** a referência aberta de console ARM com streaming nos dois sentidos.
13. **Inovação transformadora:** "Jogue pelo PC" (T40), somada ao compartilhamento. A placa vira um hub: roda o que consegue, pede ao PC o resto e empresta a tela para o celular.
14. **Cinco melhorias:** T42 estabilidade · T44 CI ARM64 · T43 PS2 · T47 testes de hardware · T08/T48 tudo por pacman.
15. **A mais importante:** a interface já impressiona; agora a confiança vale mais que a beleza. Um console que reinicia sozinho perde o usuário mesmo sendo lindo.

---

## 8. Etapas

Legenda: ✅ concluída e validada · 🟢 implementada, falta validar · 🟡 parcial · 🔵 em andamento · ⚪ não iniciada · 🔴 crítica/bloqueada · 🟣 nova · ⚫ obsoleta

### 8.1 Concluído desde 29/11 (com evidência)

| Item | Estado | Evidência |
|---|---|---|
| Publicação, CI, backup, rollback (T01–T04) | ✅ | [auditoria anterior](historico/2026-11-29-planejamento-estrategico.md) §8.1 |
| Capas (libretro-thumbnails) | ✅ | 32 capas na placa; cards e "Continue jogando" com arte; 6 testes |
| Cards expansíveis + reflexo na borda | ✅ | capturas na placa (`docs/img/home-pt_BR.jpg`) |
| Controles: teste, assistente, Xbox 360 virtual | 🟢 | ponta a ponta com dispositivos sintéticos; falta controle físico (T45) |
| Perfil do controle do Sunshine + jogador 1 | ✅ | log do RetroArch na placa |
| Sair do jogo → menu do sistema | 🟢 | config aplicada; falta o teste com o PPSSPP pelo controle |
| Compartilhamento lembrado | ✅ | voltou sozinho após reiniciar |
| `vm.min_free_kbytes` 64 MiB | 🟢 | aplicado; prova pendente (T42) |
| Pacote `bigforlinx-home` 0.2.0 | 🟡 | PKGBUILD + teste de versão; não instalado na placa |
| MangoHud | 🔵 | PKGBUILD; build pendente (T44) |

### 8.2 Pendências herdadas (resumo)

T03b watchdog nos trials · T05 imagem de produção · T09 atualizações escalonadas · T11 carga contínua · T12 smoke test de cores · T15 picos de quadro · T16 diagnóstico pela interface · T17 EDID · T18 tipos QML · T22 partição de fábrica · T23 demais telas · T29 acessibilidade · T30 docs para pessoas · T32 por jogo · T40 jogue pelo PC · T41 áudio HDMI no driver.

---

## 9. Prioridades

| Prioridade | Tarefas |
|---|---|
| **P0** | T42 travamentos |
| **P1** | T43 PS2 (ARMSX2) · T44 pacotes na CI ARM64 (MangoHud, Sunshine, launcher) · T45 controles físicos · T08/T48 empacotar |
| **P2** | T46 laço de controles · T47 testes de hardware · T12 smoke test · T09 snapshot |
| **P3** | T49 docs do PanVK · T50 aviso de rede instável · T51 modo do controle · T23 telas |
| **P4/P5** | T32, T33, T34, T35, T36–T40 |

**Quick wins:**
- T49: corrigir o PanVK em 00/06 (15 min);
- T51: detectar `3537:2106` e orientar (1 h);
- T42a: ramoops no DTS (1–2 h com o DTS já mantido no projeto);
- pinar o Play! nos núcleos A72 (`taskset -c 4-7`), barato de medir.

```mermaid
quadrantChart
    title Impacto x esforço (30/11)
    x-axis Pouco esforço --> Muito esforço
    y-axis Pouco impacto --> Muito impacto
    quadrant-1 Planejar
    quadrant-2 Fazer já
    quadrant-3 Se sobrar tempo
    quadrant-4 Repensar
    T42 travamentos: [0.35, 0.97]
    T44 CI ARM64: [0.5, 0.85]
    T43 PS2 ARMSX2: [0.45, 0.8]
    T45 controles fisicos: [0.2, 0.7]
    T47 testes hardware: [0.4, 0.72]
    T49 docs PanVK: [0.05, 0.3]
    T50 aviso de rede: [0.3, 0.55]
    T51 modo do controle: [0.15, 0.4]
    T46 laco de controles: [0.3, 0.35]
```

---

## 10. Roadmap

```mermaid
flowchart LR
  A["Fase A · P0<br/>Estabilidade provada<br/>T42"] --> B["Fase B · P1<br/>Build fora da placa<br/>T44, T08, T48"]
  A --> C["Fase C · P1<br/>PS2 jogável<br/>T43"]
  B --> D["Fase D · P2<br/>Testes de hardware<br/>T47, T12, T45"]
  C --> D
  D --> E["Fase E · P3<br/>Polimento<br/>T49–T51, T23"]
  E --> F["Fase F · P4/P5<br/>T32, T40…"]
```

### Tarefas novas

| ID | Título | Problema / evidência | Solução | Esforço | Aceite | Rollback |
|---|---|---|---|---|---|---|
| **T42** | Provar que a placa não trava | A1 | (a) `ramoops` no DTS (região reservada) para guardar o pânico; (b) script de estresse: escrita contínua no SSD (o antigo gatilho), jogo pesado, 30 inícios e fins de stream e capas baixando, com `free`, PSI e temperatura a cada 5 s; (c) se travar de novo, ler o pstore e atacar a causa (shrinker do Panfrost, captura KMS) | 1–2 dias | 30/30 ciclos sem reinício; pstore lido em qualquer falha | remover o sysctl |
| **T43** | PS2 jogável | A8 | testar o ARMSX2 2.9.7 (AppImage, Vulkan com `PAN_I_WANT_A_BROKEN_VULKAN_DRIVER=1`, resolução 1x, MTVU, `taskset -c 4-7`), **com a autorização do dono para executar o binário**; comparar FPS médio e mínimo com o Play! no mesmo trecho; empacotar o vencedor (`bigforlinx-armsx2`) e torná-lo padrão do PS2 | 1–2 dias | tabela Play! × ARMSX2 em [25](25-COMPATIBILITY-MATRIX.md); o padrão é o mais fluido | o Play! continua como alternativa no menu do jogo |
| **T44** ✅ | Pacotes na CI ARM64 (`.github/workflows/packages.yml`, 4 min; MangoHud instalado na placa a partir dele) | builds de 1 GB na placa causaram travamentos | job `ubuntu-24.04-arm` + contêiner Arch Linux ARM rodando `build/build-packages.sh`; artefato = repositório `repo/aarch64` (depois assinado, T09) | 1–2 dias | MangoHud, Sunshine e `bigforlinx-home` construídos na CI | job manual |
| **T52** 🔴 | Wi-Fi/Bluetooth onboard (AW-CM358SM, 88W8987) | o módulo não responde no SDIO **nem no sistema de fábrica da Forlinx** nesta unidade (log original); defeito de hardware/alimentação da carrier V1.0 ([hardware](hardware/OK3576-C.md)) | console serial: comparar o boot de fábrica; testar o LPO de 32 kHz por `clk1_32k` (GPIO1_D5); Bluetooth precisa de `btnxpuart` no kernel | 1–2 dias | `wlan0` do módulo onboard conecta pela tela de Rede | DTB anterior em `/boot/known-good` |
| **T45** | Controles físicos | só sintéticos validados | roteiro com Xbox (xpad), DualSense, 8BitDo e genérico: teste, assistente, vibração, jogador 1 com e sem celular | 2 h por controle | relatório por controle | — |
| **T46** | Laço de controles em streaming bidirecional | A10 | o launcher não inicia o Moonlight para um host que está transmitindo **desta** placa (IP do cliente nas estatísticas do Sunshine), ou o `moonlight-bf` ignora os controles virtuais do Sunshine | 2 h | o cenário da auditoria não cria controles extras | — |
| **T47** ✅ | Testes de hardware (`tools/hwtest/`) | ferramentas desta sessão fora do repositório | `tools/hwtest/`: pad sintético → `padmapd`; assistente completo; jogador 1 por streaming; capas; executáveis por SSH a partir do PC | 1 dia | `tools/hwtest/run.sh` verde na placa | — |
| **T48** | Overlay empacotado (`bigforlinx-base`) | `rootfs/overlay` copiado | pacote com o overlay; `mkrootfs` instala; `pacman -Qkk` confere | 1 dia | placa = repositório por `pacman -Qkk` | — |
| **T49** ✅ | Corrigir as afirmações sobre o PanVK | A12 | 00-MASTER-PLAN e 06-GPU-VPU-NPU atualizados nesta sessão | 15 min | nenhuma contradição | — |
| **T50** ✅ | Avisar rede instável (barra superior: "rede instável" quando o RTT oscila > 60 ms) | A9 | com RTT do cliente variando acima de 60 ms (estatísticas do Sunshine), a barra superior mostra "rede instável: use cabo" | 2 h | aviso aparece com a TV no Wi-Fi | desligável |
| **T51** ✅ | Controle em modo errado (aviso em Controles para 3537:2106) | A13 | reconhecer IDs conhecidos sem interface de gamepad (`3537:2106`) e orientar a trocar o modo | 1 h | aviso na tela de Controles | — |

**Checklist de cada tarefa:** [ ] código + teste · [ ] CI verde · [ ] validado na placa com log/captura · [ ] documento atualizado · [ ] estado atualizado aqui.

---

## 11. Métricas

| Métrica | 29/11 | Hoje (30/11) | Meta 0.4 | Como medir |
|---|---|---|---|---|
| Reinícios inesperados por dia de uso | não medido | **3** | 0 | `journalctl --list-boots` |
| CI | verde | verde | verde + pacotes ARM64 | GitHub Actions |
| Testes automatizados | 62 | 152 | + `tools/hwtest` | unittest / placa |
| PS2 (Black) | não testado | 8,4 FPS | ≥ 30 FPS estáveis | contador do RetroArch/ARMSX2 |
| Jitter do stream na TV | não medido | picos de 260 ms (Wi-Fi) | < 20 ms (cabo) | `ping -D -i 0.01` |
| Capas na biblioteca | 0 | 32 de 35 | todas as encontráveis | `~/.cache/bigforlinx/covers` |
| Manutenção que exige SSH | toda | toda | nenhuma | T16 |

---

## 12. Próximos passos e fontes

**Ordem recomendada:** T42 → T44 (destrava o MangoHud) → T43 (com sua autorização para o ARMSX2) → T45 → T47 → T08/T48.

**Decisões que dependem de você:**
- autorizar a execução do ARMSX2 (binário de terceiros, GPL-3) na placa para o teste (T43);
- ligar a TV por cabo de rede (A9);
- trocar o modo do controle Zikway/GameSir (A13).

**Ainda a investigar:**
- a causa exata dos travamentos (precisa de ramoops ou console serial);
- o PanVK sob carga real;
- o comportamento com dois ou mais celulares transmitindo.

Fontes externas consultadas em 30/11/2026:
- [ARMSX2: repositório e versões](https://github.com/ARMSX2/ARMSX2) · [notas da 2.9.6 (PanVK em Bifrost)](https://armsx2.net/updates/2.9.6) · [requisitos](https://armsx2.net/docs/system-requirements)
- [GamingOnLinux: primeira versão Linux do ARMSX2 (07/2026)](https://www.gamingonlinux.com/2026/07/playstation-2-emulator-for-arm-devices-armsx2-gets-an-initial-linux-release/)
- [ROCKNIX PR #3681 (ARMSX2 como padrão)](https://github.com/ROCKNIX/distribution/pull/3681)
- [PCSX2 PR #11364 (ARM64 só com stubs de recompilador)](https://github.com/PCSX2/pcsx2/pull/11364)
- [Play!: compatibilidade do Black (#274)](https://github.com/jpd002/Play-Compatibility/issues/274) · [docs do core Play! no libretro](https://docs.libretro.com/library/play/)
- [Mesa: driver Panfrost/PanVK](https://docs.mesa3d.org/drivers/panfrost.html)
- [RetroArch: atribuição de jogadores por reserva de dispositivo (`tasks/task_autodetect.c`)](https://github.com/libretro/RetroArch/blob/v1.21.0/tasks/task_autodetect.c)
