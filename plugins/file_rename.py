# ----------------------------------------
# 𝐌𝐀𝐃𝐄 𝐁𝐘 𝐀𝐁𝐇𝐈
# 𝐓𝐆 𝐈𝐃 : @𝐂𝐋𝐔𝐓𝐂𝐇𝟎𝟎𝟖
# 𝐀𝐍𝐘 𝐈𝐒𝐒𝐔𝐄𝐒 𝐎𝐑 𝐀𝐃𝐃𝐈𝐍𝐆 𝐌𝐎𝐑𝐄 𝐓𝐇𝐈𝐍𝐆𝐬 𝐂𝐀𝐍 𝐂𝐎𝐍𝐓𝐀𝐂𝐓 𝐌𝐄
# ----------------------------------------
import os
import re
import json
import time
import shutil
import asyncio
import logging
import uuid
import pytz
from datetime import datetime
from PIL import Image
from pyrogram import Client, filters
from pyrogram.types import Message, InlineKeyboardButton, InlineKeyboardMarkup
from pyrogram.enums import ChatAction, ChatMemberStatus
from pyrogram.errors import UserNotParticipant
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor  # Added missing import
from plugins.antinsfw import check_anti_nsfw
from helper.utils import progress_for_pyrogram, humanbytes, convert
from helper.database import rexbots
from plugins.start import *
from config import Config
from functools import wraps
from os import makedirs
# ----------------------------------------
# 𝐌𝐀𝐃𝐄 𝐁𝐘 𝐀𝐁𝐇𝐈
# 𝐓𝐆 𝐈𝐃 : @𝐂𝐋𝐔𝐓𝐂𝐇𝟎𝟎𝟖
# 𝐀𝐍𝐘 𝐈𝐒𝐒𝐔𝐄𝐒 𝐎𝐑 𝐀𝐃𝐃𝐈𝐍𝐆 𝐌𝐎𝐑𝐄 𝐓𝐇𝐈𝐍𝐆𝐬 𝐂𝐀𝐍 𝐂𝐎𝐍𝐓𝐀𝐂𝐓 𝐌𝐄
# ----------------------------------------
Semaphore = asyncio.Semaphore(3)  # kept for any other code paths that still reference it
chat_data_cache = {}
# ----------------------------------------
# Bounded worker-pool queue for the rename pipeline.
#
# Every incoming file becomes a Job that is put on this queue; a fixed
# number of workers (Config.WORKER_COUNT, default 2) pull jobs off and
# run them one at a time per worker. This is what prevents "5 files
# sent rapidly" from turning into 5 simultaneous downloads/uploads
# hammering Telegram at once (which is what was producing the
# FloodWait storm -> crash reported in production).
#
# JobQueue.start() is idempotent and lazily creates its worker tasks
# on first use (it needs a running event loop, which doesn't exist yet
# at import time).
# ----------------------------------------
from helper.job_queue import JobQueue, Job
from helper.tg_safe import safe_call

RENAME_QUEUE = JobQueue(worker_count=Config.WORKER_COUNT, name="rename")
ADMIN_URL = Config.ADMIN_URL
FSUB_PIC = Config.FSUB_PIC
BOT_USERNAME = Config.BOT_USERNAME
OWNER_ID = Config.OWNER_ID
FSUB_LINK_EXPIRY = 10
thread_pool = ThreadPoolExecutor(max_workers=4)
# ----------------------------------------
# 𝐌𝐀𝐃𝐄 𝐁𝐘 𝐀𝐁𝐇𝐈
# 𝐓𝐆 𝐈𝐃 : @𝐂𝐋𝐔𝐓𝐂𝐇𝟎𝟎𝟖
# 𝐀𝐍𝐘 𝐈𝐒𝐒𝐔𝐄𝐒 𝐎𝐑 𝐀𝐃𝐃𝐈𝐍𝐆 𝐌𝐎𝐑𝐄 𝐓𝐇𝐈𝐍𝐆𝐬 𝐂𝐀𝐍 𝐂𝐎𝐍𝐓𝐀𝐂𝐓 𝐌𝐄
# ----------------------------------------
# ========== Decorators ==========

def check_ban(func):
    @wraps(func)
    async def wrapper(client, message, *args, **kwargs):
        user_id = message.from_user.id
        user = await rexbots.col.find_one({"_id": user_id})
        if user and user.get("ban_status", {}).get("is_banned", False):
            keyboard = InlineKeyboardMarkup(
                [[InlineKeyboardButton("Cᴏɴᴛᴀᴄᴛ ʜᴇʀᴇ...!!", url=ADMIN_URL)]]
            )
            return await message.reply_text(
                "Wᴛғ ʏᴏᴜ ᴀʀᴇ ʙᴀɴɴᴇᴅ ғʀᴏᴍ ᴜsɪɴɢ ᴍᴇ ʙʏ ᴏᴜʀ ᴀᴅᴍɪɴ/ᴏᴡɴᴇʀ . Iғ ʏᴏᴜ ᴛʜɪɴᴋs ɪᴛ's ᴍɪsᴛᴀᴋᴇ ᴄʟɪᴄᴋ ᴏɴ ᴄᴏɴᴛᴀᴄᴛ ʜᴇʀᴇ...!!",
                reply_markup=keyboard
            )
        return await func(client, message, *args, **kwargs)
    return wrapper

# ----------------------------------------
# 𝐌𝐀𝐃𝐄 𝐁𝐘 𝐀𝐁𝐇𝐈
# 𝐓𝐆 𝐈𝐃 : @𝐂𝐋𝐔𝐓𝐂𝐇𝟎𝟎𝟖
# 𝐀𝐍𝐘 𝐈𝐒𝐒𝐔𝐄𝐒 𝐎𝐑 𝐀𝐃𝐃𝐈𝐍𝐆 𝐌𝐎𝐑𝐄 𝐓𝐇𝐈𝐍𝐆𝐬 𝐂𝐀𝐍 𝐂𝐎𝐍𝐓𝐀𝐂𝐓 𝐌𝐄
# ----------------------------------------
async def check_user_premium(user_id):
    """Check if user has premium access - handles missing method gracefully"""
    try:
        # First check if the method exists
        if hasattr(rexbots, 'has_premium_access'):
            return await rexbots.has_premium_access(user_id)
        else:
            # Fallback: Check database directly
            user_data = await rexbots.col.find_one({"_id": user_id})
            if not user_data:
                return False
            
            # Check for premium in user data
            premium_data = user_data.get("premium", {})
            
            # Check if premium is active and not expired
            is_premium = premium_data.get("is_premium", False)
            expiry_date = premium_data.get("expiry_date")
            
            if is_premium and expiry_date:
                if isinstance(expiry_date, datetime):
                    return expiry_date > datetime.utcnow()
                else:
                    return True
            
            return is_premium
    except Exception as e:
        logger.error(f"Error checking premium status: {e}")
        return False
