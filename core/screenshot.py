# core/screenshot.py
import os
import time
import base64
import datetime
import threading
import io
import pyautogui
from core.model_client import post_chat_completions, get_provider_for_model
from PIL import Image

class ScreenshotManager:
    """Manages taking screenshots and extracting text"""
    
    def __init__(self, config):
        self.config = config
        self.interval = config.get('screenshot_interval', 120)  # Default: 2 minutes in seconds
        self.retention_days = config.get('screenshot_retention_days', 7)  # Default: 7 days
        self.queue = []
        self.stop_event = threading.Event()
        self.screenshots_folder = config.get('screenshots_folder', 'screenshots')
        self.total_screenshots = self._count_existing_screenshots()
        self.current_date = datetime.datetime.now().strftime("%Y%m%d")
        self.today_screenshots = self._count_screenshots_for_date(self.current_date)
        
        # Ensure screenshots directory exists
        # os.makedirs(self.screenshots_folder, exist_ok=True)

    def _count_existing_screenshots(self):
        """Count existing screenshot files once at startup."""
        try:
            if not os.path.exists(self.screenshots_folder):
                return 0
            return sum(
                1 for name in os.listdir(self.screenshots_folder)
                if name.startswith("screenshot_") and name.endswith(".png")
            )
        except Exception:
            return 0

    def _count_screenshots_for_date(self, date_str):
        """Count screenshot files for a specific date string (YYYYMMDD)."""
        try:
            if not os.path.exists(self.screenshots_folder):
                return 0
            prefix = f"screenshot_{date_str}_"
            return sum(
                1 for name in os.listdir(self.screenshots_folder)
                if name.startswith(prefix) and name.endswith(".png")
            )
        except Exception:
            return 0

    def _refresh_today_counter_if_needed(self):
        """Refresh today's counter when date changes."""
        now_date = datetime.datetime.now().strftime("%Y%m%d")
        if now_date != self.current_date:
            self.current_date = now_date
            self.today_screenshots = self._count_screenshots_for_date(now_date)
    
    def start(self):
        """Start the screenshot worker thread and cleanup thread"""
        # Start screenshot worker thread
        self.thread = threading.Thread(target=self._screenshot_worker)
        self.thread.daemon = True
        self.thread.start()
        
        # Start cleanup thread for old screenshots
        self.cleanup_thread = threading.Thread(target=self._cleanup_worker)
        self.cleanup_thread.daemon = True
        self.cleanup_thread.start()
        
        print(f"Screenshot manager started (interval: {self.interval}s, retention: {self.retention_days} days)")
        
    def stop(self):
        """Stop the screenshot worker thread"""
        self.stop_event.set()
        if hasattr(self, 'thread') and self.thread.is_alive():
            self.thread.join(timeout=1)
        if hasattr(self, 'cleanup_thread') and self.cleanup_thread.is_alive():
            self.cleanup_thread.join(timeout=1)
    
    def _screenshot_worker(self):
        """Worker thread to take screenshots at regular intervals"""
        next_time = time.time() + self.interval
        
        while not self.stop_event.is_set():
            current_time = time.time()
            if current_time >= next_time:
                self.take_screenshot()
                # Use the potentially updated interval from config
                self.interval = self.config.get('screenshot_interval', 120)
                next_time = current_time + self.interval
            
            # Sleep a bit to avoid using too much CPU
            time.sleep(1)
    
    def _cleanup_worker(self):
        """Worker thread to clean up old screenshots"""
        # Run once a day
        while not self.stop_event.is_set():
            try:
                self.cleanup_old_screenshots()
            except Exception as e:
                print(f"Error during screenshot cleanup: {e}")
            
            # Sleep for 24 hours (with periodic checks for stop event)
            for _ in range(24 * 60):  # Check every minute for 24 hours
                if self.stop_event.is_set():
                    break
                time.sleep(60)
    
    def cleanup_old_screenshots(self):
        """Delete screenshots older than retention_days"""
        self.retention_days = self.config.get('screenshot_retention_days', 7)
        if self.retention_days <= 0:  # Keep indefinitely if set to 0 or negative
            return
            
        try:
            now = datetime.datetime.now()
            cutoff_date = now - datetime.timedelta(days=self.retention_days)
            
            count_removed = 0
            for filename in os.listdir(self.screenshots_folder):
                if filename.startswith("screenshot_") and filename.endswith(".png"):
                    # Extract date from filename (format: screenshot_YYYYMMDD_HHMMSS.png)
                    date_str = filename[len("screenshot_"):len("screenshot_") + 15]  # YYYYMMDD_HHMMSS
                    try:
                        file_date = datetime.datetime.strptime(date_str, "%Y%m%d_%H%M%S")
                        
                        if file_date < cutoff_date:
                            # Delete the file
                            file_path = os.path.join(self.screenshots_folder, filename)
                            os.remove(file_path)
                            count_removed += 1
                    except ValueError:
                        # Skip files with invalid date format
                        continue
            
            if count_removed > 0:
                print(f"Cleaned up {count_removed} screenshots older than {self.retention_days} days")
        except Exception as e:
            print(f"Error cleaning up old screenshots: {e}")
    
    def take_screenshot(self):
        """Take a screenshot and extract text"""
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = os.path.join(self.screenshots_folder, f"screenshot_{timestamp}.png")
        
        try:
            # Take the screenshot
            screenshot = pyautogui.screenshot()
            screenshot.save(filename)
            self._refresh_today_counter_if_needed()
            self.total_screenshots += 1
            self.today_screenshots += 1
            
            # Process the screenshot to extract text
            text_content = self.extract_text_from_image(filename)
            
            if text_content:
                screenshot_data = {
                    "timestamp": timestamp,
                    "text_content": text_content,
                    "image_path": filename
                }
                
                self.queue.append(screenshot_data)
                return screenshot_data
            
            return None
        except Exception as e:
            print(f"Error taking screenshot: {e}")
            return None
    
    def image_to_base64(self, image_path, max_side=None):
        """Convert image to base64 string, optionally resizing if max_side is set."""
        with Image.open(image_path) as img:
            image_format = (img.format or "PNG").upper()
            width, height = img.size

            if max_side and max(width, height) > max_side:
                scale = max_side / float(max(width, height))
                new_size = (int(width * scale), int(height * scale))
                img = img.resize(new_size, Image.Resampling.LANCZOS)
                image_format = "JPEG"

            if image_format == "JPEG" and img.mode not in ("RGB", "L"):
                img = img.convert("RGB")

            buffer = io.BytesIO()
            if image_format == "JPEG":
                img.save(buffer, format="JPEG", quality=90, optimize=True)
                mime_type = "image/jpeg"
            else:
                img.save(buffer, format="PNG", optimize=True)
                mime_type = "image/png"

            encoded = base64.b64encode(buffer.getvalue()).decode('utf-8')
            return encoded, mime_type
    
    def extract_text_from_image(self, image_path):
        """Extract text from image using selected LLM model"""
        try:
            # Get selected model from config
            model = self.config.get('screenshot_model', 'google/gemma-3-27b-it')
            provider = get_provider_for_model(self.config, model)
            provider_name = provider.get("label") or provider.get("id") or "unknown"
            max_side = None
            base64_image, mime_type = self.image_to_base64(image_path, max_side=max_side)

            messages = [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": "Extract all visible text content from this screenshot. Focus on capturing meaningful information, especially knowledge related content. Ignore UI elements, ads, and irrelevant text."
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:{mime_type};base64,{base64_image}"
                            }
                        }
                    ]
                }
            ]

            response = post_chat_completions(self.config, model, messages, timeout=120)
            response_data = response.json()

            if response.status_code == 200:
                choices = response_data.get("choices") or []
                if choices and choices[0].get("message"):
                    return choices[0]["message"].get("content", "")
                print(f"Empty screenshot response via {provider_name}: {response_data}")
                return ""

            print(f"Error extracting text via {provider_name} (status {response.status_code}): {response_data}")

            # Try with fallback models if primary model fails
            return self._try_fallback_models(image_path, model)
                
        except Exception as e:
            print(f"Error extracting text: {e}")
            return ""
    
    def _try_fallback_models(self, image_path, failed_model):
        """Try fallback models if the primary model fails"""
        alternative_models = self.config.get('alternative_models', {}).get('screenshot', [])
        
        for model in alternative_models:
            # Skip the model that already failed
            if model == failed_model:
                continue
                
            try:
                print(f"Trying fallback model for screenshot: {model}")
                provider = get_provider_for_model(self.config, model)
                provider_name = provider.get("label") or provider.get("id") or "unknown"
                max_side = None
                base64_image, mime_type = self.image_to_base64(image_path, max_side=max_side)
                
                messages = [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": "Extract all visible text content from this screenshot. Focus on capturing meaningful information, especially knowledge/working related content. Ignore UI elements, ads, and irrelevant text."
                            },
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:{mime_type};base64,{base64_image}"
                                }
                            }
                        ]
                    }
                ]

                response = post_chat_completions(self.config, model, messages, timeout=120)
                response_data = response.json()
                
                if response.status_code == 200:
                    choices = response_data.get("choices") or []
                    if choices and choices[0].get("message"):
                        return choices[0]["message"].get("content", "")
                    print(f"Fallback screenshot model returned empty response: {response_data}")
                    continue
                print(f"Fallback model failed via {provider_name} (status {response.status_code}): {response_data}")
            except Exception as e:
                print(f"Error with fallback model {model}: {e}")
        
        # If all models fail, return empty string
        return ""
    
    def get_queue(self):
        """Get the current screenshot queue"""
        return self.queue

    def get_total_screenshots(self):
        """Get total screenshots captured (including already processed ones)."""
        return self.total_screenshots

    def get_today_screenshots(self):
        """Get today's screenshots captured."""
        self._refresh_today_counter_if_needed()
        return self.today_screenshots
    
    def clear_queue(self):
        """Clear the screenshot queue"""
        self.queue = []
