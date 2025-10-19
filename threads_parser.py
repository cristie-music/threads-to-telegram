import json
import os
import hashlib
import asyncio
from typing import Dict, List
from urllib.parse import urljoin, urlparse

import jmespath
from nested_lookup import nested_lookup
from playwright.async_api import async_playwright
from parsel import Selector

from config import Config

class ThreadsParser:
    def __init__(self):
        self.processed_posts = self._load_processed_posts()
        
    def _load_processed_posts(self):
        """Загружает список обработанных постов"""
        if os.path.exists(Config.PROCESSED_POSTS_FILE):
            with open(Config.PROCESSED_POSTS_FILE, 'r', encoding='utf-8') as f:
                return set(json.load(f))
        return set()
    
    def _save_processed_posts(self):
        """Сохраняет список обработанных постов"""
        os.makedirs(Config.DATA_DIR, exist_ok=True)
        with open(Config.PROCESSED_POSTS_FILE, 'w', encoding='utf-8') as f:
            json.dump(list(self.processed_posts), f, ensure_ascii=False, indent=2)

    async def _download_image(self, image_url, post_id):
        """Скачивает изображение и возвращает локальный путь"""
        if not Config.DOWNLOAD_IMAGES:
            return image_url
            
        try:
            os.makedirs(Config.IMAGES_DIR, exist_ok=True)
            
            # Получаем расширение файла из URL
            parsed_url = urlparse(image_url)
            extension = os.path.splitext(parsed_url.path)[1] or '.jpg'
            
            # Создаем имя файла на основе хеша URL
            filename = f"{post_id}_{hashlib.md5(image_url.encode()).hexdigest()}{extension}"
            filepath = os.path.join(Config.IMAGES_DIR, filename)
            
            # Если файл уже существует, возвращаем его
            if os.path.exists(filepath):
                return filepath
                
            # Скачиваем изображение с использованием aiohttp вместо Playwright
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.get(image_url) as response:
                    if response.status == 200:
                        image_data = await response.read()
                        with open(filepath, 'wb') as f:
                            f.write(image_data)
                        print(f"✅ Изображение сохранено: {filepath}")
                        return filepath
                    else:
                        print(f"❌ Ошибка загрузки изображения: {response.status}")
                        return image_url
                        
        except Exception as e:
            print(f"❌ Ошибка при загрузке изображения {image_url}: {e}")
            return image_url

    def _parse_thread(self, data: Dict) -> Dict:
        try:
            result = jmespath.search(
                """{
                text: post.caption.text,
                published_on: post.taken_at,
                id: post.id,
                pk: post.pk,
                code: post.code,
                username: post.user.username,
                user_pic: post.user.profile_pic_url,
                user_verified: post.user.is_verified,
                user_pk: post.user.pk,
                user_id: post.user.id,
                has_audio: post.has_audio,
                reply_count: view_replies_cta_string,
                like_count: post.like_count,
                images: (post.carousel_media[].image_versions2.candidates[0].url) || (post.image_versions2.candidates[0].url && [post.image_versions2.candidates[0].url]) || [],
                image_count: post.carousel_media_count,
                videos: post.video_versions[].url
            }""",
                data,
            )
            
            if not result:
                print("❌ JMESPath вернул пустой результат")
                return None
                
            # Отладочная информация - БЕЗОПАСНАЯ проверка
            images_count = len(result.get('images', [])) if result.get('images') is not None else 0
            print(f"📊 Парсинг поста: ID={result.get('id')}, Изображений: {images_count}")
                
            result["videos"] = list(set(result["videos"] or []))
            
            if result.get("reply_count") and not isinstance(result["reply_count"], int):
                try:
                    result["reply_count"] = int(result["reply_count"].split(" ")[0])
                except (ValueError, AttributeError):
                    result["reply_count"] = 0
            
            result["url"] = f"https://www.threads.net/@{result['username']}/post/{result['code']}"
            
            return result
            
        except Exception as e:
            print(f"❌ Ошибка при парсинге треда: {e}")
            import traceback
            traceback.print_exc()
            return None

    def _parse_profile(self, data: Dict) -> Dict:
        """Парсинг данных профиля"""
        try:
            result = jmespath.search(
                """{
                is_private: text_post_app_is_private,
                is_verified: is_verified,
                profile_pic: hd_profile_pic_versions[-1].url,
                username: username,
                full_name: full_name,
                bio: biography,
                bio_links: bio_links[].url,
                followers: follower_count
            }""",
                data,
            )
            
            if result:
                result["url"] = f"https://www.threads.net/@{result['username']}"
            
            return result
            
        except Exception as e:
            print(f"Ошибка при парсинге профиля: {e}")
            return None

    async def scrape_profile(self, url: str = None) -> dict:
        """Скачивает профиль и посты из Threads"""
        if url is None:
            url = Config.THREADS_PROFILE_URL
            
        async with async_playwright() as pw:
            # Запускаем браузер
            browser = await pw.chromium.launch()
            context = await browser.new_context(viewport={"width": 1920, "height": 1080})
            page = await context.new_page()

            try:
                # Переходим по URL и ждем загрузки
                await page.goto(url)
                await page.wait_for_selector("[data-pressable-container=true]", timeout=30000)

                # Парсим HTML
                content = await page.content()
                selector = Selector(content)
                hidden_datasets = selector.css('script[type="application/json"][data-sjs]::text').getall()

                parsed = {
                    "user": {},
                    "threads": [],
                }

                for hidden_dataset in hidden_datasets:
                    # Пропускаем наборы данных, которые явно не содержат данные Threads
                    if '"ScheduledServerJS"' not in hidden_dataset:
                        continue
                        
                    is_profile = 'follower_count' in hidden_dataset
                    is_threads = 'thread_items' in hidden_dataset
                    
                    if not is_profile and not is_threads:
                        continue

                    try:
                        data = json.loads(hidden_dataset)
                        
                        if is_profile:
                            user_data = nested_lookup('user', data)
                            if user_data:
                                parsed['user'] = self._parse_profile(user_data[0]) or {}
                                
                        if is_threads:
                            thread_items = nested_lookup('thread_items', data)
                            threads = []
                            for thread in thread_items:
                                for t in thread:
                                    parsed_thread = self._parse_thread(t)
                                    if parsed_thread:
                                        threads.append(parsed_thread)
                            parsed['threads'].extend(threads)
                            
                    except json.JSONDecodeError as e:
                        print(f"Ошибка декодирования JSON: {e}")
                        continue

                return parsed
                
            except Exception as e:
                print(f"Ошибка при скрапинге профиля: {e}")
                return {"user": {}, "threads": []}
                
            finally:
                await browser.close()

    async def get_new_posts(self, url: str = None) -> List[Dict]:
        data = await self.scrape_profile(url)
        posts = []
        
        # Собираем все новые посты
        for thread in data.get('threads', []):
            post_id = thread.get('id')
            
            if not post_id:
                continue
                
            # Пропускаем игнорируемые посты
            if post_id in Config.IGNORE_POST_IDS:
                print(f"⏭️ Пропускаем игнорируемый пост: {post_id}")
                continue
                
            if post_id in self.processed_posts:
                continue
            
            text_content = thread.get('text', '')
            
            # Улучшенная обработка изображений
            images = thread.get('images', [])
            if images is None:
                images = []
            
            # Отладочная информация об изображениях
            print(f"🖼️ Пост {post_id}: найдено {len(images)} изображений")
            
            local_images = []
            for img_url in images:
                # Добавляем проверку на валидность URL
                if img_url and isinstance(img_url, str) and img_url.startswith('http'):
                    print(f"📥 Скачиваем изображение: {img_url}")
                    local_path = await self._download_image(img_url, post_id)
                    if local_path and os.path.exists(local_path):
                        local_images.append(local_path)
                        print(f"✅ Изображение готово: {local_path}")
                    else:
                        print(f"❌ Не удалось скачать изображение: {img_url}")
            
            post_data = {
                'id': post_id,
                'text': text_content,
                'images': local_images,
                'url': thread.get('url'),
                'published_on': thread.get('published_on'),
                'like_count': thread.get('like_count'),
                'reply_count': thread.get('reply_count')
            }
            posts.append(post_data)
        
        # Сортируем посты по дате публикации (от старых к новым)
        posts.sort(key=lambda x: x.get('published_on', 0))
        
        return posts

    def mark_as_processed(self, post_id):
        """Помечает пост как обработанный"""
        self.processed_posts.add(post_id)
        self._save_processed_posts()