# Discord Music Bot

Bot para Discord desenvolvido em Python que identifica links do YouTube e SoundCloud enviados em servidores, baixa o áudio com `yt-dlp`, converte as faixas para MP3 com FFmpeg e publica os arquivos no Discord. Playlists são organizadas em uma thread para manter o canal principal mais limpo.

> **Uso responsável:** utilize o bot somente com áudios que você criou, possui ou tem autorização para baixar e compartilhar. Respeite os direitos autorais, os termos das plataformas e as regras do Discord. Este projeto não oferece garantia de disponibilidade de download: as plataformas podem alterar seus sistemas e bloquear solicitações.

## Funcionalidades

- Reconhece links do YouTube e SoundCloud em mensagens.
- Processa links individuais e playlists de até 30 faixas.
- Converte o áudio para MP3 usando FFmpeg.
- Ajusta o bitrate e verifica o tamanho final antes do envio.
- Considera o limite de anexos do servidor e mantém uma margem de segurança.
- Cria uma thread para organizar os arquivos de playlists; se não conseguir, utiliza o canal original.
- Exibe logs no terminal com horário, progresso, velocidade e estimativa de download quando disponíveis.
- Armazena os arquivos em uma pasta temporária, removida ao final do processamento.
- Mantém o token do Discord em variável de ambiente, fora do código-fonte.

## Tecnologias

- Python
- [discord.py](https://discordpy.readthedocs.io/)
- [yt-dlp](https://github.com/yt-dlp/yt-dlp)
- [FFmpeg](https://ffmpeg.org/)
- [python-dotenv](https://pypi.org/project/python-dotenv/)

## Requisitos

- Python 3.10 ou superior.
- FFmpeg instalado e disponível no `PATH` do sistema. O executável `ffprobe` também precisa estar disponível.
- Uma aplicação/bot criado no [Discord Developer Portal](https://discord.com/developers/applications).
- Acesso à configuração de intents do bot no Developer Portal.

## Instalação

1. Clone o repositório:

   ```bash
   git clone https://github.com/EuBrianTa/Discord-Downloader-Music-Bot.git
   cd Discord-Downloader-Music-Bot
   ```

2. Crie e ative um ambiente virtual (recomendado):

   **Windows (PowerShell):**

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   **Linux/macOS:**

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. Instale as dependências Python:

   ```bash
   python -m pip install -r requirements.txt
   ```

4. Copie `.env.example` para `.env` e preencha o token:

   ```env
   DISCORD_TOKEN=seu_token_real
   ```

   Nunca publique o arquivo `.env` nem compartilhe seu token. Se ele for exposto, regenere-o no Discord Developer Portal.

5. No Discord Developer Portal, habilite **Message Content Intent** na página **Bot > Privileged Gateway Intents**. Sem essa opção, o bot não conseguirá ler os links enviados nas mensagens.

6. Inicie o bot:

   ```bash
   python bot.py
   ```

## Permissões do bot

Conceda somente as permissões necessárias ao bot no servidor:

- View Channels (Visualizar canais)
- Send Messages (Enviar mensagens)
- Read Message History (Ler histórico de mensagens)
- Attach Files (Anexar arquivos)
- Create Public Threads (Criar threads públicas), para organizar playlists
- Send Messages in Threads (Enviar mensagens em threads)

Se a criação de threads não estiver disponível, o bot tenta enviar os arquivos no canal original. Não é necessário conceder **Administrator**.

## Como usar

Envie uma URL do YouTube ou SoundCloud em um canal ao qual o bot tenha acesso. O bot responde com o andamento e, quando terminar, publica os MP3. Para testar a conexão, use:

```text
!teste
```

## Limitações e observações

- O processamento de playlists está limitado a 30 faixas por link.
- O tamanho máximo de cada arquivo é limitado pelo menor valor entre a configuração do projeto e o limite de anexos informado pelo servidor, com uma margem de segurança.
- Áudios longos podem exigir bitrate menor, o que reduz a qualidade sonora.
- Erros HTTP 403, mudanças nas plataformas, restrições regionais e conteúdo indisponível podem impedir o download.
- FFmpeg e ffprobe são dependências do sistema; instalá-las via `pip` não substitui a instalação dos executáveis.
- O bot processa mensagens em servidores, não em conversas privadas.

## Estrutura do projeto

```text
Discord-Music-Bot/
├── bot.py
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

## Contribuições

Sugestões e melhorias são bem-vindas. Abra uma *issue* descrevendo o problema ou envie um *pull request*.

---

Projeto de portfólio desenvolvido para fins educacionais.