# ----------------------------------------
# 𝐌𝐀𝐃𝐄 𝐁𝐘 𝐀𝐁𝐇𝐈
# 𝐓𝐆 𝐈𝐃 : @𝐂𝐋𝐔𝐓𝐂𝐇𝟎𝟎𝟖
# 𝐀𝐍𝐘 𝐈𝐒𝐒𝐔𝐄𝐒 𝐎𝐑 𝐀𝐃𝐃𝐈𝐍𝐆 𝐌𝐎𝐑𝐄 𝐓𝐇𝐈𝐍𝐆𝐬 𝐂𝐀𝐍 𝐂𝐎𝐍𝐓𝐀𝐂𝐓 𝐌𝐄
# ----------------------------------------
def check_verification(func):
    @wraps(func)
    async def wrapper(client, message, *args, **kwargs):
        user_id = message.from_user.id
        logger.debug(f"check_verification decorator called for user {user_id}")
        
        try:
            text = message.text or message.caption
            if text and len(text) > 7:
                try:
                    param = text.split(" ", 1)[1]
                    if param.startswith("verify_"):
                        token = param[7:]
                        await handle_verification_callback(client, message, token)
                        return
                        
                except Exception as e:
                    logger.error(f"Error processing start parameter: {e}")
                    await message.reply_text(f"Error: {e}")
    
            # Step 1: Check if user has premium access - premium users bypass verification
            try:
                if await check_user_premium(user_id):
                    logger.debug(f"User {user_id} has premium, bypassing verification")
                    return await func(client, message, *args, **kwargs)
            except Exception as e:
                logger.error(f"Error checking premium status in decorator: {e}")
                # Continue with verification check even if premium check fails
            
            # Step 2: Get verification settings to check if verification is enabled
            settings = await rexbots.get_verification_settings()
            verify_status_1 = settings.get("verify_status_1", False)
            verify_status_2 = settings.get("verify_status_2", False)
            
            # If both verification systems are disabled, allow access
            if not verify_status_1 and not verify_status_2:
                logger.debug(f"Verification disabled, allowing user {user_id}")
                return await func(client, message, *args, **kwargs)
            
            # Step 3: Check if user is already verified (EXACTLY like /verify command)
            try:
                if await is_user_verified(user_id):
                    try:
                        user_data = await rexbots.col.find_one({"_id": user_id}) or {}
                        verification_data = user_data.get("verification", {})
                        
                        verified_time_1 = verification_data.get("verified_time_1")
                        verified_time_2 = verification_data.get("verified_time_2")
                        
                        current_time = datetime.utcnow()
                        
                        # Check if fully verified (shortener 1 within 24 hours)
                        if verified_time_1:
                            try:
                                if isinstance(verified_time_1, datetime) and current_time < verified_time_1 + timedelta(hours=24):
                                    time_left = timedelta(hours=24) - (current_time - verified_time_1)
                                    hours_left = time_left.seconds // 3600
                                    minutes_left = (time_left.seconds % 3600) // 60
                                    return await func(client, message, *args, **kwargs)
                            except Exception as e:
                                logger.error(f"Error checking verified_time_1: {e}")

                        # Check if fully verified (shortener 2 within 24 hours)
                        if verified_time_2:
                            try:
                                if isinstance(verified_time_2, datetime) and current_time < verified_time_2 + timedelta(hours=24):
                                    time_left = timedelta(hours=24) - (current_time - verified_time_2)
                                    hours_left = time_left.seconds // 3600
                                    minutes_left = (time_left.seconds % 3600) // 60
                                    return await func(client, message, *args, **kwargs)
                            except Exception as e:
                                logger.error(f"Error checking verified_time_2: {e}")
                                
                    except Exception as e:
                        logger.error(f"Error checking verification status: {e}")
            except Exception as e:
                logger.error(f"Error in is_user_verified check: {e}")

            
            # Step 4: User is NOT verified - send verification message
            logger.debug(f"User {user_id} is not verified, sending verification prompt")

            try:
                await send_verification_message(client, message)
            except Exception as e:
                logger.error(f"Error sending verification message in decorator: {e}")
                await message.reply_text(
                    f"<b><i>! Eʀʀᴏʀ, Cᴏɴᴛᴀᴄᴛ ᴅᴇᴠᴇʟᴏᴘᴇʀ ᴛᴏ sᴏʟᴠᴇ ᴛʜᴇ ɪssᴜᴇs @seishiro_obito</i></b>\n"
                    f"<blockquote expandable><b>Rᴇᴀsᴏɴ:</b> {str(e)}</blockquote>"
                )
            return
            
        except Exception as e:
            logger.error(f"FATAL ERROR in check_verification decorator: {e}")
            await message.reply_text(
                f"<b><i>! Eʀʀᴏʀ, Cᴏɴᴛᴀᴄᴛ ᴅᴇᴠᴇʟᴏᴘᴇʀ ᴛᴏ sᴏʟᴠᴇ ᴛʜᴇ ɪssᴜᴇs @seishiro_obito</i></b>\n"
                f"<blockquote expandable><b>Rᴇᴀsᴏɴ:</b> {str(e)}</blockquote>"
            )
            return
    
    return wrapper
# ----------------------------------------
# 𝐌𝐀𝐃𝐄 𝐁𝐘 𝐀𝐁𝐇𝐈
# 𝐓𝐆 𝐈𝐃 : @𝐂𝐋𝐔𝐓𝐂𝐇𝟎𝟎𝟖
# 𝐀𝐍𝐘 𝐈𝐒𝐒𝐔𝐄𝐒 𝐎𝐑 𝐀𝐃𝐃𝐈𝐍𝐆 𝐌𝐎𝐑𝐄 𝐓𝐇𝐈𝐍𝐆𝐬 𝐂𝐀𝐍 𝐂𝐎𝐍𝐓𝐀𝐂𝐓 𝐌𝐄
# ----------------------------------------
def check_fsub(func):
    @wraps(func)
    async def wrapper(client, message, *args, **kwargs):
        user_id = message.from_user.id
        print(f"DEBUG: check_fsub decorator called for user {user_id}")

        async def is_sub(client, user_id, channel_id):
            try:
                member = await client.get_chat_member(channel_id, user_id)
                status = member.status
                return status in {
                    ChatMemberStatus.OWNER,
                    ChatMemberStatus.ADMINISTRATOR,
                    ChatMemberStatus.MEMBER
                }
            except UserNotParticipant:
                mode = await rexbots.get_channel_mode(channel_id)
                if mode == "on":
                    exists = await rexbots.req_user_exist(channel_id, user_id)
                    return exists
                return False
            except Exception as e:
                print(f"[!] Error in is_sub(): {e}")
                return False

        async def is_subscribed(client, user_id):
            channel_ids = await rexbots.show_channels()
            if not channel_ids:
                return True
            if user_id == OWNER_ID:
                return True
            for cid in channel_ids:
                if not await is_sub(client, user_id, cid):
                    mode = await rexbots.get_channel_mode(cid)
                    if mode == "on":
                        await asyncio.sleep(2)
                        if await is_sub(client, user_id, cid):
                            continue
                    return False
            return True
        
        try:
            is_sub_status = await is_subscribed(client, user_id)
            print(f"DEBUG: User {user_id} subscribed status: {is_sub_status}")
            
            if not is_sub_status:
                print(f"DEBUG: User {user_id} is not subscribed, calling not_joined.")
                return await not_joined(client, message)
            
            print(f"DEBUG: User {user_id} is subscribed, proceeding with function call.")
            return await func(client, message, *args, **kwargs)
        
        except Exception as e:
            print(f"FATAL ERROR in check_fsub: {e}")
            await message.reply_text(f"An unexpected error occurred: `{e}`. Please contact the developer.")
            return

    return wrapper
# ----------------------------------------
# 𝐌𝐀𝐃𝐄 𝐁𝐘 𝐀𝐁𝐇𝐈
# 𝐓𝐆 𝐈𝐃 : @𝐂𝐋𝐔𝐓𝐂𝐇𝟎𝟎𝟖
# 𝐀𝐍𝐘 𝐈𝐒𝐒𝐔𝐄𝐒 𝐎𝐑 𝐀𝐃𝐃𝐈𝐍𝐆 𝐌𝐎𝐑𝐄 𝐓𝐇𝐈𝐍𝐆𝐬 𝐂𝐀𝐍 𝐂𝐎𝐍𝐓𝐀𝐂𝐓 𝐌𝐄
# ----------------------------------------
async def check_admin(filter, client, update):
    try:
        user_id = update.from_user.id
        return any([user_id == OWNER_ID, await rexbots.admin_exist(user_id)])
    except Exception as e:
        print(f"! Exception in check_admin: {e}")
        return False

