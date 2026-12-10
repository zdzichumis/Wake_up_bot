import os, asyncio, subprocess
from dotenv import load_dotenv
from pathlib import Path
from random import random
from time import time

import discord
from discord.ext import commands
from env_loading import _get_str_env, _get_int_env, _get_float_env, _get_path_env, _get_set_of_int_env
load_dotenv()

#Location of root
ROOT_DIR = _get_path_env("ROOT_DIR", expect="dir")

#Tokens and ids of guild and channels
TOKEN = _get_str_env("TOKEN")
GUILD_ID = _get_int_env("GUILD_ID")
CHANNEL_1_ID = _get_int_env("CHANNEL_1_ID")
CHANNEL_2_ID = _get_int_env("CHANNEL_2_ID")

#Guild roles
ADMIN_ROLE_ID = _get_int_env("ADMIN_ROLE_ID")
MODERATOR_ROLE_ID = _get_int_env("MODERATOR_ROLE_ID")
MEMBER_ROLE_ID = _get_int_env("MEMBER_ROLE_ID")

#wake_up command enviromental variables
TIME_DIFF = _get_int_env("TIME_DIFF")
RESPONSIVENESS = _get_float_env("RESPONSIVENESS")
BANNED_USERS=_get_set_of_int_env("BANNED_USERS")

#play command enviromental variables
AUDIO_DIR  = ROOT_DIR / _get_str_env("AUDIO_DIR")
FFMPEG_LOC = _get_path_env("FFMPEG_LOC", expect="file", executable=True)

def send_once(content, time_diff=TIME_DIFF):
    """
    Send `content` message on text channel if not sent in the last `time_diff` seconds.
    """
    
    print(f'Attempted to send message "{content}".')
    last_log, content_log = None, None

    log_file = ROOT_DIR / "logs" / "messages" / "last_message.log"

    log_file.touch(exist_ok=True)
    with open(log_file, "r", encoding="utf-8") as f:
        last_message_log = f.read()
    if last_message_log:
        last_log, _, content_log = last_message_log.partition(" ")

    now = time()
    if last_log and now - float(last_log) < time_diff:
        if random() < RESPONSIVENESS:
            return f"I am not keeping up with this nonsense, please slow down..."
        else:
            return None
    else:
        with open(log_file, "w", encoding="utf-8") as f:
            f.write(f"{now} {content}")
        print("Logs were updated.")
        return content

intents = discord.Intents.default()
intents.members = True
intents.voice_states = True
intents.message_content = True

