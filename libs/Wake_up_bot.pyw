import asyncio
import subprocess
from pathlib import Path
from random import random
from time import time
from bisect import bisect_left

from dotenv import load_dotenv

import discord
from discord import app_commands
from discord.ext import commands

from env_loading import (
    _get_str_env,
    _get_int_env,
    _get_float_env,
    _get_path_env,
    _get_set_of_int_env,
)

load_dotenv()

# Tokens and ids of guild and channels
TOKEN = _get_str_env("TOKEN")
GUILD_ID = _get_int_env("GUILD_ID")
CHANNEL_1_ID = _get_int_env("CHANNEL_1_ID")
CHANNEL_2_ID = _get_int_env("CHANNEL_2_ID")

# Guild roles
ADMIN_ROLE_ID = _get_int_env("ADMIN_ROLE_ID")
MODERATOR_ROLE_ID = _get_int_env("MODERATOR_ROLE_ID")
MEMBER_ROLE_ID = _get_int_env("MEMBER_ROLE_ID")

# wake_up command environmental variables
RESPONSIVENESS = _get_float_env("RESPONSIVENESS")
BANNED_USERS = _get_set_of_int_env("BANNED_USERS")

#root directory
ROOT_DIR = Path(__file__).resolve().parent.parent

#Minimal time difference between messages
TIME_DIFF = _get_int_env("TIME_DIFF")
# Message logs location
LOGS_LOC = ROOT_DIR / "logs" / "messages" / "last_message.log"

# play command directories and locations
AUDIO_DIR = ROOT_DIR / "artifacts" / "sounds"
FFMPEG_LOC = ROOT_DIR / "tools" / "ffmpeg" / "bin" / "ffmpeg.exe"
SOUND_FILES = sorted(
    [path for path in AUDIO_DIR.glob("*.mp3") if path.is_file()],
    key=lambda file: file.stem.lower(),
)

def send_once(content, time_diff=TIME_DIFF):
    """
    Send `content` message on text channel if not sent in the last `time_diff` seconds.
    """

    print(f'Attempted to send message "{content}".')
    last_log, content_log = None, None

    LOGS_LOC.parent.mkdir(parents=True, exist_ok=True)
    LOGS_LOC.touch(exist_ok=True)

    with open(LOGS_LOC, "r", encoding="utf-8") as f:
        last_message_log = f.read()

    if last_message_log:
        last_log, _, content_log = last_message_log.partition(" ")

    now = time()
    if last_log and now - float(last_log) < time_diff:
        if random() < RESPONSIVENESS:
            return "I am not keeping up with this nonsense, please slow down..."
        return None

    with open(LOGS_LOC, "w", encoding="utf-8") as f:
        f.write(f"{now} {content}")

    print("Logs were updated.")
    return content

def has_any_role(member: discord.Member, role_ids: set[int]) -> bool:
    return bool({role.id for role in member.roles} & role_ids)

intents = discord.Intents.default()
intents.members = True
intents.voice_states = True
# message_content is not needed for slash commands
intents.message_content = False

async def respond(interaction: discord.Interaction, content: str, *, ephemeral: bool = False):
    """
    Send a slash-command response or follow-up, depending on whether the
    interaction has already been acknowledged.
    """

    if interaction.response.is_done():
        await interaction.followup.send(content, ephemeral=ephemeral)
    else:
        await interaction.response.send_message(content, ephemeral=ephemeral)


class WakeUpBot(commands.Bot):
    async def setup_hook(self):
        """
        Sync slash commands to the target guild so they appear quickly.
        """
        guild = discord.Object(id=GUILD_ID)
        self.tree.copy_global_to(guild=guild)
        synced = await self.tree.sync(guild=guild)
        print(f"Synced commands: {[cmd.name for cmd in synced]}")