async def not_joined(client: Client, message: Message):
    print(f"DEBUG: not_joined function called for user {message.from_user.id}")
    temp = await message.reply("<b><i>ᴡᴀɪᴛ ᴀ sᴇᴄ..</i></b>")

    user_id = message.from_user.id
    buttons = []
    count = 0

    try:
        all_channels = await rexbots.show_channels()
        for chat_id in all_channels:
            mode = await rexbots.get_channel_mode(chat_id)

            await message.reply_chat_action(ChatAction.TYPING)

            # Re-check is_sub status for this logic
            try:
                member = await client.get_chat_member(chat_id, user_id)
                is_member = member.status in {
                    ChatMemberStatus.OWNER,
                    ChatMemberStatus.ADMINISTRATOR,
                    ChatMemberStatus.MEMBER
                }
            except UserNotParticipant:
                is_member = False
            except Exception as e:
                is_member = False
                print(f"[!] Error checking member in not_joined: {e}")

            if not is_member:
                try:
                    if chat_id in chat_data_cache:
                        data = chat_data_cache[chat_id]
                    else:
                        data = await client.get_chat(chat_id)
                        chat_data_cache[chat_id] = data

                    name = data.title

                    if mode == "on" and not data.username:
                        invite = await client.create_chat_invite_link(
                            chat_id=chat_id,
                            creates_join_request=True,
                            expire_date=datetime.utcnow() + timedelta(seconds=FSUB_LINK_EXPIRY) if FSUB_LINK_EXPIRY else None
                        )
                        link = invite.invite_link
                    else:
                        if data.username:
                            link = f"https://t.me/{data.username}"
                        else:
                            invite = await client.create_chat_invite_link(
                                chat_id=chat_id,
                                expire_date=datetime.utcnow() + timedelta(seconds=FSUB_LINK_EXPIRY) if FSUB_LINK_EXPIRY else None
                            )
                            link = invite.invite_link

                    buttons.append([InlineKeyboardButton(text=name, url=link)])
                    count += 1
                    await temp.edit(f"<b>{'! ' * count}</b>")

                except Exception as e:
                    print(f"Error with chat {chat_id}: {e}")
                    return await temp.edit(
                        f"<b><i>! Eʀʀᴏʀ, Cᴏɴᴛᴀᴄᴛ ᴅᴇᴠᴇʟᴏᴘᴇʀ ᴛᴏ sᴏʟᴠᴇ ᴛʜᴇ ɪssᴜᴇs @seishiro_obito</i></b>\n"
                        f"<blockquote expandable><b>Rᴇᴀsᴏɴ:</b> {e}</blockquote>"
                    )

        try:
            buttons.append([
                InlineKeyboardButton(
                    text='• Jᴏɪɴᴇᴅ •',
                    url=f"https://t.me/{Config.BOT_USERNAME}?start=true"
                )
            ])
        except IndexError:
            pass

        text = "<b>Yᴏᴜ Bᴀᴋᴋᴀᴀ...!! \n\n<blockquote>Jᴏɪɴ ᴍʏ ᴄʜᴀɴɴᴇʟ ᴛᴏ ᴜsᴇ ᴍʏ ᴏᴛʜᴇʀᴡɪsᴇ Yᴏᴜ ᴀʀᴇ ɪɴ ʙɪɢ sʜɪᴛ...!!</blockquote></b>"
        await temp.delete()
        
        print(f"DEBUG: Sending final reply photo to user {user_id}")
        await message.reply_photo(
            photo=FSUB_PIC,
            caption=text,
            reply_markup=InlineKeyboardMarkup(buttons),
        )

    except Exception as e:
        print(f"Final Error: {e}")
        await temp.edit(
            f"<b><i>! Eʀʀᴏʀ, Cᴏɴᴛᴀᴄᴛ ᴅᴇᴠᴇʟᴏᴘᴇʀ ᴛᴏ sᴏʟᴠᴇ ᴛʜᴇ ɪssᴜᴇs @seishiro_obito</i></b>\n"
            f"<blockquote expandable><b>Rᴇᴀsᴏɴ:</b> {e}</blockquote>"
        )
        
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

active_sequences = {}
message_ids = {}
renaming_operations = {}
# ----------------------------------------
# 𝐌𝐀𝐃𝐄 𝐁𝐘 𝐀𝐁𝐇𝐈
# 𝐓𝐆 𝐈𝐃 : @𝐂𝐋𝐔𝐓𝐂𝐇𝟎𝟎𝟖
# 𝐀𝐍𝐘 𝐈𝐒𝐒𝐔𝐄𝐒 𝐎𝐑 𝐀𝐃𝐃𝐈𝐍𝐆 𝐌𝐎𝐑𝐄 𝐓𝐇𝐈𝐍𝐆𝐬 𝐂𝐀𝐍 𝐂𝐎𝐍𝐓𝐀𝐂𝐓 𝐌𝐄
# ----------------------------------------
def detect_quality(file_name):
    quality_order = {"360p": 0, "480p": 1, "720p": 2, "1080p": 3, "1440p": 4, "2160p": 5, "4k": 6}
    match = re.search(r"(360p|480p|720p|1080p|1440p|2160p|4k)\b", file_name, re.IGNORECASE)
    return quality_order.get(match.group(1).lower(), 7) if match else 7

# --- Duration Detection Function (from the first bot) ---
async def detect_duration(file_path):
    """Detect the duration of a video or audio file using ffprobe."""
    ffprobe = shutil.which('ffprobe')
    if not ffprobe:
        logger.error("ffprobe not found in PATH")
        raise RuntimeError("ffprobe not found in PATH")

    cmd = [
        ffprobe,
        '-v', 'quiet',
        '-print_format', 'json',
        '-show_format',
        file_path
    ]

    process = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE
    )
    stdout, stderr = await process.communicate()

    try:
        info = json.loads(stdout)
        format_info = info.get('format', {})
        duration = float(format_info.get('duration', 0))
        return duration
    except Exception as e:
        logger.error(f"Duration detection error: {e}")
        return 0

# --- REVISED extract_episode_number ---
def extract_episode_number(filename):
    if not filename:
        return None

    print(f"DEBUG: Extracting episode from: '{filename}')")

    quality_and_year_indicators = [
        r'\d{2,4}[pP]',
        r'\dK',
        r'HD(?:RIP)?',
        r'WEB(?:-)?DL',
        r'BLURAY',
        r'X264',
        r'X265',
        r'HEVC',
        r'FHD',
        r'UHD',
        r'HDR',
        r'H\.264', r'H\.265',
        r'(?:19|20)\d{2}',
        r'Multi(?:audio)?',
        r'Dual(?:audio)?',
    ]
    quality_pattern_for_exclusion = r'(?:' + '|'.join([f'(?:[\s._-]*{ind})' for ind in quality_and_year_indicators]) + r')'

    patterns = [
        re.compile(r'S\d+[.-_]?E(\d+)', re.IGNORECASE),
        re.compile(r'(?:Episode|EP)[\s._-]*(\d+)', re.IGNORECASE),
        re.compile(r'\bE(\d+)\b', re.IGNORECASE),
        re.compile(r'[\[\(]E(\d+)[\]\)]', re.IGNORECASE),
        re.compile(r'\b(\d+)\s*of\s*\d+\b', re.IGNORECASE),

        re.compile(
            r'(?:^|[^0-9A-Z])'
            r'(\d{1,4})'
            r'(?:[^0-9A-Z]|$)'
            r'(?!' + quality_pattern_for_exclusion + r')'
            , re.IGNORECASE
        ),
    ]

    for i, pattern in enumerate(patterns):
        matches = pattern.findall(filename)
        if matches:
            for match in matches:
                try:
                    if isinstance(match, tuple):
                        episode_str = match[0]
                    else:
                        episode_str = match

                    episode_num = int(episode_str)

                    if 1 <= episode_num <= 9999:
                        if episode_num in [360, 480, 720, 1080, 1440, 2160, 2020, 2021, 2022, 2023, 2024, 2025]:
                            if re.search(r'\b' + str(episode_num) + r'(?:p|K|HD|WEB|BLURAY|X264|X265|HEVC|Multi|Dual)\b', filename, re.IGNORECASE) or \
                                re.search(r'\b(?:19|20)\d{2}\b', filename, re.IGNORECASE) and len(str(episode_num)) == 4:
                                print(f"DEBUG: Skipping {episode_num} as it is a common quality/year number.")
                                continue

                        print(f"DEBUG: Episode Pattern {i+1} found episode: {episode_num}")
                        return episode_num
                except ValueError:
                    continue

    print(f"DEBUG: No episode number found in: '{filename}'")
    return None
