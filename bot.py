
import discord
from discord.ext import commands
from dotenv import load_dotenv
import yt_dlp
import asyncio
import os
import re
import tempfile
import subprocess
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")
LIMITE_MB = 25

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)

PADRAO_LINK = re.compile(r"https?://[^\s<>]+")


def log(mensagem):
    """Imprime eventos com horário e força a saída imediata no CMD."""
    horario = datetime.now().strftime("%H:%M:%S")
    print(f"[{horario}] {mensagem}", flush=True)


def progresso_yt_dlp(dados):
    estado = dados.get("status")

    if estado == "downloading":
        baixado = dados.get("downloaded_bytes", 0)
        total = dados.get("total_bytes") or dados.get("total_bytes_estimate")
        velocidade = dados.get("speed")
        eta = dados.get("eta")

        if total:
            percentual = baixado / total * 100
            texto = (
                f"Download: {percentual:.1f}% "
                f"({baixado / 1024 / 1024:.1f}/{total / 1024 / 1024:.1f} MiB)"
            )
        else:
            texto = f"Download: {baixado / 1024 / 1024:.1f} MiB"

        if velocidade:
            texto += f" | {velocidade / 1024 / 1024:.2f} MiB/s"
        if eta is not None:
            texto += f" | ETA: {eta}s"

        agora = datetime.now().timestamp()
        anterior = dados.get("_ultimo_log", 0)
        if agora - anterior >= 1 or (total and baixado >= total):
            log(texto)
            dados["_ultimo_log"] = agora

    elif estado == "finished":
        log("Download concluído. Iniciando conversão/pós-processamento...")


def hook_pos_processamento(dados):
    estado = dados.get("status", "desconhecido")
    etapa = dados.get("postprocessor", "FFmpeg")
    log(f"Conversão ({etapa}): {estado}")


class LoggerYtDlp:
    def debug(self, mensagem):
        if mensagem and not mensagem.startswith("[debug]"):
            log(f"yt-dlp: {mensagem}")

    def warning(self, mensagem):
        log(f"AVISO yt-dlp: {mensagem}")

    def error(self, mensagem):
        log(f"ERRO yt-dlp: {mensagem}")



def plataforma_permitida(url):
    host = (urlparse(url).hostname or "").lower()

    if host == "youtu.be" or host == "youtube.com" or host.endswith(".youtube.com"):
        return True

    if host == "soundcloud.com" or host.endswith(".soundcloud.com"):
        return True

    return False



def obter_duracao_segundos(arquivo):
    """Obtém a duração real do arquivo usando ffprobe."""
    comando = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(arquivo)
    ]
    resultado = subprocess.run(
        comando, capture_output=True, text=True, timeout=60
    )
    if resultado.returncode != 0:
        raise RuntimeError(
            f"Não foi possível ler a duração de {arquivo.name}: "
            f"{(resultado.stderr or '')[-400:]}"
        )
    try:
        duracao = float(resultado.stdout.strip())
    except (TypeError, ValueError):
        raise RuntimeError(f"Duração inválida para {arquivo.name}.")
    if duracao <= 0:
        raise RuntimeError(f"Duração inválida para {arquivo.name}.")
    return duracao


def converter_mp3_dentro_limite(origem, limite_bytes):
    """
    Converte a origem para MP3. Se a origem já for maior que o limite,
    começa com bitrate mais conservador. Em todos os casos verifica o MP3
    final e reduz novamente se necessário.
    """
    tamanho_origem = origem.stat().st_size
    duracao = obter_duracao_segundos(origem)
    limite_mb = limite_bytes / (1024 * 1024)

    # Reserva margem para cabeçalho/tag e pequenas variações do encoder.
    bitrate_max_estimado = int((limite_bytes * 8 / duracao / 1000) * 0.90)
    bitrate_max_estimado = max(16, min(192, bitrate_max_estimado))

    if tamanho_origem > limite_bytes:
        bitrate_inicial = min(128, bitrate_max_estimado)
        log(
            f"Origem acima do limite: {tamanho_origem / 1024 / 1024:.2f} MiB. "
            f"Começando em {bitrate_inicial} kbps."
        )
    else:
        bitrate_inicial = min(192, bitrate_max_estimado)
        log(
            f"Origem: {tamanho_origem / 1024 / 1024:.2f} MiB. "
            f"Começando em {bitrate_inicial} kbps."
        )

    destino = origem.with_suffix(".mp3")
    tentativas = [bitrate_inicial]
    for valor in (160, 128, 112, 96, 80, 64, 48, 32, 24, 16):
        if valor < bitrate_inicial and valor not in tentativas:
            tentativas.append(valor)

    for bitrate in tentativas:
        temporario = destino.with_name(f"{destino.stem}_{bitrate}k.tmp.mp3")
        comando = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(origem), "-vn", "-codec:a", "libmp3lame",
            "-b:a", f"{bitrate}k", "-map_metadata", "0", str(temporario)
        ]

        log(f"Convertendo {origem.name} em {bitrate} kbps...")
        try:
            resultado = subprocess.run(
                comando, capture_output=True, text=True, timeout=1800
            )
        except subprocess.TimeoutExpired:
            temporario.unlink(missing_ok=True)
            log(f"FFmpeg excedeu 30 minutos em {bitrate} kbps.")
            continue

        if (resultado.returncode != 0 or not temporario.exists()
                or temporario.stat().st_size == 0):
            detalhe = (resultado.stderr or "erro desconhecido")[-500:]
            log(f"FFmpeg falhou em {bitrate} kbps: {detalhe}")
            temporario.unlink(missing_ok=True)
            continue

        tamanho_final = temporario.stat().st_size
        log(
            f"MP3 em {bitrate} kbps: "
            f"{tamanho_final / 1024 / 1024:.2f} MiB "
            f"(limite: {limite_mb:.2f} MiB)."
        )

        if tamanho_final <= limite_bytes:
            temporario.replace(destino)
            log(f"APROVADO: {destino.name} em {bitrate} kbps.")
            return destino, tamanho_final

        log(f"MP3 ainda acima do limite; reduzindo bitrate.")
        temporario.unlink(missing_ok=True)

    raise RuntimeError(
        f"Não foi possível deixar {origem.name} abaixo de {limite_mb:.2f} MiB, "
        "mesmo após reduzir até 16 kbps."
    )


