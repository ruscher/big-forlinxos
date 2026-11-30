# Remote Play 30 — Recomendações

**O que o pedido esquece.** O papel natural desta placa é *cliente*. Ela não
tem encoder de vídeo utilizável hoje ([03](03-HARDWARE-ANALYSIS.md)), então
"compartilhar o console", amigos jogando *nela* e sessões simultâneas não são
"falta de implementação": são limites de hardware/kernel. Prometer isso seria
apresentar funcionalidade fictícia.

**Prioridades recomendadas (em ordem):**

1. **"Jogue pelo PC" (diferencial único).** O importador já detecta jogos de
   PS3/Xbox/Switch que a placa não roda; o card desses jogos deve oferecer
   abri-los no PC pareado (Sunshine com o jogo na biblioteca). Une a
   biblioteca local e o Remote Play de um jeito que nenhum concorrente faz.
2. **Descoberta de PCs no Hub** (mDNS + ZeroTier, módulos do BRP) e **PIN
   nativo** (o console mostra o PIN; o PC confirma), sem abrir o app GTK.
3. **Wake-on-LAN do PC** antes de transmitir (o MAC já está no cache do Moonlight).
4. **Headscale como servidor de login**: entrada da URL + QR do link.
5. **Big Console Companion (web)** — só com: HTTPS com certificado próprio
   fixado no primeiro pareamento (TOFU via QR), token de alta entropia por
   dispositivo, aprovação no console pelo controle, CSRF/escopo por operação,
   *rate limit*, sem endpoint que execute comandos. Servidor leve (aiohttp ou
   a própria pilha Qt) iniciado sob demanda, nunca exposto fora da VPN/LAN.
   É o maior item de segurança do plano; merece revisão própria.
6. **Servidor (Sunshine) quando houver encoder**: acompanhar o driver rkvenc
   mainline; até lá, um modo "720p retrô" em software só se o usuário quiser,
   com o custo de CPU mostrado.

**Duplicação BRP × Big ForlinxOS.** Manter a regra desta etapa: a lógica vive
no BRP (GTK-free), o console só tem a camada QML. Sugestão para o BRP:
publicar o backend como pacote separado (`big-remote-play-core`, sem GTK) —
hoje o console instala GTK 4 + libadwaita só para importar módulos puros.

**Latência.** Já no melhor caminho (HEVC, VPU, zero-copy). O próximo ganho é
de rede: preferir conexão direta no Tailscale (mostrar quando está por relay,
dado real de `tailscale status`) e cabo nas duas pontas.

**Pendências que dependem de você:** fazer login no Tailscale pelo QR (valida
a fase 3); um Network ID de ZeroTier para testar; um PC com jogos na
biblioteca do Sunshine (valida a biblioteca do PC); decidir sobre privilégio
sem senha (regra do PolicyKit) × com senha (atual).