# ----------------------------------------
# 𝐌𝐀𝐃𝐄 𝐁𝐘 𝐀𝐁𝐇𝐈
# 𝐓𝐆 𝐈𝐃 : @𝐂𝐋𝐔𝐓𝐂𝐇𝟎𝟎𝟖
# 𝐀𝐍𝐘 𝐈𝐒𝐒𝐔𝐄𝐒 𝐎𝐑 𝐀𝐃𝐃𝐈𝐍𝐆 𝐌𝐎𝐑𝐄 𝐓𝐇𝐈𝐍𝐆𝐬 𝐂𝐀𝐍 𝐂𝐎𝐍𝐓𝐀𝐂𝐓 𝐌𝐄
# ----------------------------------------
# --- MODIFIED: extract_season_number (added negative lookahead) ---
def extract_season_number(filename):
    if not filename:
        return None

    print(f"DEBUG: Extracting season from: '{filename}')")

    quality_and_year_indicators = [
        r'\d{2,4}[pP]',
        r'\dK',
        r'HD(?:RIP)?',
        r'WEB(?:-)?DL',
        r'BLURAY',
        r'X264',
        r'X265',
        r'HEVC',
        r'FHD',
        r'UHD',
        r'HDR',
        r'H\.264', r'H\.265',
        r'(?:19|20)\d{2}',
        r'Multi(?:audio)?',
        r'Dual(?:audio)?',
    ]
    quality_pattern_for_exclusion = r'(?:' + '|'.join([f'(?:[\s._-]*{ind})' for ind in quality_and_year_indicators]) + r')'


    patterns = [
        re.compile(r'S(\d+)[._-]?E\d+', re.IGNORECASE),

        re.compile(r'(?:Season|SEASON|season)[\s._-]*(\d+)', re.IGNORECASE),

        re.compile(r'\bS(\d+)\b(?!E\d|' + quality_pattern_for_exclusion + r')', re.IGNORECASE),

        re.compile(r'[\[\(]S(\d+)[\]\)]', re.IGNORECASE),

        re.compile(r'[._-]S(\d+)(?:[._-]|$)', re.IGNORECASE),

        re.compile(r'(?:season|SEASON|Season)[\s._-]*(\d+)', re.IGNORECASE),

        re.compile(r'(?:^|[\s._-])(?:season|SEASON|Season)[\s._-]*(\d+)(?:[\s._-]|$)', re.IGNORECASE),

        re.compile(r'[\[\(](?:season|SEASON|Season)[\s._-]*(\d+)[\]\)]', re.IGNORECASE),

        re.compile(r'(?:season|SEASON|Season)[._\s-]+(\d+)', re.IGNORECASE),

        re.compile(r'(?:^season|season$)[\s._-]*(\d+)', re.IGNORECASE),
    ]

    for i, pattern in enumerate(patterns):
        match = pattern.search(filename)
        if match:
            try:
                season_num = int(match.group(1))
                if 1 <= season_num <= 99:
                    print(f"DEBUG: Season Pattern {i+1} found season: {season_num}")
                    return season_num
            except ValueError:
                continue

    print(f"DEBUG: No season number found in: '{filename}'")
    return None
# ----------------------------------------
# 𝐌𝐀𝐃𝐄 𝐁𝐘 𝐀𝐁𝐇𝐈
# 𝐓𝐆 𝐈𝐃 : @𝐂𝐋𝐔𝐓𝐂𝐇𝟎𝟎𝟖
# 𝐀𝐍𝐘 𝐈𝐒𝐒𝐔𝐄𝐒 𝐎𝐑 𝐀𝐃𝐃𝐈𝐍𝐆 𝐌𝐎𝐑𝐄 𝐓𝐇𝐈𝐍𝐆𝐬 𝐂𝐀𝐍 𝐂𝐎𝐍𝐓𝐀𝐂𝐓 𝐌𝐄
# ----------------------------------------
def extract_audio_info(filename):
    """Extract audio information from filename, including languages and 'dual'/'multi'."""
    audio_keywords = {
        'Hindi': re.compile(r'Hindi', re.IGNORECASE),
        'English': re.compile(r'English', re.IGNORECASE),
        'Multi': re.compile(r'Multi(?:audio)?', re.IGNORECASE),
        'Telugu': re.compile(r'Telugu', re.IGNORECASE),
        'Eng': re.compile(r'Eng', re.IGNORECASE),
        'Sub': re.compile(r'Sub', re.IGNORECASE),
        'Eng sub': re.compile(r'Eng sub', re.IGNORECASE),
        'Dub': re.compile(r'Dub', re.IGNORECASE),
        'Eng dub': re.compile(r'Eng dub', re.IGNORECASE),
        'Tamil': re.compile(r'Tamil', re.IGNORECASE),
        'Jap': re.compile(r'Jap', re.IGNORECASE),
        'Dual': re.compile(r'Dual(?:audio)?', re.IGNORECASE),
        'Dual_Enhanced': re.compile(r'(?:DUAL(?:[\s._-]?AUDIO)?|\[DUAL\])', re.IGNORECASE),
        'AAC': re.compile(r'AAC', re.IGNORECASE),
        'AC3': re.compile(r'AC3', re.IGNORECASE),
        'DTS': re.compile(r'DTS', re.IGNORECASE),
        'MP3': re.compile(r'MP3', re.IGNORECASE),
        '5.1': re.compile(r'5\.1', re.IGNORECASE),
        '2.0': re.compile(r'2\.0', re.IGNORECASE),
    }

    detected_audio = []

    if re.search(r'\bMulti(?:audio)?\b', filename, re.IGNORECASE):
        detected_audio.append("Multi")
    if re.search(r'\bDual(?:audio)?\b', filename, re.IGNORECASE):
        detected_audio.append("Dual")


    priority_keywords = ['Hindi', 'English', 'Telugu', 'Tamil', 'Eng', 'Sub', 'Eng sub', 'Dub', 'Eng dub', 'Jap']
    for keyword in priority_keywords:
        if audio_keywords[keyword].search(filename):
            if keyword not in detected_audio:
                detected_audio.append(keyword)

    for keyword in ['AAC', 'AC3', 'DTS', 'MP3', '5.1', '2.0']:
        if audio_keywords[keyword].search(filename):
            if keyword not in detected_audio:
                detected_audio.append(keyword)

    detected_audio = list(dict.fromkeys(detected_audio))

    if detected_audio:
        return ' '.join(detected_audio)

    return None
# ----------------------------------------
# 𝐌𝐀𝐃𝐄 𝐁𝐘 𝐀𝐁𝐇𝐈
# 𝐓𝐆 𝐈𝐃 : @𝐂𝐋𝐔𝐓𝐂𝐇𝟎𝟎𝟖
# 𝐀𝐍𝐘 𝐈𝐒𝐒𝐔𝐄𝐒 𝐎𝐑 𝐀𝐃𝐃𝐈𝐍𝐆 𝐌𝐎𝐑𝐄 𝐓𝐇𝐈𝐍𝐆𝐬 𝐂𝐀𝐍 𝐂𝐎𝐍𝐓𝐀𝐂𝐓 𝐌𝐄
# ----------------------------------------
def extract_quality(filename):
    """Extract video quality from filename."""
    patterns = [
        re.compile(r'\b(4K|2K|2160p|1440p|1080p|720p|480p|360p)\b', re.IGNORECASE),
        re.compile(r'\b(HD(?:RIP)?|WEB(?:-)?DL|BLURAY)\b', re.IGNORECASE),
        re.compile(r'\b(X264|X265|HEVC)\b', re.IGNORECASE),
    ]

    for pattern in patterns:
        match = re.search(pattern, filename)
        if match:
            found_quality = match.group(1)
            if found_quality.lower() in ["4k", "2k", "hdrip", "web-dl", "bluray"]:
                return found_quality.upper() if found_quality.upper() in ["4K", "2K"] else found_quality.capitalize()
            return found_quality

    return None

@Client.on_message(filters.command("start_sequence") & filters.private)
@check_ban
@check_fsub
async def start_sequence(client, message: Message):
    user_id = message.from_user.id
    if user_id in active_sequences:
        await message.reply_text("Hᴇʏ ᴅᴜᴅᴇ...!! A sᴇǫᴜᴇɴᴄᴇ ɪs ᴀʟʀᴇᴀᴅʏ ᴀᴄᴛɪᴠᴇ! Usᴇ /end_sequence ᴛᴏ ᴇɴᴅ ɪᴛ.")
    else:
        active_sequences[user_id] = []
        message_ids[user_id] = []
        msg = await message.reply_text("Sᴇǫᴜᴇɴᴄᴇ sᴛᴀʀᴛᴇᴅ! Sᴇɴᴅ ʏᴏᴜʀ ғɪʟᴇs ɴᴏᴡ ʙʀᴏ....Fᴀsᴛ")
        message_ids[user_id].append(msg.id)

