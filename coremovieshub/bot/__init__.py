# coremovieshub/bot/__init__.py

from django.conf import settings
from .handlers import handle_channel_post
from coremovieshub.services.telegram_api import api_root

from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ConversationHandler,
    ChatMemberHandler,
    filters,
)

from .handlers import (
    start,
    upload_start,
    title_received,
    category_chosen,
    year_received,
    quality_received,
    video_received,
    cancel,
    search_movies,
    digest_subscribe,
    digest_unsubscribe,
    telegram_queue_error_handler,
    handle_chat_member,
    TITLE,
    CATEGORY_STATE,
    YEAR,
    QUALITY,
    UPLOAD,
)

def setup_bot():
    application = (
        ApplicationBuilder()
        .token(settings.TELEGRAM_BOT_TOKEN)
        .base_url(f"{api_root()}/bot")
        .base_file_url(f"{api_root()}/file/bot")
        .local_mode(bool(settings.TELEGRAM_LOCAL_API_ENABLED))
        .connect_timeout(30.0)
        .read_timeout(30.0)
        .build()
    )

    application.add_error_handler(telegram_queue_error_handler)

    # Requires the bot to be an administrator in MAIN_CHANNEL_ID and the
    # webhook to request the chat_member update type.
    application.add_handler(
        ChatMemberHandler(handle_chat_member, ChatMemberHandler.CHAT_MEMBER)
    )

    # Basic Commands
    application.add_handler(
        CommandHandler("start", start)
    )

    application.add_handler(
        CommandHandler("search", search_movies)
    )
    application.add_handler(
        CommandHandler("digest_subscribe", digest_subscribe)
    )
    application.add_handler(
        CommandHandler("digest_unsubscribe", digest_unsubscribe)
    )

    # Upload Conversation
    conv_handler = ConversationHandler(
        entry_points=[
            CommandHandler(
                "upload",
                upload_start,
            )
        ],
        states={
            TITLE: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    title_received,
                )
            ],
            CATEGORY_STATE: [
                CallbackQueryHandler(
                    category_chosen
                )
            ],
            YEAR: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    year_received,
                )
            ],
            QUALITY: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    quality_received,
                )
            ],
            UPLOAD: [
                MessageHandler(
                    filters.VIDEO,
                    video_received,
                )
            ],
        },
        fallbacks=[
            CommandHandler(
                "cancel",
                cancel,
            )
        ],
    )

    application.add_handler(conv_handler)
    
    # application.add_handler(
    #     MessageHandler(
    #         filters.ChatType.CHANNEL,
    #         handle_channel_post
    #         )
    #     )
    
    application.add_handler(
        MessageHandler(
            (
                filters.UpdateType.CHANNEL_POST
                | filters.ChatType.SUPERGROUP
                )
            &
            (filters.VIDEO | filters.Document.ALL),
            handle_channel_post,
            )
        )

    return application
