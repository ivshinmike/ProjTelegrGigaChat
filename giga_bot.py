"""
Telegram-бот для работы с GigaChat API.
Отвечает на сообщения пользователей, используя GigaChat для генерации ответов.
Использует библиотеку PyTelegramBotAPI (telebot).
"""

import os
import logging
import re
from dotenv import load_dotenv
import telebot
from telebot import types
from get_token import get_gigachat_client, get_gigachat_token

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Загружаем переменные окружения
load_dotenv()

# Получаем токен бота из переменных окружения
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

if not BOT_TOKEN:
    raise ValueError(
        "TELEGRAM_BOT_TOKEN не найден в переменных окружения. "
        "Установите его в файле .env"
    )

# Создаем экземпляр бота
bot = telebot.TeleBot(BOT_TOKEN)

# Глобальная переменная для клиента GigaChat
giga_client = None


def escape_markdown_v2(text):
    """
    Экранирует специальные символы для MarkdownV2 в Telegram.
    
    Args:
        text: Текст для экранирования
        
    Returns:
        str: Экранированный текст
    """
    # Символы, которые нужно экранировать в MarkdownV2
    special_chars = r'_*[]()~`>#+-=|{}.!'
    return re.sub(f'([{re.escape(special_chars)}])', r'\\\1', text)


def format_text_for_telegram(text, parse_mode='auto'):
    """
    Форматирует текст для отправки в Telegram.
    Автоматически определяет тип разметки и выбирает подходящий режим парсинга.
    
    Args:
        text: Исходный текст
        parse_mode: Режим парсинга ('auto', 'HTML', 'MarkdownV2', или None)
        
    Returns:
        tuple: (отформатированный_текст, режим_парсинга)
    """
    if not text:
        return text, None
    
    # Автоматическое определение типа разметки
    if parse_mode == 'auto':
        # Проверяем наличие markdown разметки
        has_markdown = bool(re.search(r'\*\*.*?\*\*|__.*?__|\*.*?\*|_.*?_|`.*?`|\[.*?\]\(.*?\)', text))
        
        if has_markdown:
            # Используем MarkdownV2, но не экранируем, так как разметка уже есть
            return text, 'MarkdownV2'
        else:
            # Используем HTML и экранируем HTML-символы
            html_escaped = (
                text.replace('&', '&amp;')
                    .replace('<', '&lt;')
                    .replace('>', '&gt;')
            )
            return html_escaped, 'HTML'
    
    # Если указан конкретный режим
    if parse_mode == 'HTML':
        html_escaped = (
            text.replace('&', '&amp;')
                .replace('<', '&lt;')
                .replace('>', '&gt;')
        )
        return html_escaped, 'HTML'
    elif parse_mode == 'MarkdownV2':
        return escape_markdown_v2(text), 'MarkdownV2'
    
    # Если parse_mode=None, возвращаем текст как есть
    return text, None


def send_message_safe(bot, chat_id, text, reply_to_message_id=None, parse_mode='HTML'):
    """
    Безопасно отправляет сообщение с обработкой ошибок форматирования.
    
    Args:
        bot: Экземпляр бота
        chat_id: ID чата
        text: Текст сообщения
        reply_to_message_id: ID сообщения для ответа
        parse_mode: Режим парсинга
    """
    if not text:
        return
    
    # Пытаемся отправить с форматированием
    try:
        formatted_text, actual_parse_mode = format_text_for_telegram(text, parse_mode)
        
        if actual_parse_mode:
            bot.send_message(
                chat_id,
                formatted_text,
                reply_to_message_id=reply_to_message_id,
                parse_mode=actual_parse_mode
            )
        else:
            bot.send_message(
                chat_id,
                formatted_text,
                reply_to_message_id=reply_to_message_id
            )
    except Exception as e:
        # Если не удалось отправить с форматированием, отправляем без него
        logger.warning(f"Ошибка при отправке с форматированием: {e}. Отправляю без форматирования.")
        try:
            bot.send_message(
                chat_id,
                text,
                reply_to_message_id=reply_to_message_id
            )
        except Exception as e2:
            logger.error(f"Ошибка при отправке сообщения: {e2}")
            # В крайнем случае отправляем упрощенный текст
            simple_text = re.sub(r'[^\w\s\.,!?;:()\-+=@#$%^&*\[\]{}|\\/"\'`~<>]', '', text)
            bot.send_message(
                chat_id,
                simple_text[:4000],  # Ограничение длины
                reply_to_message_id=reply_to_message_id
            )