@Client.on_message(filters.private & (filters.document | filters.video | filters.audio))
@check_ban
@check_verification
@check_fsub
async def auto_rename_files(client, message):
    """
    Fast path: validate the incoming file and enqueue a job.

    This handler intentionally does almost no Telegram I/O beyond a
    single short reply, and never downloads/uploads anything itself.
    That work happens in `_process_rename_job`, run by a fixed pool of
    RENAME_QUEUE workers - so sending 20 files in a row just fills the
    queue instead of spawning 20 concurrent downloads/uploads.
    """
    user_id = message.from_user.id

    try:
        format_template = await rexbots.get_format_template(user_id)
        media_preference = await rexbots.get_media_preference(user_id)
    except Exception:
        logger.exception("auto_rename_files: failed to load user settings for %s", user_id)
        await message.reply_text("⚠️ Cᴏᴜʟᴅɴ'ᴛ ʟᴏᴀᴅ ʏᴏᴜʀ sᴇᴛᴛɪɴɢs. Pʟᴇᴀsᴇ ᴛʀʏ ᴀɢᴀɪɴ.")
        return

    if not format_template:
        await message.reply_text("Pʟᴇᴀsᴇ Sᴇᴛ Aɴ Aᴜᴛᴏ Rᴇɴᴀᴍᴇ Fᴏʀᴍᴀᴛ Fɪʀsᴛ Usɪɴɢ /autorename")
        return

    # Correctly identify file properties and initial media type
    if message.document:
        file_id = message.document.file_id
        file_name = message.document.file_name
        file_size = message.document.file_size
        media_type = "document"
    elif message.video:
        file_id = message.video.file_id
        file_name = message.video.file_name or "video"
        file_size = message.video.file_size
        media_type = "video"
    elif message.audio:
        file_id = message.audio.file_id
        file_name = message.audio.file_name or "audio"
        file_size = message.audio.file_size
        media_type = "audio"
    else:
        await message.reply_text("Unsupported file type")
        return

    if not file_name:
        await message.reply_text("Could not determine file name.")
        return

    if file_id in renaming_operations:
        if (datetime.now() - renaming_operations[file_id]).seconds < 10:
            return
    renaming_operations[file_id] = datetime.now()

    file_info = {
        "file_id": file_id,
        "file_name": file_name,
        "message": message,
        "episode_num": extract_episode_number(file_name)
    }

    if user_id in active_sequences:
        active_sequences[user_id].append(file_info)
        reply_msg = await message.reply_text("Wᴇᴡ...ғɪʟᴇs ʀᴇᴄᴇɪᴠᴇᴅ ɴᴏᴡ ᴜsᴇ /end_sequence ᴛᴏ ɢᴇᴛ ʏᴏᴜʀ ғɪʟᴇs...!!")
        message_ids[user_id].append(reply_msg.id)
        return

    if media_preference:
        media_type = media_preference
    else:
        # Fallback to intelligent guessing if no preference is set
        if file_name.endswith((".mp4", ".mkv", ".avi", ".webm")):
            media_type = "document"
        elif file_name.endswith((".mp3", ".flac", ".wav", ".ogg")):
            media_type = "audio"
        else:
            media_type = "video"

    try:
        is_nsfw = await check_anti_nsfw(file_name, message)
    except Exception:
        logger.exception("auto_rename_files: NSFW check failed for %s", file_name)
        is_nsfw = False
    if is_nsfw:
        await message.reply_text("NSFW ᴄᴏɴᴛᴇɴᴛ ᴅᴇᴛᴇᴄᴛᴇᴅ. Fɪʟᴇ ᴜᴘʟᴏᴀᴅ ʀᴇᴊᴇᴄᴛᴇᴅ.")
        return

    payload = {
        "client": client,
        "message": message,
        "user_id": user_id,
        "file_id": file_id,
        "file_name": file_name,
        "file_size": file_size,
        "media_type": media_type,
        "format_template": format_template,
    }

    queue_position = RENAME_QUEUE.qsize()
    if queue_position > 0:
        await message.reply_text(
            f"Qᴜᴇᴜᴇᴅ • ᴘᴏsɪᴛɪᴏɴ {queue_position + 1}. Iᴀᴍ ᴘʀᴏᴄᴇssɪɴɢ ᴇᴀʀʟɪᴇʀ ғɪʟᴇs ғɪʀsᴛ...!!"
        )
    await RENAME_QUEUE.put(_process_rename_job, payload)


def _get_extraction_source_text(source: str, message: Message, file_name: str) -> str:
    """Build the text used for episode/season/audio/quality extraction
    according to the user's /setsource preference.

      filename -> use only the incoming file's filename (default,
                  matches pre-existing behaviour).
      caption  -> use only the Telegram caption, falling back to the
                  filename if there is no caption at all.
      both     -> caption first, filename appended as a fallback for
                  anything the caption text doesn't contain.
    """
    caption = (message.caption or "").strip() if getattr(message, "caption", None) else ""

    if source == "caption":
        return caption if caption else file_name
    if source == "both":
        return f"{caption} {file_name}".strip() if caption else file_name
    return file_name


