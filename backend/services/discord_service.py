"""Discord service for DM communication with Hermes bot."""

import asyncio
import logging
from typing import Callable

import discord

from backend.config import settings

logger = logging.getLogger(__name__)

# System message prefixes to skip (Hermes sends these before real responses)
SYSTEM_MESSAGE_PREFIXES = (
    '📬',  # Home channel setup notice
    '⚙️',  # Settings/config messages
    '🔄',  # Loading/processing indicators
    '⏳',  # Waiting indicators
)


class DiscordService:
    """Discord service for sending DMs and receiving responses."""

    def __init__(self):
        self._client: discord.Client | None = None
        self._ready = asyncio.Event()
        self._response_handlers: dict[int, asyncio.Queue] = {}
        self._running = False

    async def start(self) -> None:
        """Start the Discord client."""
        if not settings.discord_bot_token:
            logger.warning("Discord bot token not configured, service disabled")
            return

        intents = discord.Intents.default()
        intents.messages = True
        intents.message_content = True
        intents.dm_messages = True

        self._client = discord.Client(intents=intents)

        @self._client.event
        async def on_ready():
            logger.info(f"Discord bot connected as {self._client.user}")
            self._ready.set()

        @self._client.event
        async def on_message(message: discord.Message):
            await self._handle_message(message)

        self._running = True

        try:
            await self._client.start(settings.discord_bot_token)
        except asyncio.CancelledError:
            logger.info("Discord client task cancelled")
        except Exception as e:
            logger.error(f"Discord client error: {e}")
            raise

    async def stop(self) -> None:
        """Stop the Discord client."""
        self._running = False
        if self._client:
            await self._client.close()

    async def wait_ready(self, timeout: float = 30.0) -> bool:
        """Wait for Discord client to be ready.

        Args:
            timeout: Maximum time to wait in seconds

        Returns:
            True if ready, False if timeout
        """
        try:
            await asyncio.wait_for(self._ready.wait(), timeout=timeout)
            return True
        except asyncio.TimeoutError:
            return False

    def _is_system_message(self, content: str) -> bool:
        """Check if a message is a system/status message that should be skipped.
        
        Args:
            content: Message content
            
        Returns:
            True if this is a system message to skip
        """
        content = content.strip()
        return content.startswith(SYSTEM_MESSAGE_PREFIXES)

    async def _handle_message(self, message: discord.Message) -> None:
        """Handle incoming Discord messages.

        Args:
            message: The Discord message
        """
        # Ignore own messages
        if message.author == self._client.user:
            return

        author_id = message.author.id

        # Check if we're waiting for a response from this user (in channel or DM)
        if author_id in self._response_handlers:
            content = message.content
            
            # Skip system messages (home channel notices, etc.)
            logger.info(f"DEBUG: Message content starts with: {repr(content[:20])}")
            if not content or self._is_system_message(content):
                logger.info(f"Skipping system message from {message.author}: {content[:50]}...")
                return
                
            queue = self._response_handlers[author_id]
            await queue.put(content)
            logger.info(f"Received response from {message.author}: {content[:50]}...")

    async def send_dm_and_wait(
        self,
        user_id: int | str,
        message: str,
        timeout: float | None = None,
    ) -> str | None:
        """Send a DM to a user and wait for their response.

        Args:
            user_id: Discord user ID to DM
            message: Message content to send
            timeout: Response timeout in seconds (uses config default if None)

        Returns:
            Response text or None if timeout
        """
        if not self._client or not self._ready.is_set():
            raise RuntimeError("Discord client not ready")

        user_id = int(user_id)
        timeout = timeout or settings.discord_response_timeout

        try:
            # Get the user
            user = await self._client.fetch_user(user_id)
            if not user:
                raise ValueError(f"User {user_id} not found")

            # Create response queue
            response_queue: asyncio.Queue[str] = asyncio.Queue()
            self._response_handlers[user_id] = response_queue

            try:
                # Send the DM
                dm_channel = await user.create_dm()
                await dm_channel.send(message)
                logger.info(f"Sent DM to {user}: {message[:50]}...")

                # Wait for response
                try:
                    response = await asyncio.wait_for(
                        response_queue.get(),
                        timeout=timeout,
                    )
                    return response
                except asyncio.TimeoutError:
                    logger.warning(f"Timeout waiting for response from {user}")
                    return None

            finally:
                # Clean up handler
                del self._response_handlers[user_id]

        except discord.Forbidden:
            logger.error(f"Cannot send DM to user {user_id} - forbidden")
            raise
        except discord.NotFound:
            logger.error(f"User {user_id} not found")
            raise
        except Exception as e:
            logger.error(f"Error sending DM: {e}")
            raise

    async def send_to_channel_and_wait(
        self,
        channel_id: int | str,
        target_user_id: int | str,
        message: str,
        timeout: float | None = None,
    ) -> str | None:
        """Send a message to a channel and wait for a specific user's response.

        Args:
            channel_id: Discord channel ID to send to
            target_user_id: User ID to wait for response from
            message: Message content to send
            timeout: Response timeout in seconds (uses config default if None)

        Returns:
            Response text or None if timeout
        """
        if not self._client or not self._ready.is_set():
            raise RuntimeError("Discord client not ready")

        channel_id = int(channel_id)
        target_user_id = int(target_user_id)
        timeout = timeout or settings.discord_response_timeout

        try:
            # Get the channel
            channel = self._client.get_channel(channel_id)
            if not channel:
                channel = await self._client.fetch_channel(channel_id)
            if not channel:
                raise ValueError(f"Channel {channel_id} not found")

            # Create response queue
            response_queue: asyncio.Queue[str] = asyncio.Queue()
            self._response_handlers[target_user_id] = response_queue

            try:
                # Send the message with mention so the target bot responds
                mention_message = f"<@{target_user_id}> [Voice chat - respond conversationally, not with tools] {message}"
                await channel.send(mention_message)
                logger.info(f"Sent to channel {channel_id}: {mention_message[:50]}...")

                # Wait for response from target user
                try:
                    response = await asyncio.wait_for(
                        response_queue.get(),
                        timeout=timeout,
                    )
                    return response
                except asyncio.TimeoutError:
                    logger.warning(f"Timeout waiting for response from user {target_user_id}")
                    return None

            finally:
                # Clean up handler
                if target_user_id in self._response_handlers:
                    del self._response_handlers[target_user_id]

        except discord.Forbidden:
            logger.error(f"Cannot send to channel {channel_id} - forbidden")
            raise
        except discord.NotFound:
            logger.error(f"Channel {channel_id} not found")
            raise
        except Exception as e:
            logger.error(f"Error sending to channel: {e}")
            raise

    async def send_dm(self, user_id: int | str, message: str) -> bool:
        """Send a DM without waiting for response.

        Args:
            user_id: Discord user ID to DM
            message: Message content to send

        Returns:
            True if sent successfully
        """
        if not self._client or not self._ready.is_set():
            raise RuntimeError("Discord client not ready")

        user_id = int(user_id)

        try:
            user = await self._client.fetch_user(user_id)
            dm_channel = await user.create_dm()
            await dm_channel.send(message)
            logger.info(f"Sent DM to {user}: {message[:50]}...")
            return True

        except Exception as e:
            logger.error(f"Error sending DM: {e}")
            raise

    @property
    def is_ready(self) -> bool:
        """Check if Discord client is ready."""
        return self._ready.is_set()


# Global service instance
discord_service = DiscordService()
