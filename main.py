import asyncio
import base64
import hashlib
import hmac
import logging
import os
import re
import struct
import time
import uuid
from dataclasses import dataclass

import discord
import emoji
from dotenv import load_dotenv

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
log = logging.getLogger('crosschat')
load_dotenv()

WELCOME_MESSAGE_FILTER = os.getenv('WELCOME_MESSAGE_FILTER', '').strip()


def b64(value):
    return base64.b64encode(value.encode('utf-8')).decode('ascii')


def unb64(value):
    return base64.b64decode(value, validate=True).decode('utf-8')


@dataclass(frozen=True)
class Server:
    name: str
    host: str
    port: int
    secret: str


def load_config():
    token = os.environ['DISCORD_TOKEN'].strip()
    channel = int(os.environ['DISCORD_CHANNEL_ID'])
    indexes = sorted({int(match.group(1)) for key in os.environ
                      if (match := re.fullmatch(r'CROSSCHAT_SERVER_(\d+)_(?:NAME|HOST|PORT|SECRET)', key))})
    servers = []
    for index in indexes:
        prefix = f'CROSSCHAT_SERVER_{index}_'
        try:
            name = os.environ[prefix + 'NAME'].strip()
            host = os.environ[prefix + 'HOST'].strip()
            port = int(os.environ[prefix + 'PORT'].strip())
            secret = os.environ[prefix + 'SECRET'].strip()
        except (KeyError, ValueError) as exc:
            raise ValueError(f'Configuração incompleta ou inválida para {prefix}: confira NAME, HOST, PORT e SECRET.') from exc
        servers.append(Server(name, host, port, secret))
    if not token or not channel or not servers or any(not s.name or not s.host or not s.secret or s.secret == 'CHANGE-ME' or not 1 <= s.port <= 65535 for s in servers):
        raise ValueError('Configure token, canal e pelo menos um servidor com porta e chave válidas.')
    if len({s.name for s in servers}) != len(servers):
        raise ValueError('Os nomes dos servidores devem ser únicos.')
    return token, channel, servers


def sign(secret, value):
    digest = hmac.new(secret.encode(), value.encode(), hashlib.sha256).digest()
    return base64.b64encode(digest).decode()


async def exchange(server, kind, name='', message=''):
    nonce = uuid.uuid4().hex
    fields = f'D1|{kind}|{int(time.time())}|{nonce}|{b64(name)}|{b64(message)}'
    payload = (fields + '|' + sign(server.secret, fields)).encode()
    async with asyncio.timeout(8):
        reader, writer = await asyncio.open_connection(server.host, server.port)
        try:
            writer.write(struct.pack('!I', len(payload)) + payload)
            await writer.drain()
            size = struct.unpack('!I', await reader.readexactly(4))[0]
            if not 1 <= size <= 8192:
                raise ValueError('Resposta com tamanho inválido')
            reply = (await reader.readexactly(size)).decode('utf-8')
        finally:
            writer.close()
            await writer.wait_closed()
    parts = reply.split('|')
    if len(parts) != 6 or parts[0] != 'D1' or parts[1] != nonce or not hmac.compare_digest(sign(server.secret, '|'.join(parts[:-1])), parts[-1]):
        raise ValueError('Resposta não autenticada')
    return tuple(unb64(x) for x in parts[2:5])


def render_message(message):
    text = re.sub(r'<a?:[a-zA-Z0-9_]+:\d+>', '[emoji]', message.clean_content)
    text = emoji.replace_emoji(text, replace='[emoji]')
    text = re.sub(r'\[([^\]]+)\]\((https?://[^)]+)\)', r'\1 (\2)', text)
    text = re.sub(r'(\*\*|__|~~|\|\||`)(.+?)\1', r'\2', text)
    text = re.sub(r'(?<!\w)([*_])([^\s].*?[^\s])\1(?!\w)', r'\2', text)
    text = re.sub(r'\s+', ' ', text).strip()
    notices = []
    for attachment in message.attachments[:3]:
        kind = (attachment.content_type or '').lower()
        filename = re.sub(r'[\r\n<>]', '', attachment.filename)[:80]
        if kind.startswith('image/gif') or filename.lower().endswith('.gif'):
            notices.append('[GIF anexado]')
        elif kind.startswith('image/') or filename.lower().endswith(('.png', '.jpg', '.jpeg', '.webp', '.bmp')):
            notices.append('[imagem anexada]')
        else:
            notices.append(f'[arquivo: {filename}]')
    if len(message.attachments) > 3:
        notices.append('[outros anexos]')
    if message.stickers:
        notices.append('[figurinha]')
    if message.reference:
        text = '[resposta] ' + text
    return ' '.join([text] + notices).strip()[:500]


class Bridge(discord.Client):
    def __init__(self, channel_id, servers):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(intents=intents, allowed_mentions=discord.AllowedMentions.none())
        self.channel_id = channel_id
        self.servers = servers
        self.queues = {s.name: asyncio.Queue(maxsize=200) for s in servers}
        self.tasks = []

    async def setup_hook(self):
        self.tasks = [asyncio.create_task(self.worker(server)) for server in self.servers]

    async def close(self):
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        await super().close()

    async def on_ready(self):
        log.info('Conectado ao Discord como %s', self.user)

    async def on_message(self, message):
        if message.channel.id != self.channel_id or message.author.bot or message.webhook_id:
            return
        text = render_message(message)
        if not text:
            return
        name = re.sub(r'[\r\n<>]', '', message.author.display_name)[:100]
        for server in self.servers:
            try:
                self.queues[server.name].put_nowait((name, text))
            except asyncio.QueueFull:
                log.warning('Fila cheia para %s; mensagem descartada', server.name)

    async def worker(self, server):
        await self.wait_until_ready()
        queue = self.queues[server.name]
        while not self.is_closed():
            try:
                if not queue.empty():
                    name, message = queue.get_nowait()
                    try:
                        await exchange(server, 'send', name, message)
                    finally:
                        queue.task_done()
                origin, author, text = await exchange(server, 'poll')
                if text and not (WELCOME_MESSAGE_FILTER and WELCOME_MESSAGE_FILTER.casefold() in text.casefold()):
                    channel = self.get_channel(self.channel_id) or await self.fetch_channel(self.channel_id)
                    await channel.send(f'[{origin}] {author}: {text}'[:2000], allowed_mentions=discord.AllowedMentions.none())
                await asyncio.sleep(0.5 if not queue.empty() or text else 2)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.warning('Falha na ponte %s: %s', server.name, exc)
                await asyncio.sleep(5)


if __name__ == '__main__':
    token, channel_id, servers = load_config()
    Bridge(channel_id, servers).run(token, log_handler=None)