def create_bot():
    """
    Creates a new instance of the bot.
    """

    bot = WakeUpBot(command_prefix=commands.when_mentioned, intents=intents)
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

    @bot.tree.command(name="close", description="Closes the current instance of the bot.")
    async def close(interaction: discord.Interaction):
        """
        Closes the current instance of the bot.
        """

        if not isinstance(interaction.user, discord.Member):
            await respond(interaction, "This command can only be used in a server.", ephemeral=True)
            return

        command_author_roles = {role.id for role in interaction.user.roles}
        if ADMIN_ROLE_ID in command_author_roles:
            await respond(interaction, "Bot is currently closing.", ephemeral=True)
            print("Bot has been closed.")
            await bot.close()
        else:
            message_content = send_once("Only admin is allowed to use close command.")
            if message_content:
                await respond(interaction, message_content, ephemeral=True)

    @bot.tree.command(name="run", description="Executes a shell command on the server.")
    async def run(interaction: discord.Interaction, command: str, shell: bool = False):
        """
        Executes a shell command on the server.
        """

        if not isinstance(interaction.user, discord.Member):
            await respond(interaction, "This command can only be used in a server.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True, thinking=True)

        if shell:
            message_content = send_once("This parameter is not available (no easy backdoors available in this safe version :).")
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            return

        command_author_roles = {role.id for role in interaction.user.roles}
        if ADMIN_ROLE_ID in command_author_roles:
            try:
                result = subprocess.run(
                    command,
                    shell=False,
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                print("Shell command compiled.")
                code_output = result.stdout or "<no stdout>"
                message_content = send_once(f"Output: {code_output}")
                if message_content:
                    await respond(interaction, message_content, ephemeral=True)
                if result.stderr:
                    message_content = send_once(f"Error: {result.stderr}")
                    if message_content:
                        await respond(interaction, message_content, ephemeral=True)
            except Exception as e:
                message_content = send_once(f"An error occurred: {e}")
                if message_content:
                    await respond(interaction, message_content, ephemeral=True)
        else:
            message_content = send_once("Only admin is allowed to use prompt commands.")
            if message_content:
                await respond(interaction, message_content, ephemeral=True)

    def _find_member_matches(fragment: str, guild_members: list[discord.Member], limit: int = 5) -> list[str]:
        """
        Finds first limit full names of members that contain the fragment provided by user.
        """
        fragment = fragment.strip().lower()
        if not fragment:
            full_names = [f"{member.display_name.lower()} ({member.name.lower()})" for member in guild_members]
            print("Empty fragment detected, first 5 members were chosen as suggestions.")
            return full_names[:limit]

        candidates = []
        for member in guild_members:
            if fragment in f"{member.display_name.lower()} ({member.name.lower()})":
                candidates.append(f"{member.display_name.lower()} ({member.name.lower()})")
                if len(candidates) == limit:
                    break
        print(f'Found members with full names containing text {fragment}: {candidates}')
        return candidates

    def _find_exact_member(fragment: str, guild_members: list[discord.Member]) -> discord.Member | None:
        """
        Finds a member with full name equal to the fragment provided by user.
        """
        fragment = fragment.strip().lower()
        for member in guild_members:
            if f"{member.display_name.lower()} ({member.name.lower()})" == fragment:
                print(f'Full name {fragment} was successfully matched with a member.')
                return member

        print(f'Full name {fragment} failed to be matched with any member.')
        return None

    async def _wake_up_member(interaction: discord.Interaction, member: discord.Member):
        """
        Move a user between two channels rapidly for a short duration.
        """

        duration_time = 5.0
        frequency = 0.2

        await interaction.response.defer(ephemeral=False, thinking=True)

        if interaction.guild is None:
            print("Server was not found.")
            await respond(interaction, "This command can only be used in a server.", ephemeral=True)
            return

        guild = interaction.guild

        if guild.id != GUILD_ID:
            print("Unverified server attempted to connect to the bot.")
            message_content = send_once(
                "This server is not subscribed to use this command :( Ask server's admin to pay for access."
            )
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            return

        command_author = interaction.user
        if not isinstance(command_author, discord.Member):
            await respond(interaction, "This command can only be used in a server.", ephemeral=True)
            return

        if command_author.id in BANNED_USERS:
            print("Banned user attempted to use wake_up command.")
            message_content = send_once(
                f"User '{command_author.name}' is banned from using this command for his EARLIER TRANSGRESSIONS..."
            )
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            return

        if not has_any_role(command_author, {ADMIN_ROLE_ID, MODERATOR_ROLE_ID, MEMBER_ROLE_ID}):
            print("User without a sufficient role attempted to use wake_up command.")
            message_content = send_once(
                f"User '{command_author.name}' does not have the permitions necessary to use this command:("
            )
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            return

        if not member in guild.members:
            print(f"User attempted to wake_up user which was not found on the server.")
            message_content = send_once(f"User not found.")
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            return

        member_roles = {role.id for role in member.roles}
        if ADMIN_ROLE_ID in member_roles:
            print("User attempted to wake_up the admin.")
            message_content = send_once("The server's admin is immune to this command!")
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            return

        if not member.voice or not member.voice.channel:
            print(f"User attempted to wake_up user '{member.display_name}' which was not on a voice channel.")
            message_content = send_once(f"User '{member.display_name}' is not currently on any channel to be awoken :(")
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            return

        channel1 = guild.get_channel(CHANNEL_1_ID)
        channel2 = guild.get_channel(CHANNEL_2_ID)

        if not channel1 or not channel2:
            print("IDs of unlimited channels were incorrect.")
            message_content = send_once(
                "Someone messed around with IDs of unlimited channels... Ask admin for help."
            )
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            return

        end_time = asyncio.get_running_loop().time() + duration_time

        try:
            print(f"Attempting to wake_up user '{member.display_name}'.")
            while asyncio.get_running_loop().time() < end_time:
                await member.move_to(channel1)
                await asyncio.sleep(frequency)
                await member.move_to(channel2)
                await asyncio.sleep(frequency)
        except discord.DiscordException as e:
            print(f"Attempt to wake_up user '{member.display_name}' yielded an error {e}.")
            message_content = send_once(
                f"An error occurred while waking up the user '{member.display_name}' (probably the spaghetti code's fault)."
            )
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            return

        message_content = send_once(f"User '{member.display_name}' was waken up, hopefully :)")
        if message_content:
            await respond(interaction, message_content, ephemeral=False)

    @bot.tree.command(name="wake_up", description="Move a user between two channels rapidly by typing their name; choose from live suggestions.")
    async def wake_up(interaction: discord.Interaction, username: str):
        """
        Search for a user by typing a fragment of username; choose from live suggestions.
        """
        guild_members = sorted(interaction.guild.members, key=lambda member: member.display_name)
        chosen_member = _find_exact_member(username, guild_members)
        if chosen_member is not None:
            await _wake_up_member(interaction, chosen_member)
            return

        print(f'Member {chosen_member} failed to be matched with any server member.')
        message_content = send_once("Pick one of the live autocomplete suggestions and select it from the list...")
        if message_content:
            await respond(interaction, message_content, ephemeral=True)

    @wake_up.autocomplete("username")
    async def play_fragment_autocomplete(interaction: discord.Interaction, current: str):
        guild_members = sorted(interaction.guild.members, key=lambda member: member.display_name)
        matches = _find_member_matches(current, guild_members, limit=5)
        return [app_commands.Choice(name=name,
                                    value=name) for name in matches]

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

    def _find_sound_matches(fragment: str, limit: int = 5) -> list[Path]:
        """
        Finds first limit sounds that contain the fragment provided by user.
        """
        fragment = fragment.strip().lower()
        if not fragment:
            print("Empty fragment detected, first 5 sounds were chosen as suggestions.")
            return SOUND_FILES[:limit]

        candidates = []
        for file in SOUND_FILES:
            if fragment in file.stem.lower():
                candidates.append(file)
                if len(candidates) == limit:
                    break
        print(f'Found sounds containing text {fragment}: {candidates}')
        return candidates

    def _find_exact_sound(fragment: str) -> Path | None:
        """
        Finds a sound that matches the fragment chosen by user.
        """
        fragment = fragment.strip().lower()
        for file in SOUND_FILES:
            if file.stem.lower() == fragment:
                print(f'Fragment {fragment} was successfully matched with a sound.')
                return file

        print(f'Fragment {fragment} failed to be matched with any sound.')
        return None

    async def _play_sound_file(interaction: discord.Interaction, file_path: Path, *, delay_time: float = 5.0):
        """
        Play a selected file in the voice channel of the requesting user.
        """
        if interaction.guild is None:
            print("Server was not found.")
            await respond(interaction, "This command can only be used in a server.", ephemeral=True)
            return

        guild = interaction.guild

        if guild.id != GUILD_ID:
            print("Unverified server attempted to connect to the bot.")
            message_content = send_once(
                "This server is not subscribed to use this command :( Ask server's admin to pay for access."
            )
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            return

        command_author = interaction.user
        if not isinstance(command_author, discord.Member):
            await respond(interaction, "This command can only be used in a server.", ephemeral=True)
            return

        if not has_any_role(command_author, {ADMIN_ROLE_ID, MODERATOR_ROLE_ID, MEMBER_ROLE_ID}):
            print("User without a sufficient role attempted to use play command.")
            message_content = send_once(
                f"User '{command_author.name}' does not have the permitions necessary to use this command:("
                                        )
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            return

        if not command_author.voice or not command_author.voice.channel:
            print("User attempted to play a sound while not on a voice channel.")
            message_content = send_once("You need to be connected to a voice channel to play anything.")
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            return

        voice_channel = command_author.voice.channel
        voice_client = guild.voice_client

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

            source = discord.FFmpegPCMAudio(
                executable=str(FFMPEG_LOC),
                source=str(file_path),
                options="-vn",
            )

            def after_playback(error):
                if error:
                    print(
                        f"Encountered error while playing {file_path.stem} on a channel with id {voice_channel.id}: {error}"
                    )

                bot._disconnect_future = asyncio.run_coroutine_threadsafe(
                    _disconnect_after_delay(voice_client, delay_time, current_token),
                    bot.loop,
                )

            print(f"Playing a sound {file_path.stem} on a channel with id {voice_channel.id}.")
            voice_client.play(source, after=after_playback)

            message_content = send_once(f"Now playing: {file_path.stem}")
            if message_content and interaction.channel is not None:
                await interaction.channel.send(message_content)

            await respond(interaction, f"Playing: {file_path.stem}", ephemeral=True)

        except Exception as e:
            print(f'Failed to play audio from location {file_path} with error: {e}')
            message_content = send_once(f"Failed to play audio (probably a spaghetti code issue).")
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            asyncio.run_coroutine_threadsafe(
                _disconnect_after_delay(voice_client, delay_time, current_token),
                bot.loop,
            )

    @bot.tree.command(name="play", description="Play a sound by typing a fragment of it's name; choose from live suggestions.")
    async def play(interaction: discord.Interaction, fragment: str):
        """
        Play a sound by typing a fragment of it's name; choose from live suggestions.
        """

        chosen_sound = _find_exact_sound(fragment)

        if chosen_sound is not None:
            await _play_sound_file(interaction, chosen_sound)
            return

        message_content = send_once("Pick one of the live autocomplete suggestions and select it from the list...")
        if message_content:
            await respond(interaction, message_content, ephemeral=True)

    @play.autocomplete("fragment")
    async def play_fragment_autocomplete(interaction: discord.Interaction, current: str):
        matches = _find_sound_matches(current, limit=5)
        return [app_commands.Choice(name=path.stem, value=path.stem) for path in matches]

    @bot.tree.command(name="stop", description="Stops the currently playing audio and disconnects after a short delay.")
    async def stop(interaction: discord.Interaction):
        """
        Stops the currently playing audio and disconnects after a short delay.
        """

        delay_time = 5
        await interaction.response.defer(ephemeral=False, thinking=True)

        if interaction.guild is None:
            print("Server was not found.")
            await respond(interaction, "This command can only be used in a server.", ephemeral=True)
            return

        guild = interaction.guild

        if guild.id != GUILD_ID:
            print("Unverified server attempted to connect to the bot.")
            message_content = send_once(
                "This server is not subscribed to use this command :( Ask server's admin to pay for access."
            )
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            return

        command_author = interaction.user
        if not isinstance(command_author, discord.Member):
            await respond(interaction, "This command can only be used in a server.", ephemeral=True)
            return

        if not has_any_role(command_author, {ADMIN_ROLE_ID, MODERATOR_ROLE_ID, MEMBER_ROLE_ID}):
            print("User without a sufficient role attempted to use stop command.")
            message_content = send_once(
                f"User '{command_author.name}' does not have the permitions necessary to use this command:("
            )
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            return

        voice_client = interaction.guild.voice_client
        if voice_client is None or (not voice_client.is_playing() and not voice_client.is_paused()):
            message_content = send_once("Nothing is currently playing.")
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            return

        print("Stopping current playback.")
        _cancel_pending_disconnect()

        bot._playback_token += 1
        current_token = bot._playback_token

        voice_client.stop()

        bot._disconnect_future = asyncio.run_coroutine_threadsafe(
            _disconnect_after_delay(voice_client, delay_time, current_token),
            bot.loop,
        )

        message_content = send_once("Playback stopped.")
        if message_content:
            await respond(interaction, message_content, ephemeral=False)

    @bot.tree.command(name="upload", description="Uploads a custom sound in .pm3 file to the memory of the bot.")
    async def upload(interaction: discord.Interaction, file: discord.Attachment):
        """
        Uploads a custom sound in .pm3 file to the memory of the bot.
        """

        if interaction.guild is None:
            print("Server was not found.")
            await respond(interaction, "This command can only be used in a server.", ephemeral=True)
            return

        guild = interaction.guild

        if guild.id != GUILD_ID:
            print("Unverified server attempted to connect to the bot.")
            message_content = send_once(
                "This server is not subscribed to use this command :( Ask server's admin to pay for access."
            )
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            return

        command_author = interaction.user
        if not isinstance(command_author, discord.Member):
            await respond(interaction, "This command can only be used in a server.", ephemeral=True)
            return

        if not has_any_role(command_author, {ADMIN_ROLE_ID, MODERATOR_ROLE_ID}):
            print("User without a sufficient role attempted to use upload command.")
            message_content = send_once(
                f"User '{command_author.name}' does not have the permitions necessary to use this command:("
            )
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            return

        filename = file.filename
        if not filename.lower().endswith(".mp3"):
            print(f"Attempted to upload a file {filename} without .mp3 extension.")
            message_content = send_once("Your file has invalid extension. Please, upload an .mp3 file.")
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            return

        destination = AUDIO_DIR / filename
        if destination.exists():
            print(f"Attempted to overwrite a sound in location {destination}.")
            message_content = send_once("A file with this name already exists. Try again with a different filename")
            if message_content:
                await respond(interaction, message_content, ephemeral=True)
            return
 
        await file.save(destination)
        print(f"File {filename} was uploaded successfully")

        key = destination.stem.lower()
        index = bisect_left([file.stem.lower() for file in SOUND_FILES], key)
        SOUND_FILES.insert(index, destination)
        print(f"Variable SOUND_FILES was updated successfully.")

        message_content = send_once(f"Sound {destination.stem} was uploaded successfully.")
        if message_content:
            await respond(interaction, message_content, ephemeral=False)
        return

    return bot


def run_from_script():
    bot = create_bot()
    bot.run(TOKEN)


if __name__ == "__main__":
    run_from_script()
