#!/usr/bin/env python3

from __future__ import annotations
import os
import time
import logging
from dotenv import load_dotenv
from yandex_cloud_ml_sdk import YCloudML

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Загружаем переменные окружения
load_dotenv()

messages_1 = [
    {
        "role": "system",
        "text": "Ты профессиональный умный помощник, отвечай на вопросы кратко и понятно.",
    },
    {
        "role": "user",
        "text": input("""Введите ваш вопрос: """),
    },
]



def main():
    # Получаем учетные данные из переменных окружения
    folder_id = os.getenv("YANDEX_FOLDER_ID")
    api_key = os.getenv("YANDEX_API_KEY")
    
    if not folder_id or folder_id == "<идентификатор_каталога>":
        raise ValueError(
            "YANDEX_FOLDER_ID не найден в переменных окружения. "
            "Установите его в файле .env"
        )
    
    if not api_key or api_key == "<API-ключ>":
        raise ValueError(
            "YANDEX_API_KEY не найден в переменных окружения. "
            "Установите его в файле .env"
        )
    
    logger.info("Инициализация Yandex Cloud ML SDK...")
    sdk = YCloudML(
        folder_id=folder_id,
        auth=api_key,
    )

    model = sdk.models.completions("yandexgpt")
    logger.info("Модель yandexgpt инициализирована")

    # Variant 1: wait for the operation to complete using 5-second sleep periods
    print("\n" + "=" * 50)
    print("Variant 1: Ожидание с проверкой статуса каждые 5 секунд")
    print("=" * 50)

    try:
        logger.info("Запуск отложенной генерации (Variant 1)...")
        operation = model.configure(temperature=0.5).run_deferred(messages_1)

        status = operation.get_status()
        logger.info(f"Начальный статус операции: {status}")
        
        while status.is_running:
            logger.info("Операция выполняется, ожидание 5 секунд...")
            time.sleep(5)
            status = operation.get_status()
            logger.debug(f"Текущий статус: {status}")

        result = operation.get_result()
        print("\nРезультат:")
        print(result)
        logger.info("Генерация завершена успешно (Variant 1)")
        
    except Exception as e:
        logger.error(f"Ошибка при выполнении Variant 1: {e}", exc_info=True)
        print(f"Ошибка: {e}")



if __name__ == "__main__":
    main()