async def _process_rename_job(job: Job):
    """
    Worker body: everything that used to run inline in the message
    handler now runs here, one job at a time per worker. A raised
    exception here is caught by JobQueue itself (job marked 'failed',
    logged, worker keeps going) - but we still do our own try/except
    so we can clean up files and give the user a clear error message.
    """
    payload = job.payload
    client = payload["client"]
    message: Message = payload["message"]
    user_id = payload["user_id"]
    file_name = payload["file_name"]
    file_size = payload["file_size"]
    media_type = payload["media_type"]
    format_template = payload["format_template"]

    msg = None
    download_path = None
    metadata_path = None
    output_path = None

    try:
        job.status = "downloading"

        try:
            rename_source = await rexbots.get_rename_source(user_id)
        except Exception:
            logger.exception("_process_rename_job: failed to load rename source for %s", user_id)
            rename_source = "filename"

        source_text = _get_extraction_source_text(rename_source, message, file_name)

        episode_number = extract_episode_number(source_text)
        season_number = extract_season_number(source_text)
        audio_info_extracted = extract_audio_info(source_text)
        quality_extracted = extract_quality(source_text)

        season_value_formatted = str(season_number).zfill(2) if season_number is not None else "01"
        episode_value_formatted = str(episode_number).zfill(2) if episode_number is not None else "01"

        template = re.sub(r'S(?:Season|season|SEASON)(\d+)', f'S{season_value_formatted}', format_template, flags=re.IGNORECASE)

        season_replacements = [
            (re.compile(r'\{season\}', re.IGNORECASE), season_value_formatted),
            (re.compile(r'\{Season\}', re.IGNORECASE), season_value_formatted),
            (re.compile(r'\{SEASON\}', re.IGNORECASE), season_value_formatted),
            (re.compile(r'\bseason\b', re.IGNORECASE), season_value_formatted),
            (re.compile(r'\bSeason\b', re.IGNORECASE), season_value_formatted),
            (re.compile(r'\bSEASON\b', re.IGNORECASE), season_value_formatted),
            (re.compile(r'Season[\s._-]*\d*', re.IGNORECASE), season_value_formatted),
            (re.compile(r'season[\s._-]*\d*', re.IGNORECASE), season_value_formatted),
            (re.compile(r'SEASON[\s._-]*\d*', re.IGNORECASE), season_value_formatted),
        ]

        for pattern, replacement in season_replacements:
            template = pattern.sub(replacement, template)

        template = re.sub(r'EP(?:Episode|episode|EPISODE)', f'EP{episode_value_formatted}', template, flags=re.IGNORECASE)

        episode_patterns = [
            re.compile(r'\{episode\}', re.IGNORECASE),
            re.compile(r'\bEpisode\b', re.IGNORECASE),
            re.compile(r'\bEP\b', re.IGNORECASE)
        ]

        for pattern in episode_patterns:
            template = pattern.sub(episode_value_formatted, template)

        audio_replacement = audio_info_extracted if audio_info_extracted else ""
        audio_patterns = [
            re.compile(r'\{audio\}', re.IGNORECASE),
            re.compile(r'\bAudio\b', re.IGNORECASE),
        ]

        for pattern in audio_patterns:
            template = pattern.sub(audio_replacement, template)

        quality_replacement = quality_extracted if quality_extracted else ""
        quality_patterns = [
            re.compile(r'\{quality\}', re.IGNORECASE),
            re.compile(r'\bQuality\b', re.IGNORECASE),
        ]

        for pattern in quality_patterns:
            template = pattern.sub(quality_replacement, template)

        template = re.sub(r'\[\s*\]', '', template)
        template = re.sub(r'\(\s*\)', '', template)
        template = re.sub(r'\{\s*\}', '', template)

        _, file_extension = os.path.splitext(file_name)

        # Force MP4 files to be converted to MKV to ensure subtitle compatibility
        if file_extension.lower() in ['.mp4', '.m4v']:
            final_extension = ".mkv"
        else:
            final_extension = file_extension

        if not final_extension.startswith('.'):
            final_extension = '.' + final_extension if file_extension else ''

        new_file_name = f"{template}{final_extension}"
        user_folder = str(user_id)
        download_path = os.path.join("downloads", user_folder, new_file_name)
        metadata_path = os.path.join("metadata", user_folder, new_file_name)
        output_path = os.path.join("processed", user_folder, new_file_name)

        # Create user-specific directories
        os.makedirs(os.path.dirname(download_path), exist_ok=True)
        os.makedirs(os.path.dirname(metadata_path), exist_ok=True)
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        msg = await message.reply_text("Wᴇᴡ... Iᴀm ᴅᴏᴡɴʟᴏᴀᴅɪɴɢ ʏᴏᴜʀ ғɪʟᴇ...!!")
        await message.reply_chat_action(ChatAction.PLAYING)

        try:
            file_path = await safe_call(
                client.download_media,
                message,
                file_name=download_path,
                progress=progress_for_pyrogram,
                progress_args=("Dᴏᴡɴʟᴏᴀᴅ sᴛᴀʀᴛᴇᴅ ᴅᴜᴅᴇ...!!", msg, time.time()),
                op_name="download_media",
            )
        except Exception as e:
            logger.exception("_process_rename_job: download failed for job %s", job.job_id)
            try:
                await msg.edit(f"Dᴏᴡɴʟᴏᴀᴅ ғᴀɪʟᴇᴅ: {e}")
            except Exception:
                pass
            raise

        # Validate the download actually produced a real file before
        # doing anything else with it.
        if not file_path or not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
            logger.error("_process_rename_job: download produced no/empty file for job %s (%s)", job.job_id, file_path)
            try:
                await msg.edit("❌ Dᴏᴡɴʟᴏᴀᴅ ᴘʀᴏᴅᴜᴄᴇᴅ ᴀɴ ᴇᴍᴘᴛʏ ᴏʀ ᴍɪssɪɴɢ ғɪʟᴇ. Pʟᴇᴀsᴇ ᴛʀʏ ᴀɢᴀɪɴ.")
            except Exception:
                pass
            if file_path and os.path.exists(file_path):
                try:
                    os.remove(file_path)
                except Exception:
                    pass
            return

        job.status = "processing"

        # [METADATA] Read the user's actual On/Off preference ONCE here.
        # Previously this flag was stored in Mongo and shown in the
        # /metadata UI but never consulted by the processing pipeline -
        # add_metadata()/convert_to_mkv() ran unconditionally for every
        # file, which meant metadata was always burned in (including the
        # unset-field default value) even for users who had switched it
        # Off. That was the actual break in the "toggle -> DB -> file"
        # chain described in the audit.
        try:
            metadata_setting = await rexbots.get_metadata(user_id)
        except Exception:
            logger.exception("_process_rename_job: failed to load metadata setting for %s", user_id)
            metadata_setting = "Off"
        metadata_enabled = str(metadata_setting).strip().lower() == "on"
        logger.info("[METADATA] User %s metadata=%s for job %s", user_id, "On" if metadata_enabled else "Off", job.job_id)

        if file_extension.lower() in ['.mp4', '.m4v']:
            # This remux (mp4 -> mkv) happens regardless of the metadata
            # preference - it exists for subtitle-track compatibility,
            # not for metadata - but it must not silently embed metadata
            # tags when the user has metadata turned Off.
            await msg.edit("MP4! Dᴇᴛᴇᴄᴛᴇᴅ. Cᴏɴᴠᴇʀᴛɪɴɢ ᴛᴏ MKV...")
            await message.reply_chat_action(ChatAction.PLAYING)
            try:
                await convert_to_mkv(file_path, metadata_path, user_id, apply_metadata=metadata_enabled)
                file_path = metadata_path
                logger.info("[FFMPEG] job %s: mp4->mkv remux complete (metadata=%s)", job.job_id, metadata_enabled)
            except Exception as e:
                logger.exception("_process_rename_job: mp4->mkv conversion failed for job %s", job.job_id)
                try:
                    await msg.edit(f"❌ Eʀʀᴏʀ Dᴜʀɪɴɢ ᴄᴏɴᴠᴇʀᴛɪɴɢ ᴛᴏ ᴍᴋᴠ... {str(e)}")
                except Exception:
                    pass
                return

        # Detect duration for video or audio files
        duration = 0
        if media_type in ["video", "audio"] or file_name.endswith((".mp4", ".mkv", ".avi", ".webm", ".mp3", ".flac", ".wav", ".ogg")):
            try:
                duration = await detect_duration(file_path)
            except Exception as e:
                logger.error(f"Failed to detect duration: {e}")
                duration = 0
        human_readable_duration = convert(duration) if duration > 0 else "N/A"

        # [METADATA] Fast path: only invoke FFmpeg for non-mp4 containers
        # when metadata is actually On. If it's Off, skip FFmpeg entirely
        # (download -> rename -> upload) - this saves CPU/disk time on
        # every file and, more importantly, guarantees an Off file is
        # never touched by FFmpeg at all.
        if metadata_enabled and file_extension.lower() not in ['.mp4', '.m4v']:
            await msg.edit("Nᴏᴡ ᴀᴅᴅɪɴɢ ᴍᴇᴛᴀᴅᴀᴛᴀ ᴅᴜᴅᴇ...!!")
            await message.reply_chat_action(ChatAction.PLAYING)
            try:
                await add_metadata(file_path, metadata_path, user_id)
                file_path = metadata_path
                logger.info("[METADATA] job %s: FFmpeg metadata embed complete", job.job_id)
            except Exception as e:
                logger.error(f"[METADATA] job {job.job_id}: failed to add metadata, uploading original file unmodified: {e}")
        elif not metadata_enabled:
            logger.info("[METADATA] job %s: metadata Off - skipping FFmpeg, uploading as-is", job.job_id)

        job.status = "uploading"
        await msg.edit("Wᴇᴡ... Iᴀm Uᴘʟᴏᴀᴅɪɴɢ ʏᴏᴜʀ ғɪʟᴇ...!!")
        await message.reply_chat_action(ChatAction.PLAYING)

        try:
            await rexbots.col.update_one(
                {"_id": user_id},
                {
                    "$inc": {"rename_count": 1},
                    "$set": {
                        "first_name": message.from_user.first_name,
                        "username": message.from_user.username,
                        "last_activity_timestamp": datetime.now()
                    }
                }
            )
        except Exception as e:
            logger.error(f"Failed to update database: {e}")

        try:
            c_caption = await rexbots.get_caption(message.chat.id)
        except Exception:
            logger.exception("_process_rename_job: failed to load caption template for %s", message.chat.id)
            c_caption = None

        if c_caption:
            try:
                caption = c_caption.format(
                    filename=new_file_name,
                    filesize=humanbytes(file_size),
                    duration=human_readable_duration
                )
            except Exception:
                logger.exception("_process_rename_job: caption template formatting failed, using default")
                caption = f"**{new_file_name}**"
        else:
            caption = f"**{new_file_name}**"

        try:
            c_thumb = await rexbots.get_thumbnail(message.chat.id)
        except Exception:
            logger.exception("_process_rename_job: failed to load thumbnail for %s", message.chat.id)
            c_thumb = None

        ph_path = None
        if c_thumb:
            try:
                ph_path = await safe_call(client.download_media, c_thumb, op_name="download_custom_thumb")
            except Exception:
                logger.exception("_process_rename_job: failed to download custom thumbnail")
                ph_path = None
        elif media_type == "video" and message.video and message.video.thumbs:
            try:
                ph_path = await safe_call(
                    client.download_media, message.video.thumbs[0].file_id, op_name="download_video_thumb"
                )
            except Exception:
                logger.debug("_process_rename_job: no usable video thumbnail")
                ph_path = None

        if ph_path:
            try:
                img = Image.open(ph_path).convert("RGB")
                img.save(ph_path, "JPEG")
            except Exception as e:
                logger.error(f"Failed to process video thumbnail: {e}")
                ph_path = None

        # Define common upload parameters
        common_upload_params = {
            'chat_id': message.chat.id,
            'caption': caption,
            'thumb': ph_path,
            'progress': progress_for_pyrogram,
            'progress_args': ("Uᴘʟᴏᴀᴅ sᴛᴀʀᴛᴇᴅ ᴅᴜᴅᴇ...!!", msg, time.time())
        }

        # Validate the file is actually there and non-empty before we
        # attempt to upload it.
        if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
            logger.error("_process_rename_job: file missing/empty before upload for job %s (%s)", job.job_id, file_path)
            try:
                await msg.edit("❌ Fɪʟᴇ ᴡᴇɴᴛ ᴍɪssɪɴɢ ʙᴇғᴏʀᴇ ᴜᴘʟᴏᴀᴅ. Pʟᴇᴀsᴇ ᴛʀʏ ᴀɢᴀɪɴ.")
            except Exception:
                pass
            return

        sent_message = None
        try:
            if media_type == "document":
                sent_message = await safe_call(client.send_document, document=file_path, **common_upload_params, op_name="send_document")
            elif media_type == "video":
                if duration > 0:
                    common_upload_params['duration'] = int(duration)
                sent_message = await safe_call(client.send_video, video=file_path, **common_upload_params, op_name="send_video")
            elif media_type == "audio":
                if duration > 0:
                    common_upload_params['duration'] = int(duration)
                sent_message = await safe_call(client.send_audio, audio=file_path, **common_upload_params, op_name="send_audio")
        except Exception as e:
            logger.exception("_process_rename_job: upload failed for job %s", job.job_id)
            try:
                await msg.edit(f"❌ Uᴘʟᴏᴀᴅ ғᴀɪʟᴇᴅ: {e}")
            except Exception:
                pass
            raise

        if sent_message is None:
            logger.error("_process_rename_job: no message was sent for job %s (unsupported media_type=%s)", job.job_id, media_type)
            return

        if Config.DUMP:
            try:
                ist = pytz.timezone('Asia/Kolkata')
                current_time = datetime.now(ist).strftime("%Y-%m-%d %H:%M:%S IST")

                first_name = message.from_user.first_name
                full_name = first_name
                if message.from_user.last_name:
                    full_name += f" {message.from_user.last_name}"
                username = f"@{message.from_user.username}" if message.from_user.username else "N/A"
                has_premium_accesss = await check_user_premium(user_id)
                premium_status = '🗸' if has_premium_accesss else '✘'

                dump_caption = (
                    f"» Usᴇʀ Dᴇᴛᴀɪʟs «\n"
                    f"ID: {user_id}\n"
                    f"Nᴀᴍᴇ: {first_name}\n"
                    f"Usᴇʀɴᴀᴍᴇ: {username}\n"
                    f"Pʀᴇᴍɪᴜᴍ: {premium_status}\n"
                    f"Tɪᴍᴇ: {current_time}\n"
                    f"Oʀɪɢɪɴᴀʟ Fɪʟᴇɴᴀᴍᴇ: {file_name}\n"
                    f"Rᴇɴᴀᴍᴇᴅ Fɪʟᴇɴᴀᴍᴇ: {new_file_name}"
                )

                dump_channel = Config.DUMP_CHANNEL
                if media_type == "document" and sent_message.document:
                    await safe_call(
                        client.send_document,
                        chat_id=dump_channel,
                        document=sent_message.document.file_id,
                        thumb=ph_path,
                        caption=dump_caption,
                        op_name="dump_send_document",
                    )
                elif media_type == "video" and sent_message.video:
                    await safe_call(
                        client.send_video,
                        chat_id=dump_channel,
                        video=sent_message.video.file_id,
                        thumb=ph_path,
                        caption=dump_caption,
                        op_name="dump_send_video",
                    )
                elif media_type == "audio" and sent_message.audio:
                    await safe_call(
                        client.send_audio,
                        chat_id=dump_channel,
                        audio=sent_message.audio.file_id,
                        thumb=ph_path,
                        caption=dump_caption,
                        op_name="dump_send_audio",
                    )
            except Exception as e:
                # The main upload already succeeded - a dump-channel
                # copy failure must not be reported as a job failure.
                logger.exception("_process_rename_job: error sending to dump channel for job %s", job.job_id)

        try:
            await msg.delete()
        except Exception:
            pass

    except Exception:
        logger.exception("_process_rename_job: job %s failed", job.job_id)
        if msg is not None:
            try:
                await msg.edit("❌ Eʀʀᴏʀ ᴅᴜʀɪɴɢ ʀᴇɴᴀᴍɪɴɢ. Pʟᴇᴀsᴇ ᴛʀʏ ᴀɢᴀɪɴ.")
            except Exception:
                pass
        job.status = "failed"
        # Deliberately not re-raised past this point for the user-facing
        # side: JobQueue also catches this and marks the job failed +
        # logs it, but we've already given the user a clear message and
        # cleaned up below, so the worker simply moves on to the next job.
    finally:
        # Clean up files regardless of success/failure/cancellation.
        for path in [download_path, metadata_path]:
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                except Exception as e:
                    logger.warning(f"Error removing file {path}: {e}")