def baixar_playlist_ou_mp3(url, pasta, limite_bytes):
    """Baixa até 30 faixas e converte cada origem para MP3 dentro do limite."""
    modelo = str(Path(pasta) / "%(playlist_index)03d - %(title).100s.%(ext)s")
    log(f"Iniciando yt-dlp para: {url}")
    opcoes = {
        "format": "bestaudio/best",
        "outtmpl": modelo,
        "noplaylist": False,
        "playlistend": 30,
        "ignoreerrors": False,
        "quiet": True,
        "no_warnings": False,
        "logger": LoggerYtDlp(),
        "progress_hooks": [progresso_yt_dlp],
    }

    log("Download iniciado. A conversão será feita separadamente com verificação de tamanho.")
    try:
        with yt_dlp.YoutubeDL(opcoes) as ydl:
            info = ydl.extract_info(url, download=True)
    except yt_dlp.utils.DownloadError as erro:
        mensagem = str(erro)
        if "403" in mensagem or "Forbidden" in mensagem:
            raise RuntimeError(
                "A plataforma recusou o download (HTTP 403). "
                "Use um arquivo próprio/autorizado ou uma fonte que permita o download."
            ) from erro
        raise RuntimeError(f"Falha no download: {mensagem}") from erro

    if not info:
        raise RuntimeError("Não foi possível obter informações desse link.")

    titulo = info.get("title") or "playlist"
    extensoes_audio = {".webm", ".m4a", ".opus", ".ogg", ".wav", ".flac", ".aac", ".mp3"}
    origens = sorted(
        p for p in Path(pasta).iterdir()
        if p.is_file() and p.suffix.lower() in extensoes_audio
        and not p.name.endswith(".part")
        and "_temp" not in p.name
    )

    if not origens:
        raise FileNotFoundError("Nenhum arquivo de áudio foi baixado.")

    mp3s = []
    for indice, origem in enumerate(origens, start=1):
        log(f"Preparando faixa {indice}/{len(origens)}: {origem.name}")
        mp3, tamanho = converter_mp3_dentro_limite(origem, limite_bytes)
        mp3s.append(mp3)
        log(f"Faixa {indice}/{len(origens)} pronta: {tamanho / 1024 / 1024:.2f} MiB.")

    return mp3s, titulo


@bot.event
async def on_ready():
    log(f"Conectado como {bot.user}")


@bot.command()
async def teste(ctx):
    await ctx.send("Estou funcionando!")


def nome_thread_seguro(titulo):
    texto = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode("ascii")
    texto = re.sub(r"[^a-zA-Z0-9-]+", "-", texto.lower()).strip("-")
    return ("playlist-" + (texto or "sem-nome"))[:95]


