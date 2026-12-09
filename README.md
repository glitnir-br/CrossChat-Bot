# CrossChat Bot

Bot independente para encaminhar mensagens entre um canal do Discord e os servidores Valheim com CrossChat. Usa Python 3.11 ou superior e discord.py, como o Glitnir Bot.

## Instalação

1. Crie uma aplicação e um bot no Discord Developer Portal. Ative **Message Content Intent** na página Bot e instale o bot no servidor com permissão para ver o canal e enviar mensagens.
2. Instale as dependências com `python -m pip install -r requirements.txt`.
3. Copie `.env.example` para `.env`, configure o token e o ID do canal. Não compartilhe o token ou o `.env`.
4. Configure as variáveis `CROSSCHAT_SERVER_1_NAME`, `HOST`, `PORT` e `SECRET` e as equivalentes com `SERVER_2`, seguindo o `.env.example`. Use o endereço e a porta TCP do listener CrossChat; `SECRET` deve corresponder a `[Discord] SharedSecret` no servidor indicado. Use chaves aleatórias longas, diferentes da chave entre servidores. Para adicionar outro servidor, repita as quatro variáveis usando outro número. Para usar apenas um servidor, remova as quatro variáveis do segundo.
5. Inicie com `python main.py`. Os servidores devem permitir conexões TCP do bot às portas configuradas.

Em cada servidor habilite `[Discord] Enabled = true` e configure `[Discord] SharedSecret`. Reinicie os servidores após atualizar o plugin. Use a mesma versão atualizada do plugin em servidores e clientes, conforme as instruções do CrossChat.

Se estiver atualizando de uma versão anterior, substitua a antiga variável `CROSSCHAT_SERVERS` pelas variáveis individuais indicadas no `.env.example` e reinicie o bot.

## Funcionamento

O bot consulta cada servidor independentemente: mensagens locais `/s` chegam uma vez ao Discord; mensagens de usuários no canal são enviadas a cada servidor. Mensagens de outros bots e webhooks são ignoradas. Menções são desativadas nas publicações. Imagens e arquivos não são transferidos ao jogo: são representados por avisos em texto, como `[imagem anexada]` e `[arquivo: mapa.pdf]`. Emojis aparecem como `[emoji]`. As mensagens para o jogo são limitadas a 500 caracteres.

Para ignorar mensagens de boas-vindas enviadas pelo jogo, configure `WELCOME_MESSAGE_FILTER="Bem-Vindo a Glitnir Awakening!"` no `.env`. Toda mensagem do jogo que contiver esse trecho será ignorada, sem diferenciar letras maiúsculas de minúsculas, mesmo que haja outros textos antes ou depois. Deixe a variável vazia ou remova-a para desativar o filtro. O filtro não se aplica às mensagens enviadas do Discord para o jogo.

## Rede e limitações

As conexões TCP são autenticadas por HMAC, **mas não são criptografadas**. Use uma rede privada/VPN ou um túnel TLS entre o bot e cada servidor; não exponha essa comunicação em texto puro na internet. O endereço configurado deve apontar para o túnel quando ele for usado. Confirme que sua hospedagem permite conexões TCP de saída para as portas escolhidas.

As filas ficam apenas em memória e são limitadas. Mensagens podem ser perdidas em falhas, desconexões ou reinícios; não há histórico nem garantia de entrega. A chave não impede que quem controla um servidor veja as mensagens direcionadas a ele. Mantenha os relógios sincronizados (tolerância de 120 segundos). Esta integração precisa de uma versão compatível do CrossChat; versões antigas não possuem o protocolo D1.
