# Testes de hardware (na placa)

Testes ponta a ponta que rodam **na OK3576-C** com dispositivos sintéticos, para validar o que os testes unitários (`tests/`) não alcançam: drivers, NetworkManager, o serviço `bigforlinx-padmap` e a própria interface.

Copie a pasta para a placa (`scp -r tools/hwtest big@PLACA:`) e rode cada teste pela sessão SSH. Nenhum deles toca na biblioteca, nos jogos nem nas conexões reais do usuário. Os testes criam e apagam os próprios controles virtuais, redes de laboratório e mapeamentos.

| Teste | O que valida | Como rodar |
|---|---|---|
| `padmap_e2e.py` | um controle genérico sintético com mapeamento salvo vira um Xbox 360 virtual, o físico é capturado, e botões, gatilhos, hat e analógicos são traduzidos | `python3 padmap_e2e.py` |
| `controller_wizard.py` | *Configurações › Controles*: o assistente de 21 etapas de ponta a ponta, salvo com o "A" recém-mapeado | com o launcher aberto: `python3 controller_wizard.py` (gera prints em `/tmp/wiz_*.png`) |
| `wifilab.sh` | laboratório Wi-Fi: 3 pontos de acesso (`mac80211_hwsim` + `hostapd`: WPA2 5 GHz, aberta, WPA3) num namespace, com DHCP, mais um rádio para o NetworkManager | `bash wifilab.sh up` · `bash wifilab.sh down` (precisa de `hostapd`, `dnsmasq`, `iw`, `wireless-regdb`) |
| `network_backend.py` | o backend da tela de Rede contra o laboratório: varredura, senha errada (não salva), WPA3, WPA2, aberta, reconexão, IP fixo + DNS aplicados, volta ao DHCP, esquecer | `sudo XDG_RUNTIME_DIR=/run/user/1000 python3 network_backend.py` |
| `network_hidden.py` | rede oculta (deixe a BF-Aberta oculta: `ignore_broadcast_ssid=1`) e a mensagem de senha errada no WPA3 | `sudo XDG_RUNTIME_DIR=/run/user/1000 python3 network_hidden.py` |
| `typekeys.py` | teclado virtual para dirigir a interface: nomes de teclas, pausas `+segundos` e `text:...` | `sudo python3 typekeys.py RIGHT ENTER +2 text:senha` |
| `streamed_pad_keys.py` + `pc_vpad_xy.py` | que códigos o controle virtual do Sunshine emite: o PC cria um pad Xbox 360 virtual e transmite com o Moonlight; a placa conta os códigos recebidos | na placa: `python3 streamed_pad_keys.py`; no PC: `python3 pc_vpad_xy.py &` e `moonlight stream PLACA Desktop` |

Cuidados aprendidos:

- **Não dirija a interface às cegas.** A tela de boas-vindas nem sempre aparece, e uma tecla fora de hora pode desligar o Wi-Fi ou abrir as configurações do cabo real. Confira um print antes de cada Enter. Prefira testar o backend direto, como `network_backend.py` faz.
- Pelo SSH, o NetworkManager pede autorização (a regra polkit vale só na sessão local do console); por isso os testes de backend usam `sudo`.
- Nunca deixe a placa transmitir do PC enquanto o PC transmite dela: os controles virtuais se replicam em laço. Reinicie o `bigforlinx-share` para limpar.