# ----------------------------------------
# 𝐌𝐀𝐃𝐄 𝐁𝐘 𝐀𝐁𝐇𝐈
# 𝐓𝐆 𝐈𝐃 : @𝐂𝐋𝐔𝐓𝐂𝐇𝟎𝟎𝟖
# 𝐀𝐍𝐘 𝐈𝐒𝐒𝐔𝐄𝐒 𝐎𝐑 𝐀𝐃𝐃𝐈𝐍𝐆 𝐌𝐎𝐑𝐄 𝐓𝐇𝐈𝐍𝐆𝐬 𝐂𝐀𝐍 𝐂𝐎𝐍𝐓𝐀𝐂𝐓 𝐌𝐄
# ----------------------------------------
@Client.on_message(filters.command("showformat") & filters.private)
@check_ban
@check_fsub
async def show_format_cmd(client, message: Message):
    """Shows the user their currently set auto-rename format."""
    user_id = message.from_user.id
    
    # 1. Fetch the format template from the database
    # This calls the same function used in your auto_rename_files handler
    try:
        format_template = await rexbots.get_format_template(user_id)
    except Exception as e:
        # Handle potential database errors (optional but recommended)
        await message.reply_text(f"❌ Eʀʀᴏʀ ғᴇᴛᴄʜɪɴɢ ғᴏʀᴍᴀᴛ: {e}")
        return

    # 2. Check if a format was found
    if format_template:
        response_text = (
            f"✨ Yᴏᴜʀ ᴄᴜʀʀᴇɴᴛ Aᴜᴛᴏ Rᴇɴᴀᴍᴇ Fᴏʀᴍᴀᴛ ɪs:\n\n"
            f"/autorename `{format_template}`\n\n"
            "Uꜱᴇ /autorename ᴛᴏ ᴄʜᴀɴɢᴇ ɪᴛ."
        )
    else:
        response_text = (
            "⚠️ Yᴏᴜ ʜᴀᴠᴇ ɴᴏᴛ ꜱᴇᴛ ᴀɴ Aᴜᴛᴏ Rᴇɴᴀᴍᴇ Fᴏʀᴍᴀᴛ ʏᴇᴛ.\n"
            "Pʟᴇᴀꜱᴇ ꜱᴇᴛ ᴏɴᴇ ᴜꜱɪɴɢ /autorename."
        )

    # 3. Send the response
    await message.reply_text(response_text)
