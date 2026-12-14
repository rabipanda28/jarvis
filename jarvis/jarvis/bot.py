"""Telegram front end: the only place approvals happen. Owner only, private chat only."""
import os
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions, Update
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler, Defaults,
                          MessageHandler, filters)

from . import agent, config, policy, store
from .google_api import Google
from .jobs import JOBS

LIMIT = 3900


def chunks(text):
    return [text[i:i + LIMIT] for i in range(0, len(text), LIMIT)] or [""]


async def say(bot, chat, text):
    for part in chunks(text):
        await bot.send_message(chat, part)


async def push_approvals(bot, chat, everything=False):
    for action in store.pending(unnotified_only=not everything):
        parts = chunks(policy.describe(action))     # always show the whole payload
        for part in parts[:-1]:
            await bot.send_message(chat, part)
        buttons = InlineKeyboardMarkup([[
            InlineKeyboardButton("Approve", callback_data=f"y:{action['id']}"),
            InlineKeyboardButton("Reject", callback_data=f"n:{action['id']}")]])
        await bot.send_message(chat, parts[-1], reply_markup=buttons)
        store.mark_notified(action["id"])


def build(google, token, owner) -> Application:
    app = (Application.builder().token(token)
           # link previews would fetch URLs found in mail, which can leak data
           .defaults(Defaults(link_preview_options=LinkPreviewOptions(is_disabled=True),
                              tzinfo=ZoneInfo(config.TZ)))
           .concurrent_updates(True).build())
    mine = filters.User(owner) & filters.ChatType.PRIVATE

    async def execute(bot, prompt, quiet=False):
        reply = await agent.run(google, prompt)
        if not (quiet and reply.strip() == "NOTHING"):
            await say(bot, owner, reply)
        await push_approvals(bot, owner)

    async def command(update: Update, context):
        name = update.message.text.split()[0].lstrip("/").split("@")[0]
        await update.message.reply_text(f"Running {name}...")
        await execute(context.bot, JOBS[name]["prompt"])

    async def chat(update: Update, context):
        # Each message is a fresh run; a reply-to quotes the earlier message for context.
        quoted = update.message.reply_to_message
        context_text = f"\n\nI am replying to this earlier message:\n{quoted.text}" if quoted and quoted.text else ""
        await execute(context.bot, update.message.text + context_text)

    async def pending(update: Update, context):
        if not store.pending():
            await update.message.reply_text("Nothing pending.")
        await push_approvals(context.bot, owner, everything=True)

    async def button(update: Update, context):
        q = update.callback_query
        if q.from_user.id != owner:
            return
        await q.answer()
        verdict, action_id = q.data.split(":")
        result = policy.decide(google, int(action_id), verdict == "y")
        await q.edit_message_reply_markup(None)
        await context.bot.send_message(owner, result)

    async def scheduled(context):
        name = context.job.data
        await execute(context.bot, JOBS[name]["prompt"], quiet=(name == "triage"))

    app.add_handler(CommandHandler(list(JOBS), command, filters=mine))
    app.add_handler(CommandHandler("pending", pending, filters=mine))
    app.add_handler(MessageHandler(mine & filters.TEXT & ~filters.COMMAND, chat))
    app.add_handler(CallbackQueryHandler(button, pattern=r"^[yn]:\d+$"))
    for name, job in JOBS.items():
        for at in job["at"]:
            # run_daily days: 0 = Sunday ... 6 = Saturday
            app.job_queue.run_daily(scheduled, at.replace(tzinfo=ZoneInfo(config.TZ)),
                                    days=job["days"], data=name, name=f"{name}-{at}",
                                    job_kwargs={"misfire_grace_time": 3600})
    return app


def main():
    build(Google(), os.environ["TELEGRAM_BOT_TOKEN"], int(os.environ["TELEGRAM_OWNER_ID"])).run_polling()