def init_gigachat_client():
    """Инициализирует клиент GigaChat"""
    global giga_client
    
    try:
        verify_ssl_env = os.getenv("GIGACHAT_VERIFY_SSL", "True")
        verify_ssl = verify_ssl_env.lower() in ("true", "1", "yes")
        
        logger.info("Инициализация клиента GigaChat...")
        # verify_ssl=False означает отключить проверку SSL (для self-signed сертификатов)
        giga_client = get_gigachat_client(verify_ssl=not verify_ssl)
        logger.info("Клиент GigaChat успешно инициализирован")
    except Exception as e:
        logger.error(f"Ошибка при инициализации клиента GigaChat: {e}", exc_info=True)
        raise


@bot.message_handler(commands=['start'])
def handle_start(message):
    """Обработчик команды /start"""
    welcome_message = (
        "👋 Привет! Я бот, использующий GigaChat для ответов на ваши вопросы.\n\n"
        "Просто отправьте мне сообщение, и я постараюсь на него ответить!\n\n"
        "Доступные команды:\n"
        "/start - Начать работу с ботом\n"
        "/help - Показать справку\n"
        "/status - Показать статус подключения к GigaChat"
    )
    bot.reply_to(message, welcome_message)


@bot.message_handler(commands=['help'])
def handle_help(message):
    """Обработчик команды /help"""
    help_text = (
        "📚 Справка по использованию бота:\n\n"
        "Я использую GigaChat для генерации ответов на ваши вопросы.\n\n"
        "Просто напишите мне любой вопрос или сообщение, и я постараюсь помочь!\n\n"
        "Команды:\n"
        "/start - Начать работу\n"
        "/help - Показать эту справку\n"
        "/status - Проверить статус подключения"
    )
    bot.reply_to(message, help_text)


@bot.message_handler(commands=['status'])
def handle_status(message):
    """Обработчик команды /status - проверяет статус подключения к GigaChat"""
    global giga_client
    
    try:
        if giga_client is None:
            bot.reply_to(message, "❌ Клиент GigaChat не инициализирован")
            return
        
        # Получаем информацию о токене
        verify_ssl_env = os.getenv("GIGACHAT_VERIFY_SSL", "True")
        # Если GIGACHAT_VERIFY_SSL="False", то verify_ssl=False (отключаем проверку SSL)
        verify_ssl = verify_ssl_env.lower() not in ("true", "1", "yes")
        
        token, seconds, time_str = get_gigachat_token(verify_ssl=verify_ssl)
        
        status_message = (
            f"✅ Подключение к GigaChat активно\n\n"
            f"⏱ Токен действителен еще: {time_str}\n"
            f"⏳ Секунд до истечения: {seconds}"
        )
        
        bot.reply_to(message, status_message)
    except Exception as e:
        logger.error(f"Ошибка при проверке статуса: {e}")
        bot.reply_to(message, f"❌ Ошибка при проверке статуса: {str(e)}")


@bot.message_handler(func=lambda message: message.text and not message.text.startswith('/'), content_types=['text'])
def handle_message(message):
    """Обработчик текстовых сообщений от пользователей (не команд)"""
    global giga_client
    
    user_message = message.text
    
    # Показываем индикатор печати
    bot.send_chat_action(message.chat.id, 'typing')
    
    try:
        # Проверяем, инициализирован ли клиент
        if giga_client is None:
            bot.reply_to(
                message,
                "❌ Ошибка: клиент GigaChat не инициализирован. "
                "Проверьте настройки в файле .env"
            )
            return
        
        # Отправляем сообщение в GigaChat и получаем ответ
        response = giga_client.chat(user_message)
        
        # Извлекаем текст ответа
        if hasattr(response, 'choices') and len(response.choices) > 0:
            answer = response.choices[0].message.content
        elif hasattr(response, 'content'):
            answer = response.content
        elif isinstance(response, str):
            answer = response
        else:
            # Пытаемся найти текст ответа в других атрибутах
            answer = str(response)
            if hasattr(response, 'message') and hasattr(response.message, 'content'):
                answer = response.message.content
        
        # Отправляем ответ пользователю с поддержкой форматирования
        send_message_safe(bot, message.chat.id, answer, reply_to_message_id=message.message_id)
        
    except Exception as e:
        logger.error(f"Ошибка при обработке сообщения: {e}", exc_info=True)
        bot.reply_to(
            message,
            f"❌ Произошла ошибка при обработке вашего запроса:\n{str(e)}\n\n"
            "Попробуйте еще раз или используйте команду /status для проверки подключения."
        )


def main():
    """Основная функция для запуска бота"""
    # Инициализируем клиент GigaChat
    try:
        init_gigachat_client()
    except Exception as e:
        logger.error(f"Не удалось инициализировать клиент GigaChat: {e}")
        logger.warning("Бот будет запущен, но не сможет отвечать на сообщения")
    
    # Запускаем бота
    logger.info("Бот запущен и готов к работе...")
    bot.infinity_polling(timeout=10, long_polling_timeout=5)


if __name__ == "__main__":
    main()
