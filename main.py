import asyncio
import time
import sys
from threads_parser import ThreadsParser
from telegram_poster import TelegramPoster
from config import Config

class ThreadsToTelegramBot:
    def __init__(self):
        self.parser = ThreadsParser()
        self.poster = TelegramPoster()
    
    async def process_new_posts(self):
        """Обрабатывает новые посты"""
        print("Проверка новых постов...")
        
        posts = await self.parser.get_new_posts()
        
        if not posts:
            print("Новых постов не найдено")
            return
        
        print(f"Найдено {len(posts)} новых постов")
        
        for i, post in enumerate(posts):
            print(f"Обработка поста {i+1}/{len(posts)}: {post['id']}")
            
            success = await self.poster.send_post(post)
            
            if success:
                self.parser.mark_as_processed(post['id'])
                print(f"Пост {post['id']} успешно обработан")
            else:
                print(f"Ошибка при обработке поста {post['id']}")
            
            # Увеличиваем задержку между постами
            if i < len(posts) - 1:  # Не ждем после последнего поста
                wait_time = 30  # 30 секунд между постами
                print(f"⏳ Ожидание {wait_time} секунд перед следующим постом...")
                await asyncio.sleep(wait_time)
    
    async def run(self):
        """Основной цикл работы бота"""
        print("Бот запущен...")
        print(f"Режим отладки: {'ВКЛ' if Config.DEBUG else 'ВЫКЛ'}")
        print(f"Интервал проверки: {Config.CHECK_INTERVAL} секунд")
        print(f"Профиль: {Config.THREADS_PROFILE_URL}")
        
        while True:
            try:
                await self.process_new_posts()
                print(f"Ожидание {Config.CHECK_INTERVAL} секунд до следующей проверки...")
                await asyncio.sleep(Config.CHECK_INTERVAL)
                
            except KeyboardInterrupt:
                print("\nБот остановлен пользователем")
                break
            except Exception as e:
                print(f"Критическая ошибка: {e}")
                await asyncio.sleep(60)  # Ждем перед повторной попыткой

async def main():
    bot = ThreadsToTelegramBot()
    await bot.run()

if __name__ == "__main__":
    asyncio.run(main())