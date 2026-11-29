# 19 — Segurança

## O que o sistema de fábrica tinha (relatório de diagnóstico)

RCE root sem senha via HTTP (`execute-command.php`), ADB root por TCP sem
autenticação, FTP anônimo, DNS aberto, hash MD5 da senha root, navegador demo
como root com `--no-sandbox` e nenhum firewall. **Nada disso existe no Big
ForlinxOS**, porque o sistema é construído do zero a partir de pacotes e
nenhum serviço de demonstração é instalado.

## Linha de base do Big ForlinxOS (implementada no overlay/build)

| Controle | Implementação |
|---|---|
| Sem login root | `passwd -l root`; `PermitRootLogin no` |
| SSH só por chave | `PasswordAuthentication no`, `KbdInteractiveAuthentication no`, `AuthenticationMethods publickey`, `MaxAuthTries 3` |
| Usuário sem privilégios para a sessão | `big` (uid 1000); a GUI e os jogos nunca rodam como root |
| Elevação | `sudo` para `wheel` com senha; `NOPASSWD` só nas imagens `--dev` |
| Firewall default-deny | `nftables`: entra só o que é estabelecido/relacionado, ICMP, SSH 22, mDNS 5353 e DHCPv6; serviços opcionais adicionam regras em `/etc/nftables.d/` |
| Logs persistentes e limitados | journald `SystemMaxUse=64M`, retenção de 1 mês |
| Watchdog | `RuntimeWatchdogSec=30s`: um sistema travado reinicia sozinho |
| Memória | zram + `systemd-oomd`; sem swap em eMMC |
| Rede | sem rota por NIC sem link; ARP estrito (`arp_ignore=1`, `arp_announce=2`) |
| Integridade do build | tarball do Arch Linux ARM verificado por GPG (chave 68B3537F…BDBE6A6); pacotes assinados pelo pacman; manifesto de pacotes por imagem |
| Credenciais | a senha root original é considerada comprometida e não é usada. Nenhuma credencial em arquivo, script ou commit. O acesso de desenvolvimento usa uma chave Ed25519 dedicada |

## Assistente de primeiro uso (senha do administrador)

A imagem sai sem nenhuma senha utilizável: root bloqueado e `big` com `*`.
Assim, nada consegue administrar o aparelho até o primeiro uso. O assistente
(launcher, modo Jogos) pede a senha e o nome do dispositivo, com teclado na
tela navegável pelo controle ou por um teclado físico.

O passo privilegiado é `/usr/lib/bigforlinx/firstboot-helper`, que o launcher
chama com `sudo -n` (regra `NOPASSWD` em `/etc/sudoers.d/20-bigforlinx-firstboot`).

**Risco tratado:** uma regra `NOPASSWD` que define senhas deixaria qualquer
programa do usuário virar root. Por isso o helper exige, a cada chamada:

1. a flag `/var/lib/bigforlinx/firstboot`, criada pelo build e pertencente ao
   root (o usuário não consegue recriá-la);
2. para `set-password`: a senha da conta ainda bloqueada (`passwd -S` = `L`/`NP`).
   Depois de definida, o helper nunca mais define senha;
3. `finish` só remove a flag se a senha já existir.

Outras proteções:
- a senha vai pela entrada padrão, nunca pela linha de comando (não aparece no
  `ps`);
- 8 a 128 caracteres, sem caracteres de controle (o `chpasswd` usa o formato
  `usuário:senha`);
- nome do dispositivo validado como rótulo RFC 1123.

Depois do primeiro uso, a troca de senha (Configurações › Senha do
administrador) é um `sudo` comum autenticado pela senha atual (`sudo -S -k
chpasswd`). Não existe atalho privilegiado.

Janela residual: antes do primeiro uso, um programa malicioso rodando como
`big` poderia definir a senha antes do usuário. Num aparelho recém-gravado não
há programas de terceiros, então o risco é aceitável e documentado.

Testes de recusa executados na placa: sem a flag; sem sudo; senha curta; senha
com caractere de controle; nome inválido; `finish` sem senha; tentativa de
injeção no nome. Todos recusados, sem efeito colateral.

## Pendente

- assinatura dos pacotes próprios (repositório `[bigforlinx]`) e das imagens;
- SBOM (CycloneDX) gerado a partir de `manifest.txt` na CI;
- secure boot / dm-verity: só no modo appliance, porque exige gravar chaves no
  OTP (operação irreversível, que precisa de autorização específica).
