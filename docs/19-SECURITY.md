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

## Pendente

- primeiro acesso: definir a senha do usuário `big` no assistente inicial;
- assinatura dos pacotes próprios (repositório `[bigforlinx]`) e das imagens;
- SBOM (CycloneDX) gerado a partir de `manifest.txt` na CI;
- secure boot / dm-verity: só no modo appliance, porque exige gravar chaves no
  OTP (operação irreversível, que precisa de autorização específica).