# ----------------------------------------
# 𝐌𝐀𝐃𝐄 𝐁𝐘 𝐀𝐁𝐇𝐈
# 𝐓𝐆 𝐈𝐃 : @𝐂𝐋𝐔𝐓𝐂𝐇𝟎𝟎𝟖
# 𝐀𝐍𝐘 𝐈𝐒𝐒𝐔𝐄𝐒 𝐎𝐑 𝐀𝐃𝐃𝐈𝐍𝐆 𝐌𝐎𝐑𝐄 𝐓𝐇𝐈𝐍𝐆𝐬 𝐂𝐀𝐍 𝐂𝐎𝐍𝐓𝐀𝐂𝐓 𝐌𝐄
# ----------------------------------------
@Client.on_message(filters.command("end_sequence") & filters.private)
@check_ban
@check_fsub
async def end_sequence(client, message: Message):
    user_id = message.from_user.id
    if user_id not in active_sequences:
        await message.reply_text("Wʜᴀᴛ ᴀʀᴇ ʏᴏᴜ ᴅᴏɪɴɢ ɴᴏ ᴀᴄᴛɪᴠᴇ sᴇǫᴜᴇɴᴄᴇ ғᴏᴜɴᴅ...!!")
    else:
        file_list = active_sequences.pop(user_id, [])
        delete_messages = message_ids.pop(user_id, [])
        count = len(file_list)

        if not file_list:
            await message.reply_text("Nᴏ ғɪʟᴇs ᴡᴇʀᴇ sᴇɴᴛ ɪɴ ᴛʜɪs sᴇǫᴜᴇɴᴄᴇ....ʙʀᴏ...!!")
        else:
            file_list.sort(key=lambda x: x["episode_num"] if x["episode_num"] is not None else float('inf'))
            await message.reply_text(f"Sᴇǫᴜᴇɴᴄᴇ ᴇɴᴅᴇᴅ. Nᴏᴡ sᴇɴᴅɪɴɢ ʏᴏᴜʀ {count} ғɪʟe(s) ʙᴀᴄᴋ ɪɴ sᴇǫᴜᴇɴᴄᴇ...!!")

            for index, file_info in enumerate(file_list, 1):
                try:
                    await asyncio.sleep(0.5)

                    original_message = file_info["message"]

                    if original_message.document:
                        await client.send_document(
                            message.chat.id,
                            original_message.document.file_id,
                            caption=f"{file_info['file_name']}"
                        )
                    elif original_message.video:
                        await client.send_video(
                            message.chat.id,
                            original_message.video.file_id,
                            caption=f"{file_info['file_name']}"
                        )
                    elif original_message.audio:
                        await client.send_audio(
                            message.chat.id,
                            original_message.audio.file_id,
                            caption=f"{file_info['file_name']}"
                        )
                except Exception as e:
                    await message.reply_text(f"Fᴀɪʟᴇᴅ ᴛᴏ sᴇɴᴅ ғɪʟᴇ: {file_info.get('file_name', '')}\n{e}")

            await message.reply_text(f"✅ Aʟʟ {count} ғɪʟes sᴇɴᴛ sᴜᴄᴄᴇssғᴜʟʟʏ ɪɴ sᴇǫᴜᴇɴᴄᴇ!")

        try:
            await client.delete_messages(chat_id=message.chat.id, message_ids=delete_messages)
        except Exception as e:
            print(f"Error deleting messages: {e}")

async def _build_metadata_args(user_id):
    """Fetch the user's configured metadata fields and turn them into
    ffmpeg '-metadata ...' arguments. Isolated so both call sites
    (plain remux and mp4->mkv remux) build the exact same tags."""
    return [
        '-metadata', f'title={await rexbots.get_title(user_id)}',
        '-metadata', f'artist={await rexbots.get_artist(user_id)}',
        '-metadata', f'author={await rexbots.get_author(user_id)}',
        '-metadata:s:v', f'title={await rexbots.get_video(user_id)}',
        '-metadata:s:a', f'title={await rexbots.get_audio(user_id)}',
        '-metadata:s:s', f'title={await rexbots.get_subtitle(user_id)}',
        '-metadata', f'encoded_by={await rexbots.get_encoded_by(user_id)}',
        '-metadata', f'custom_tag={await rexbots.get_custom_tag(user_id)}',
    ]


async def _verify_output(output_path, expect_metadata_title=None):
    """Verify FFmpeg actually produced a usable file, and - when
    metadata was supposed to be embedded - that ffprobe can read the
    title back out. This is the check the audit called out: MongoDB
    holding a value is not proof the file contains it."""
    if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError("FFmpeg reported success but output file is missing/empty")

    ffprobe_cmd = shutil.which('ffprobe')
    if not ffprobe_cmd:
        logger.warning("[FFMPEG] ffprobe not found in PATH - skipping metadata verification")
        return

    proc = await asyncio.create_subprocess_exec(
        ffprobe_cmd, '-v', 'error', '-show_entries', 'format_tags=title',
        '-of', 'default=noprint_wrappers=1:nokey=1', output_path,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    out, err = await proc.communicate()
    if proc.returncode != 0:
        logger.warning("[FFMPEG] ffprobe verification failed to run: %s", err.decode(errors="ignore").strip())
        return
    if expect_metadata_title:
        probed_title = out.decode(errors="ignore").strip()
        if probed_title != expect_metadata_title:
            logger.warning(
                "[FFMPEG] title mismatch after embed: expected %r, ffprobe read %r",
                expect_metadata_title, probed_title,
            )


async def add_metadata(input_path, output_path, user_id):
    ffmpeg_cmd = shutil.which('ffmpeg')
    if not ffmpeg_cmd:
        # [FFMPEG] Do not silently skip - the caller logs this and keeps
        # the original file, but the failure itself must be loud.
        logger.error("[FFMPEG] ERROR: ffmpeg executable not found")
        raise RuntimeError("FFmpeg not found in PATH")

    title_value = await rexbots.get_title(user_id)
    metadata_args = await _build_metadata_args(user_id)

    metadata_command = [
        ffmpeg_cmd,
        '-i', input_path,
        *metadata_args,
        '-map', '0',
        '-c', 'copy',
        '-loglevel', 'error',
        '-y',
        output_path
    ]

    process = await asyncio.create_subprocess_exec(
        *metadata_command,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE
    )
    _, stderr = await process.communicate()

    if process.returncode != 0:
        # Original file is untouched - output_path was never completed.
        raise RuntimeError(f"FFmpeg error: {stderr.decode(errors='ignore')}")

    # Confirm the processed file really exists/contains the metadata
    # before the caller is allowed to treat it as the new file_path.
    await _verify_output(output_path, expect_metadata_title=title_value)


async def convert_to_mkv(input_path, output_path, user_id, apply_metadata=True):
    """Remux a video into an MKV container (stream copy, no re-encode).

    apply_metadata controls whether the user's configured metadata tags
    are embedded during this remux. This remux itself runs unconditionally
    (it exists for subtitle-track compatibility with mp4/m4v sources) but
    must NOT burn in metadata tags when the user has metadata set to Off.
    """
    ffmpeg_cmd = shutil.which('ffmpeg')
    if not ffmpeg_cmd:
        logger.error("[FFMPEG] ERROR: ffmpeg executable not found")
        raise RuntimeError("FFmpeg not found in PATH")

    title_value = None
    metadata_args = []
    if apply_metadata:
        title_value = await rexbots.get_title(user_id)
        metadata_args = await _build_metadata_args(user_id)

    metadata_add_cmd = [
        ffmpeg_cmd,
        '-hide_banner',
        '-i', input_path,
        *metadata_args,
        '-map', '0',
        '-c', 'copy',
        '-f', 'matroska',
        '-y',
        output_path
    ]

    process = await asyncio.create_subprocess_exec(
        *metadata_add_cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE
    )
    _, stderr = await process.communicate()

    if process.returncode != 0:
        error_msg = stderr.decode(errors='ignore').strip()
        raise RuntimeError(f"MKV conversion failed: {error_msg}")

    await _verify_output(output_path, expect_metadata_title=title_value if apply_metadata else None)


# ----------------------------------------
# 𝐌𝐀𝐃𝐄 𝐁𝐘 𝐀𝐁𝐇𝐈
# 𝐓𝐆 𝐈𝐃 : @𝐂𝐋𝐔𝐓𝐂𝐇𝟎𝟎𝟖
# 𝐀𝐍𝐘 𝐈𝐒𝐒𝐔𝐄𝐒 𝐎𝐑 𝐀𝐃𝐃𝐈𝐍𝐆 𝐌𝐎𝐑𝐄 𝐓𝐇𝐈𝐍𝐆𝐬 𝐂𝐀𝐍 𝐂𝐎𝐍𝐓𝐀𝐂𝐓 𝐌𝐄
# ----------------------------------------