def create_bot():
    """
    Creates a new instance of the bot.
    """

    bot = commands.Bot(command_prefix='apz/', intents=intents)
    bot._disconnect_future = None
    bot._playback_token = 0

    def _cancel_pending_disconnect():
        fut = getattr(bot, "_disconnect_future", None)
        if fut is not None and not fut.done():
            fut.cancel()
        bot._disconnect_future = None

    @bot.event
    async def on_ready():
        print(f"Logged in as {bot.user} (id: {bot.user.id})")
    
    @bot.command()
    async def close(ctx):
        """
        Closes the current instance of the bot.
        """
         
        command_author_roles = {role.id for role in ctx.author.roles}
        if ADMIN_ROLE_ID in command_author_roles:
            print("Bot has been closed.")
            await bot.close()
        else:
            message_content = send_once("Only admin is allowed to use close command.")
            if message_content:
                await ctx.send(message_content)


    @bot.command()
    async def run(ctx, *, command, shell=False):
        """
        Executes a shell command on the server.
        """
        
        if shell:
            message_content = send_once("This parameter is not available.")
            if message_content:
                await ctx.send(message_content)

        command_author_roles = {role.id for role in ctx.author.roles}
        if ADMIN_ROLE_ID in command_author_roles:
            try:
                result = subprocess.run(command, shell=False, capture_output=True, 
                                        text=True, timeout=60)
                print("Shell command compiled.")
                code_output = result.stdout or "<no stdout>"
                message_content = send_once(f'Output: {code_output}')
                if message_content:
                    await ctx.send(message_content)
                if result.stderr:
                    message_content = send_once(f'Error: {result.stderr}')
                    if message_content:
                        await ctx.send(message_content)
            except Exception as e:
                message_content = send_once(f'An error occurred: {e}')
                if message_content:
                    await ctx.send(message_content)
        else:
            message_content = send_once("Only admin is allowed to use prompt commands.")
            if message_content:
                await ctx.send(message_content)
  
    @bot.command()
    async def wake_up(ctx, *, username: str):
        """
        Move a user between two channels rapidly for a short duration.
        """

        duration_time = 5.0
        frequency = 0.2
    
        main_guild = bot.get_guild(GUILD_ID)
        guild = ctx.guild if hasattr(ctx, "guild") else None
        
        if not guild:
            print("Server was not found.")
            return
        
        if guild == main_guild:
            print("Connected to Zdzich's Academy!")
    
        if guild != main_guild:
            print("Unverified server attempted to connect to the bot.")
            message_content = send_once("This server is not subscribed to use this command :( Ask server's admin to pay for access.")
            if message_content:
                await ctx.send(message_content)
            return
        
        command_author = ctx.author
        if command_author.id in BANNED_USERS:
            print("Banned user attempted to use wake_up command.")
            message_content = send_once(f"User '{command_author.name}' is banned from using this command for his EARLIER TRANSGRESSIONS...")
            await ctx.send(message_content)
            return

        command_author_roles = {role.id for role in command_author.roles}
        if not command_author_roles & {ADMIN_ROLE_ID, MODERATOR_ROLE_ID, MEMBER_ROLE_ID}:
            print("User without a sufficient role attempted to use wake_up command.")
            message_content = send_once(f"User '{command_author.name}' does not have the permitions necessary to use this command:(")
            await ctx.send(message_content)
            return
   
        member = discord.utils.find(lambda m: m.name == username or m.nick == username, guild.members)
    
        if not member:
            print(f"User attempted to wake_up user '{username}' which was not found.")
            message_content = send_once(f"User '{username}' not found.")
            if message_content:
                await ctx.send(message_content)
            return
 
        member_roles={role.id for role in member.roles}
        if ADMIN_ROLE_ID in member_roles:
            print(f"User attempted to wake_up the admin.")
            message_content = send_once("The server's admin is immune to this command!")
            if message_content:
                await ctx.send(message_content)
            return
    
        if not member.voice or not member.voice.channel:
            print(f"User attempted to wake_up user '{username}' which was not on a voice channel.")
            message_content = send_once(f'User "{username}" is not currently on any channel to be awoken :(')
            if message_content:
                await ctx.send(message_content)
            return
    
        channel1 = guild.get_channel(CHANNEL_1_ID)
        channel2 = guild.get_channel(CHANNEL_2_ID)
    
        if not channel1 or not channel2:
            print(f"IDs of unlimited channels were incorrect.")
            message_content = send_once("Someone messed around with IDs of unlimited channels... Ask admin for help.")
            if message_content:
                await ctx.send(message_content)
            return
    
        end_time = asyncio.get_event_loop().time() + duration_time
    
        try:
            print(f"Attempting to wake_up user '{username}'.")
            while asyncio.get_event_loop().time() < end_time:
                await member.move_to(channel1)
                await asyncio.sleep(frequency)
                await member.move_to(channel2)
                await asyncio.sleep(frequency)
        except discord.DiscordException as e:
            print(f"Attempt to wake_up user '{username}' yielded an error {e}.")
            message_content = send_once(f"An error occurred while waking up the user {username} (probably the spaghetti code's fault).")
            if message_content:
                await ctx.send(message_content)
            return
    
        message_content = send_once(f"User {username} was waken up, hopefully :)")
        if message_content:
            await ctx.send(message_content)

    async def _disconnect_after_delay(vc: discord.VoiceClient, delay: float, token: int):
        """
        Disconnects only if no newer playback session has started.
        """
        try:
            await asyncio.sleep(delay)

            if getattr(bot, "_playback_token", None) != token:
                return

            if vc.is_connected() and not vc.is_playing() and not vc.is_paused():
                print(f"Disconnecting from a channel with id {vc.channel.id}.")
                await vc.disconnect()

        except asyncio.CancelledError:
            pass

    @bot.command()
    async def play(ctx, *, filename: str):
        """
        Play audio from a file with given name if it is available.
        """

        delay_time = 5

        main_guild = bot.get_guild(GUILD_ID)
        guild = ctx.guild if hasattr(ctx, "guild") else None
        
        if not guild:
            print("Server was not found.")
            return
        
        if guild == main_guild:
            print("Connected to Zdzich's Academy!")
    
        if guild != main_guild:
            print("Unverified server attempted to connect to the bot.")
            message_content = send_once("This server is not subscribed to use this command :( Ask server's admin to pay for access.")
            if message_content:
                await ctx.send(message_content)
            return

        command_author = ctx.author
        command_author_roles = {role.id for role in command_author.roles}
        if not command_author_roles & {ADMIN_ROLE_ID, MODERATOR_ROLE_ID, MEMBER_ROLE_ID}:
            print("User without a sufficient role attempted to use wake_up command.")
            message_content = send_once(f"User '{command_author.name}' does not have the permitions necessary to use this command:(")
            await ctx.send(message_content)
            return
    
        if not ctx.author.voice or not ctx.author.voice.channel:
            print(f"User attempted to play a sound while not on a voice channel.")
            message_content = send_once("You need to be connected to a voice channel to play anything.")
            if message_content:
                await ctx.send(message_content)
            return
    
        filename = filename.strip()
        if not filename.lower().endswith(".mp3"):
            print(f"The .mp3 extension was added to the requested sound {filename}.")
            filename += ".mp3"

        file_path = AUDIO_DIR / filename
        if not file_path.exists():
            print(f"A sound {filename} provided by user was not found.")
            message_content = send_once(f"No audio found fitting the requested'{filename}'.")
            if message_content:
                await ctx.send(message_content)
            return
    
        voice_channel = ctx.author.voice.channel
        voice_client = ctx.guild.voice_client

        try:
            _cancel_pending_disconnect()
            bot._playback_token += 1
            current_token = bot._playback_token

            if voice_client is None:
                print(f"Connecting to a channel with id {voice_channel.id}.")
                voice_client = await voice_channel.connect()
            elif voice_client.channel != voice_channel:
                print(f"Moving from a channel with id {voice_client.channel.id} to a channel with id {voice_channel.id}.")
                await voice_client.move_to(voice_channel)
    
            if voice_client.is_playing() or voice_client.is_paused():
                print("Stopping previous audio before starting the new one.")
                voice_client.stop()
    
            source = discord.FFmpegPCMAudio(executable=FFMPEG_LOC,
                                            source=str(file_path), 
                                            options="-vn")

            def after_playback(error):
                if error:
                    print(f"Encountered error while playing {file_path.stem} on a channel with id {voice_channel.id}: {error}")

                bot._disconnect_future = asyncio.run_coroutine_threadsafe(_disconnect_after_delay(voice_client, delay_time, current_token), 
                                                                          bot.loop)
           
            print(f"Playing a sound {file_path.stem} on a channel with id {voice_channel.id}.")
            voice_client.play(source, after=after_playback)
    
            message_content = send_once(f"Now playing: {file_path.stem}")
            if message_content:
                await ctx.send(message_content)
    
        except Exception as e:
            message_content = send_once(f"Failed to play audio: {e}")
            if message_content:
                await ctx.send(message_content)
            asyncio.run_coroutine_threadsafe(_disconnect_after_delay(voice_client, delay_time, current_token), 
                                                                          bot.loop)

    @bot.command()
    async def stop(ctx):
        """
        Stops the currently playing audio and disconnects after a short delay.
        """

        delay_time = 5

        main_guild = bot.get_guild(GUILD_ID)
        guild = ctx.guild if hasattr(ctx, "guild") else None

        if not guild:
            print("Server was not found.")
            return

        if guild != main_guild:
            print("Unverified server attempted to connect to the bot.")
            message_content = send_once("This server is not subscribed to use this command :( Ask server's admin to pay for access.")
            if message_content:
                await ctx.send(message_content)
            return

        command_author = ctx.author
        if command_author.id in BANNED_USERS:
            print("Banned user attempted to use stop command.")
            message_content = send_once(f"User '{command_author.name}' is banned from using this command.")
            if message_content:
                await ctx.send(message_content)
            return

        command_author_roles = {role.id for role in command_author.roles}
        if not command_author_roles & {ADMIN_ROLE_ID, MODERATOR_ROLE_ID, MEMBER_ROLE_ID}:
            print("User without a sufficient role attempted to use stop command.")
            message_content = send_once(f"User '{command_author.name}' does not have the permitions necessary to use this command:(")
            if message_content:
                await ctx.send(message_content)
            return

        voice_client = ctx.guild.voice_client
        if voice_client is None or (not voice_client.is_playing() and not voice_client.is_paused()):
            message_content = send_once("Nothing is currently playing.")
            if message_content:
                await ctx.send(message_content)
            return

        print("Stopping current playback.")
        _cancel_pending_disconnect()

        # Invalidate any previous playback session
        bot._playback_token += 1
        current_token = bot._playback_token

        voice_client.stop()

        bot._disconnect_future = asyncio.run_coroutine_threadsafe(_disconnect_after_delay(voice_client, delay_time, current_token),
                                                                  bot.loop)

        message_content = send_once("Playback stopped.")
        if message_content:
            await ctx.send(message_content)

    return bot

def run_from_script():
    bot = create_bot()
    bot.run(TOKEN)

if __name__ == "__main__":
    run_from_script()