@bot.event
async def on_message(message):
    if message.author.bot:
        return

    links = PADRAO_LINK.findall(message.content)

    for url in links:
        url = url.rstrip(".,!?)]}")

        if not plataforma_permitida(url):
            continue

        aviso = await message.reply("⏳ Analisando o link e preparando os MP3...")

        try:
            if message.guild is None:
                await aviso.edit(content="❌ Envie o link em um servidor do Discord, não em mensagem privada.")
                continue

            log(f"Link recebido de {message.author}.")
            log("Criando pasta temporária para os arquivos.")

            with tempfile.TemporaryDirectory() as pasta:
                log("Pasta temporária criada. Iniciando download/conversão.")
                limite_discord = message.guild.filesize_limit
                limite_configurado = LIMITE_MB * 1024 * 1024
                limite_com_margem = int(min(limite_discord, limite_configurado) * 0.95)

                tarefa_download = asyncio.create_task(
                    asyncio.to_thread(
                        baixar_playlist_ou_mp3, url, pasta, limite_com_margem
                    )
                )
                try:
                    arquivos, titulo = await asyncio.shield(tarefa_download)
                except asyncio.CancelledError:
                    log(
                        "Interrupção recebida. Aguardando a thread terminar "
                        "antes de limpar a pasta temporária."
                    )
                    try:
                        await tarefa_download
                    except Exception as erro_download:
                        log(f"Download terminou com erro durante a interrupção: {erro_download}")
                    raise

                log(f"Download/conversão concluídos. Arquivos encontrados: {len(arquivos)}.")

                # Playlists são organizadas em uma thread vinculada à mensagem de status.
                # Se o bot não tiver permissão para criar threads, usa o canal original.
                eh_playlist = len(arquivos) > 1
                canal = message.channel
                if eh_playlist:
                    log(f"Detectada playlist/faixa múltipla: {titulo}. Tentando criar thread.")
                    try:
                        nome = nome_thread_seguro(titulo)
                        canal = await aviso.create_thread(
                            name=nome,
                            auto_archive_duration=1440
                        )
                        log(f"Thread criada: {canal.name} ({canal.id}).")
                    except (discord.Forbidden, discord.HTTPException) as erro_thread:
                        log(f"Não foi possível criar thread ({erro_thread}). Usando o canal original.")
                        canal = message.channel
                else:
                    log("Detectado arquivo único. Usando o canal onde o link foi enviado.")

                enviados = 0
                falhas = 0
                total = len(arquivos)

                log(f"Preparação concluída: {total} faixa(s). Iniciando envio para o Discord.")
                await aviso.edit(
                    content=f"📥 Preparando **{titulo}**: {total} faixa(s) encontrada(s)."
                )

                for indice, arquivo_original in enumerate(arquivos, start=1):
                    try:
                        log(f"Faixa {indice}/{total}: verificando tamanho de {arquivo_original.name}")
                        arquivo = arquivo_original
                        tamanho_final = arquivo.stat().st_size
                        if tamanho_final > limite_com_margem:
                            raise RuntimeError(
                                f"MP3 excedeu o limite após a conversão: "
                                f"{tamanho_final / 1024 / 1024:.2f} MiB."
                            )
                        log(f"Faixa {indice}/{total}: pronta para envio ({tamanho_final / 1024 / 1024:.2f} MiB).")
                        nome_base = re.sub(r'[\\/:*?"<>|]', "_", arquivo.stem)[:90]
                        log(f"Faixa {indice}/{total}: enviando ao Discord...")
                        anexo = discord.File(arquivo, filename=f"{nome_base}.mp3")
                        try:
                            await canal.send(
                                content=f"🎵 **{indice}/{total} — {nome_base}**",
                                file=anexo
                            )
                        finally:
                            anexo.close()
                        enviados += 1
                        log(f"Faixa {indice}/{total}: enviada com sucesso.")
                    except Exception as erro_faixa:
                        falhas += 1
                        log(f"FALHA na faixa {indice}/{total}: {erro_faixa}")

                    await aviso.edit(
                        content=(
                            f"⏳ **{titulo}**\n"
                            f"Enviadas: {enviados}/{total} | Falhas: {falhas}"
                        )
                    )

                destino_texto = f"<#{canal.id}>"
                log(
                    f"Processamento finalizado. Enviadas: {enviados}/{total}; "
                    f"falhas: {falhas}. Canal: {canal.id}"
                )

                await aviso.edit(
                    content=(
                        f"✅ **Processamento concluído!**\n"
                        f"Playlist/faixa: **{titulo}**\n"
                        f"Enviadas: **{enviados}/{total}** | Falhas: **{falhas}**\n"
                        f"Canal: {destino_texto}"
                    )
                )

        except asyncio.CancelledError:
            log("Evento cancelado. O bot está sendo encerrado/interrompido.")
            raise
        except Exception as erro:
            log(f"ERRO GERAL: {type(erro).__name__}: {erro}")
            mensagem_erro = str(erro)
            if "HTTP 403" in mensagem_erro or "Forbidden" in mensagem_erro:
                resposta = (
                    "❌ A plataforma recusou o download (HTTP 403). "
                    "O bot não consegue continuar com esse link. "
                    "Use outra fonte que permita o download e para a qual você tenha autorização."
                )
            else:
                resposta = (
                    f"❌ Falha ao processar: {type(erro).__name__}: {mensagem_erro[:700]}"
                )
            await aviso.edit(content=resposta)

    await bot.process_commands(message)


if not TOKEN:
    raise RuntimeError("DISCORD_TOKEN não encontrado no .env")

bot.run(TOKEN)
