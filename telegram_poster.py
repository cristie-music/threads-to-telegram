import asyncio
import os
import re
import time
from telegram import Bot, InputMediaPhoto
from telegram.error import TelegramError, RetryAfter
from config import Config

class TelegramPoster:
    def __init__(self):
        self.bot = Bot(token=Config.TELEGRAM_BOT_TOKEN)
        self.channel_id = Config.TELEGRAM_CHANNEL_ID
        self.last_send_time = 0
        self.min_interval = 20  # Минимальный интервал между отправками в секундах
    
    async def _rate_limit(self):
        """Ограничение частоты отправки сообщений"""
        current_time = time.time()
        time_since_last_send = current_time - self.last_send_time
        
        if time_since_last_send < self.min_interval:
            wait_time = self.min_interval - time_since_last_send
            print(f"⏳ Ожидание {wait_time:.1f} секунд из-за rate limiting...")
            await asyncio.sleep(wait_time)
        
        self.last_send_time = time.time()
    
    async def _handle_telegram_error(self, error, retry_count=0):
        """Обработка ошибок Telegram с повторными попытками"""
        max_retries = 3
        
        if isinstance(error, RetryAfter):
            wait_time = error.retry_after
            print(f"⚠️ Telegram Flood control. Ожидание {wait_time} секунд...")
            await asyncio.sleep(wait_time)
            return True  # Повторить попытку
        
        elif "Flood control" in str(error):
            # Извлекаем время ожидания из сообщения об ошибке
            match = re.search(r'Retry in (\d+)', str(error))
            if match:
                wait_time = int(match.group(1))
            else:
                wait_time = 30  # Значение по умолчанию
            
            print(f"⚠️ Telegram Flood control. Ожидание {wait_time} секунд...")
            await asyncio.sleep(wait_time)
            return True  # Повторить попытку
        
        elif retry_count < max_retries:
            wait_time = (retry_count + 1) * 10  # Увеличиваем время ожидания с каждой попыткой
            print(f"⚠️ Ошибка Telegram: {error}. Повторная попытка {retry_count + 1}/{max_retries} через {wait_time} секунд...")
            await asyncio.sleep(wait_time)
            return True  # Повторить попытку
        
        else:
            print(f"❌ Ошибка Telegram после {max_retries} попыток: {error}")
            return False  # Не повторять
    
    async def send_post(self, post_data):
        """Отправляет пост в Telegram канал"""
        max_retries = 3
        retry_count = 0
        
        while retry_count <= max_retries:
            try:
                await self._rate_limit()  # Ограничение частоты
                
                text = post_data['text']
                images = post_data['images']
                
                print(f"📝 Обработка поста {post_data['id']}: текст {len(text)} символов, изображений: {len(images)}")
                
                # Добавляем оригинальную ссылку на пост
                if post_data.get('url'):
                    text += f"\n\n📎 Оригинальный пост: {post_data['url']}"
                
                if Config.DEBUG:
                    print("🔧 Режим отладки - сохранение в файл")
                    await self._save_debug_post(post_data)
                    return True
                
                # Отправляем в зависимости от типа контента
                if images:
                    success = await self._send_with_images(text, images)
                else:
                    print("📤 Отправка текстового поста")
                    success = await self._send_text_only(text)
                
                if success:
                    return True
                else:
                    retry_count += 1
                    continue
                    
            except (TelegramError, Exception) as e:
                should_retry = await self._handle_telegram_error(e, retry_count)
                if should_retry:
                    retry_count += 1
                    continue
                else:
                    return False
        
        return False
    
    async def _send_text_only(self, text):
        """Отправляет только текст"""
        try:
            await self.bot.send_message(
                chat_id=self.channel_id,
                text=text[:4096],  # Ограничение Telegram
                disable_web_page_preview=False,
                parse_mode='HTML'
            )
            print("✅ Текстовый пост успешно отправлен")
            return True
        except TelegramError as e:
            print(f"❌ Ошибка Telegram при отправке текста: {e}")
            raise  # Пробрасываем ошибку для обработки в основном методе
        except Exception as e:
            print(f"❌ Общая ошибка при отправке текста: {e}")
            return False
    
    async def _send_with_images(self, text, images):
        """Отправляет пост с изображениями"""
        try:
            print(f"📤 Отправка в Telegram: {len(images)} изображений")
            
            # Проверяем существование файлов
            for i, image_path in enumerate(images):
                if not os.path.exists(image_path):
                    print(f"❌ Файл не существует: {image_path}")
                    return False
            
            # Если одно изображение - отправляем с подписью
            if len(images) == 1:
                print(f"📷 Отправка одного изображения: {images[0]}")
                with open(images[0], 'rb') as photo:
                    await self.bot.send_photo(
                        chat_id=self.channel_id,
                        photo=photo,
                        caption=text[:1024],  # Ограничение для подписи
                        disable_notification=False,
                        parse_mode='HTML'
                    )
            # Если несколько изображений - отправляем альбом
            else:
                print(f"🖼️ Отправка альбома из {len(images)} изображений")
                media_group = []
                for i, image_path in enumerate(images):
                    with open(image_path, 'rb') as photo:
                        if i == 0:
                            media_group.append(
                                InputMediaPhoto(
                                    media=photo,
                                    caption=text[:1024],  # Подпись только к первому
                                    parse_mode='HTML'
                                )
                            )
                        else:
                            media_group.append(InputMediaPhoto(media=photo))
                
                await self.bot.send_media_group(
                    chat_id=self.channel_id,
                    media=media_group
                )
            print("✅ Пост с изображениями успешно отправлен")
            return True
            
        except TelegramError as e:
            print(f"❌ Ошибка Telegram при отправке изображений: {e}")
            raise  # Пробрасываем ошибку для обработки в основном методе
        except Exception as e:
            print(f"❌ Общая ошибка при отправке изображений: {e}")
            return False
    
    async def _save_debug_post(self, post_data):
        """Сохраняет пост в файл для отладки"""
        try:
            with open(Config.DEBUG_OUTPUT_FILE, 'a', encoding='utf-8') as f:
                f.write(f"\n{'='*50}\n")
                f.write(f"ID: {post_data['id']}\n")
                f.write(f"Text: {post_data['text']}\n")
                f.write(f"Images: {post_data['images']}\n")
                f.write(f"URL: {post_data.get('url', 'N/A')}\n")
                f.write(f"Likes: {post_data.get('like_count', 'N/A')}\n")
                f.write(f"Replies: {post_data.get('reply_count', 'N/A')}\n")
                f.write(f"{'='*50}\n")
            print(f"Пост сохранен в файл для отладки: {Config.DEBUG_OUTPUT_FILE}")
        except Exception as e:
            print(f"Ошибка при сохранении отладочного файла: {e}")