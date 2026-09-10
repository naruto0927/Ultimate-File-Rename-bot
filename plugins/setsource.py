# ----------------------------------------
# /setsource — choose what text the rename pipeline extracts
# episode/season/audio/quality info FROM.
#
# Integrated from the supplied reference "auto_rename.py":
#   filename -> 📄 File Name       (use only the incoming file's filename)
#   caption  -> 📝 Caption Only    (use only the Telegram caption)
#   both     -> 🔀 Both            (caption first, filename as fallback)
#
# The choice is per-user and persisted via helper.database.rexbots
# (rexbots.get_rename_source / rexbots.set_rename_source), reusing the
# repository's existing Mongo-backed user collection rather than
# introducing a second storage system. plugins/file_rename.py reads it
# at process time via `_get_extraction_source_text`.
# ----------------------------------------
import logging

from pyrogram import Client, filters
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from helper.database import rexbots

logger = logging.getLogger(__name__)

SOURCE_LABELS = {
    "filename": "📄 File Name",
    "caption": "📝 Caption Only",
    "both": "🔀 Both  (caption → filename)",
}


def _source_keyboard(current: str) -> InlineKeyboardMarkup:
    rows = []
    for key, label in SOURCE_LABELS.items():
        rows.append([InlineKeyboardButton(
            ("✅ " if current == key else "") + label,
            callback_data=f"setsource_{key}",
        )])
    return InlineKeyboardMarkup(rows)


@Client.on_message(filters.private & filters.command("setsource"))
async def cmd_setsource(client: Client, message: Message):
    user_id = message.from_user.id
    try:
        current = await rexbots.get_rename_source(user_id)
    except Exception:
        logger.exception("cmd_setsource: failed to load current source for %s", user_id)
        current = "filename"

    await message.reply_text(
        "◈ <b>Metadata Source</b>\n\n"
        "Where should I look for episode/season/quality info?\n\n"
        f"Current: <b>{SOURCE_LABELS.get(current, current)}</b>",
        reply_markup=_source_keyboard(current),
    )


@Client.on_callback_query(filters.regex(r"^setsource_(filename|caption|both)$"))
async def cb_setsource(client: Client, update: CallbackQuery):
    user_id = update.from_user.id

    data = update.data or ""
    parts = data.split("_", 1)
    if len(parts) != 2 or parts[1] not in SOURCE_LABELS:
        # Defensive: the regex filter already guarantees this, but a
        # callback handler should never trust callback_data blindly.
        await update.answer("Invalid selection.", show_alert=True)
        return
    src = parts[1]

    try:
        await rexbots.set_rename_source(user_id, src)
    except Exception:
        logger.exception("cb_setsource: failed to save source %s for %s", src, user_id)
        await update.answer("⚠️ Couldn't save that, please try again.", show_alert=True)
        return

    await update.answer(f"✅ Source: {SOURCE_LABELS[src]}", show_alert=True)
    try:
        await update.message.edit_text(
            f"◈ <b>Metadata Source</b>\n\nCurrent: <b>{SOURCE_LABELS[src]}</b>",
            reply_markup=_source_keyboard(src),
        )
    except Exception:
        # e.g. message content identical / already edited concurrently -
        # not worth surfacing to the user since the answer() above
        # already confirmed the change.
        pass
