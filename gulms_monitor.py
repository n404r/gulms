"""
GULMS Notice Monitor - Simple Version
Monitors GULMS for new notices and sends via Telegram
"""

import requests
import re
import json
import asyncio
import os
import shutil
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes
from telegram.constants import ParseMode

load_dotenv()


class GULMSMonitor:
    def __init__(self):
        self.base_url = "https://gulms.galgotiasuniversity.org"
        self.forum_url = f"{self.base_url}/mod/forum/view.php?id=1&o=1&s=10&p=0"
        self.data_file = Path("data.json")
        self.tmp_folder = Path("tmp")
        self.bot_token = os.getenv('TELEGRAM_BOT_TOKEN')
        self.check_interval = int(os.getenv('CHECK_INTERVAL_HOURS', '1'))
        self.bot = None
        self.session = requests.Session()
        
        # Create tmp folder
        self.tmp_folder.mkdir(exist_ok=True)
    
    def load_data(self):
        """Load data.json with users and notices"""
        if not self.data_file.exists():
            return {'users': [], 'notices': []}
        try:
            with open(self.data_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return {'users': [], 'notices': []}
    
    def save_data(self, data):
        """Save data.json"""
        with open(self.data_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
    
    def add_user(self, chat_id):
        """Add user if not exists"""
        data = self.load_data()
        if chat_id not in data['users']:
            data['users'].append(chat_id)
            self.save_data(data)
            return True
        return False
    
    def get_notices(self):
        """Fetch and parse notices from GULMS"""
        try:
            print("Fetching notices...")
            response = self.session.get(self.forum_url, timeout=30)
            response.raise_for_status()
            html = response.text
            
            # Updated regex to capture discussion block including date
            regex = r'<tr[^>]*data-discussionid="(\d+)"[^>]*>[\s\S]*?href="([^"]*discuss\.php\?d=\d+)"[^>]*title="([^"]*)"[\s\S]*?<time[^>]*>([\s\S]*?)</time>'
            notices = []
            
            for match in re.finditer(regex, html):
                notice_id = match.group(1)
                notice_url = match.group(2)
                if not notice_url.startswith('http'):
                    notice_url = self.base_url + notice_url
                
                title = match.group(3).replace('&amp;', '&').replace('&quot;', '"').strip()
                date = match.group(4).strip()  # Extract date like "26 Oct 2025"
                
                notices.append({
                    'id': notice_id,
                    'url': notice_url,
                    'title': title,
                    'date': date,
                    'timestamp': datetime.now().isoformat()
                })
            
            print(f"Found {len(notices)} notices")
            return notices
            
        except Exception as e:
            print(f"Error: {e}")
            return []
    
    def get_notice_details(self, notice_url):
        """Get detailed info including attachments"""
        try:
            response = self.session.get(notice_url, timeout=30)
            html = response.text
            
            # Extract attachments
            att_regex = r'<a[^>]*href="([^"]*forcedownload=1)"[^>]*>\s*<img[^>]*>\s*([^<]+)</a>'
            attachments = []
            
            for match in re.finditer(att_regex, html):
                file_url = match.group(1)
                if not file_url.startswith('http'):
                    file_url = self.base_url + file_url
                file_name = match.group(2).strip()
                attachments.append({'name': file_name, 'url': file_url})
            
            return attachments
        except:
            return []
    
    def download_attachment(self, attachment, notice_id):
        """Download attachment to tmp folder"""
        try:
            # Create safe filename
            safe_name = re.sub(r'[<>:"/\\|?*]', '_', attachment['name'])
            file_path = self.tmp_folder / f"{notice_id}_{safe_name}"
            
            print(f"  Downloading: {attachment['name']}...")
            response = self.session.get(attachment['url'], timeout=60, stream=True)
            response.raise_for_status()
            
            with open(file_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
            
            print(f"  ✓ Saved to tmp")
            return file_path
        except Exception as e:
            print(f"  ✗ Error downloading: {e}")
            return None
    
    def clear_tmp_folder(self):
        """Delete all files in tmp folder"""
        try:
            for file in self.tmp_folder.glob('*'):
                if file.is_file():
                    file.unlink()
            print("✓ Cleared tmp folder")
        except Exception as e:
            print(f"Error clearing tmp: {e}")
    
    def check_new_notices(self):
        """Check for new notices and return them"""
        current_notices = self.get_notices()
        if not current_notices:
            return []
        
        data = self.load_data()
        saved_notices = data.get('notices', [])
        saved_ids = [n['id'] for n in saved_notices]
        
        # Find new notices
        new_notices = []
        for notice in current_notices:
            if notice['id'] not in saved_ids:
                # Get attachments
                notice['attachments'] = self.get_notice_details(notice['url'])
                new_notices.append(notice)
        
        if new_notices:
            # Clear tmp folder first (delete all old files)
            self.clear_tmp_folder()
            print(f"✓ Cleared all old files from tmp folder")
            
            # Download only new notice files
            for notice in new_notices:
                notice['downloaded_files'] = []
                if notice['attachments']:
                    for att in notice['attachments']:
                        file_path = self.download_attachment(att, notice['id'])
                        if file_path:
                            notice['downloaded_files'].append(str(file_path))
            
            # Add new notices to the beginning and keep only last 20
            all_notices = new_notices + saved_notices
            data['notices'] = all_notices[:20]
            self.save_data(data)
            print(f"Found {len(new_notices)} new notice(s)")
        
        return new_notices
    
    def get_last_notices(self, count=10):
        """Get last N notices from saved data"""
        data = self.load_data()
        return data.get('notices', [])[:count]
    
    def format_notice_message(self, notice, include_files=False):
        """Format notice for Telegram"""
        msg = f"📢 *NEW NOTICE*\n\n*{self._escape(notice['title'])}*\n\n"
        
        # Add description if available
        if notice.get('description'):
            desc = notice['description'][:300]  # Limit to 300 chars for new notices
            msg += f"📝 {self._escape(desc)}\n\n"
        
        msg += f"📅 Date: {self._escape(notice.get('date', 'Unknown'))}\n"
        msg += f"� [View Notice]({notice['url']})"
        
        if notice.get('attachments'):
            if include_files:
                msg += f"\n\n📎 *Attachments:* {len(notice['attachments'])} file\\(s\\)"
            else:
                msg += f"\n\n📎 *Attachments:*"
                for att in notice['attachments']:
                    msg += f"\n• [{self._escape(att['name'])}]({att['url']})"
        
        return msg
    
    def format_last_notices(self, notices):
        """Format last 10 notices"""
        if not notices:
            return "No notices found"
        
        msg = "📋 *Last 10 Notices:*\n\n"
        for i, notice in enumerate(notices, 1):
            msg += f"{i}\\. {self._escape(notice['title'])}\n"
            
            # Files
            if notice.get('attachments'):
                file_links = []
                for att in notice['attachments']:
                    file_links.append(f"[{self._escape(att['name'])}]({att['url']})")
                msg += f"📎 Files: {' \\| '.join(file_links[:3])}"  # Show max 3 files
                if len(notice['attachments']) > 3:
                    msg += f" \\+{len(notice['attachments'])-3} more"
                msg += f" \\| 🔗 [View in Browser]({notice['url']})\n"
            else:
                msg += f"🔗 [View in Browser]({notice['url']})\n"
            
            # Date
            msg += f"📅 {self._escape(notice.get('date', 'Unknown'))}\n\n"
        
        return msg
    
    def _escape(self, text):
        """Escape markdown special chars"""
        chars = ['_', '*', '[', ']', '(', ')', '~', '`', '>', '#', '+', '-', '=', '|', '{', '}', '.', '!']
        for c in chars:
            text = text.replace(c, f'\\{c}')
        return text
    
    async def send_notice_with_description(self, chat_id, notice):
        """Send notice with full description from webpage"""
        try:
            # Fetch full description from notice page
            response = self.session.get(notice['url'], timeout=30)
            html = response.text
            
            # Extract description
            description = ""
            content_regex = r'<div[^>]*id="post-content-\d+"[^>]*class="post-content-container"[^>]*>([\s\S]*?)</div>'
            content_match = re.search(content_regex, html, re.IGNORECASE)
            
            if content_match:
                description = content_match.group(1)
                # Clean HTML but preserve line breaks
                description = re.sub(r'<img[^>]*>', '', description)
                description = re.sub(r'<br\s*/?>', '\n', description)
                description = re.sub(r'<p[^>]*>', '\n', description)
                description = re.sub(r'</p>', '\n', description)
                description = re.sub(r'<[^>]+>', '', description)
                description = description.replace('&amp;', '&').replace('&quot;', '"').replace('&nbsp;', ' ')
                description = re.sub(r'\n\s*\n+', '\n\n', description)
                description = description.strip()
            
            # Build message
            msg = f"📢 *NEW NOTICE*\n\n*{self._escape(notice['title'])}*\n\n"
            msg += f"📅 Date: {self._escape(notice.get('date', 'Unknown'))}\n\n"
            
            if description:
                # Limit to 300 words
                words = description.split()
                if len(words) > 300:
                    description = ' '.join(words[:300]) + '...'
                    truncated = True
                else:
                    truncated = False
                
                desc_escaped = self._escape(description)
                msg += f"📝 *Description:*\n{desc_escaped}\n\n"
                
                if truncated:
                    msg += "_\\(Description truncated to 300 words\\. Click button below to view full notice\\)_\n\n"
            
            # Add attachments info in the same message
            files = notice.get('downloaded_files', [])
            if files:
                msg += f"📎👇 *Attachments:* {len(files)} file\\(s\\)\n\n"
            
            # Add buttons for browser and last 10 notices
            from telegram import InlineKeyboardButton, InlineKeyboardMarkup
            keyboard = [
                [InlineKeyboardButton("🔗 Open in Browser", url=notice['url'])],
                [InlineKeyboardButton("📋 Last 10 Notices", callback_data="last10")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            # Send message with buttons
            await self.bot.send_message(
                chat_id=chat_id,
                text=msg,
                parse_mode=ParseMode.MARKDOWN_V2,
                reply_markup=reply_markup,
                disable_web_page_preview=True
            )
            
            # Send files after the message
            if files:
                for file_path in files:
                    try:
                        file_path = Path(file_path)
                        if file_path.exists() and file_path.stat().st_size < 50 * 1024 * 1024:
                            with open(file_path, 'rb') as f:
                                await self.bot.send_document(
                                    chat_id=chat_id,
                                    document=f,
                                    filename=file_path.name
                                )
                    except Exception as e:
                        print(f"  ✗ Error sending file: {e}")
            
            print(f"✓ Sent to {chat_id}")
        except Exception as e:
            print(f"✗ Error sending notice to {chat_id}: {e}")
    
    async def send_to_users_new_notice(self, notice):
        """Send new notice with full description to all users"""
        data = self.load_data()
        users = data.get('users', [])
        
        for chat_id in users:
            await self.send_notice_with_description(chat_id, notice)
    
    async def monitor_loop(self):
        """Main monitoring loop"""
        print(f"Monitoring started - checking every {self.check_interval} hour(s)")
        print("Press Ctrl+C to stop\n")
        
        while True:
            try:
                print(f"\n[{datetime.now().strftime('%H:%M:%S')}] Checking for new notices...")
                new_notices = self.check_new_notices()
                
                if new_notices:
                    for notice in new_notices:
                        await self.send_to_users_new_notice(notice)
                else:
                    print("No new notices")
                
            except Exception as e:
                print(f"Error in monitor loop: {e}")
            
            await asyncio.sleep(self.check_interval * 3600)


class TelegramBot:
    def __init__(self, monitor):
        self.monitor = monitor
        
        # Create application with custom timeouts and settings
        self.app = Application.builder().token(monitor.bot_token)\
            .connect_timeout(30.0)\
            .read_timeout(30.0)\
            .write_timeout(30.0)\
            .pool_timeout(30.0)\
            .build()
        
        self.monitor.bot = self.app.bot
        
        self.app.add_handler(CommandHandler("start", self.start))
        self.app.add_handler(CallbackQueryHandler(self.button_handler))
    
    def get_keyboard(self):
        """Create inline keyboard"""
        keyboard = [
            [InlineKeyboardButton("📊 Status", callback_data="status")],
            [InlineKeyboardButton("🔍 Check Now", callback_data="check")],
            [InlineKeyboardButton("📋 Last 10 Notices", callback_data="last10")]
        ]
        return InlineKeyboardMarkup(keyboard)
    
    def get_back_keyboard(self):
        """Create keyboard with back button"""
        keyboard = [
            [InlineKeyboardButton("⬅️ Back to Menu", callback_data="back")]
        ]
        return InlineKeyboardMarkup(keyboard)
    
    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /start"""
        chat_id = update.effective_chat.id
        is_new = self.monitor.add_user(chat_id)
        
        msg = (
            "👋 *Welcome to GULMS Notice Monitor\\!*\n\n"
            "I'll notify you about new notices from Galgotias University LMS\\.\n\n"
            "Use the buttons below:"
        )
        
        await update.message.reply_text(
            msg,
            reply_markup=self.get_keyboard(),
            parse_mode=ParseMode.MARKDOWN_V2
        )
        
        print(f"{'New' if is_new else 'Existing'} user: {chat_id}")
    
    async def button_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle button clicks"""
        query = update.callback_query
        await query.answer()
        
        if query.data == "status":
            data = self.monitor.load_data()
            num_users = len(data.get('users', []))
            num_notices = len(data.get('notices', []))
            
            msg = (
                f"✅ *Bot Status*\n\n"
                f"👥 Users: {num_users}\n"
                f"📢 Notices saved: {num_notices}\n"
                f"⏱️ Check interval: {self.monitor.check_interval}h"
            )
            
            await query.edit_message_text(
                msg,
                reply_markup=self.get_back_keyboard(),
                parse_mode=ParseMode.MARKDOWN_V2
            )
        
        elif query.data == "check":
            await query.edit_message_text("🔍 Checking for new notices\\.\\.\\.", parse_mode=ParseMode.MARKDOWN_V2)
            
            new_notices = self.monitor.check_new_notices()
            
            if new_notices:
                for notice in new_notices:
                    # Send notice with full description and browser button
                    await self.monitor.send_notice_with_description(query.message.chat_id, notice)
                
                await query.message.reply_text(
                    f"✅ Found {len(new_notices)} new notice\\(s\\)\\!",
                    reply_markup=self.get_keyboard(),
                    parse_mode=ParseMode.MARKDOWN_V2
                )
            else:
                await query.message.reply_text(
                    "✅ No new notices",
                    reply_markup=self.get_keyboard(),
                    parse_mode=ParseMode.MARKDOWN_V2
                )
        
        elif query.data == "last10":
            notices = self.monitor.get_last_notices(10)
            msg = self.monitor.format_last_notices(notices)
            
            await query.edit_message_text(
                msg,
                reply_markup=self.get_back_keyboard(),
                parse_mode=ParseMode.MARKDOWN_V2,
                disable_web_page_preview=True
            )
        
        elif query.data == "back":
            msg = (
                "👋 *Welcome to GULMS Notice Monitor\\!*\n\n"
                "I'll notify you about new notices from Galgotias University LMS\\.\n\n"
                "Use the buttons below:"
            )
            
            await query.edit_message_text(
                msg,
                reply_markup=self.get_keyboard(),
                parse_mode=ParseMode.MARKDOWN_V2
            )
    
    async def run(self):
        """Start bot and monitor"""
        try:
            print("Initializing bot...")
            await self.app.initialize()
            await self.app.start()
            await self.app.updater.start_polling(
                drop_pending_updates=True,
                allowed_updates=Update.ALL_TYPES
            )
            
            bot_info = await self.app.bot.get_me()
            print(f"✅ Bot started: @{bot_info.username}")
            print(f"✅ Bot is ready to receive messages\n")
            
        except Exception as e:
            print(f"❌ Error starting bot: {e}")
            print("\nPossible solutions:")
            print("1. Check your internet connection")
            print("2. Verify bot token is correct in .env")
            print("3. Try using a VPN if Telegram is blocked")
            print("4. Check if you're behind a firewall")
            raise
        
        try:
            await self.monitor.monitor_loop()
        except KeyboardInterrupt:
            print("\n\n👋 Shutting down gracefully...")
        finally:
            print("Stopping bot...")
            await self.app.updater.stop()
            await self.app.stop()
            await self.app.shutdown()
            print("✓ Bot stopped")


async def main():
    monitor = GULMSMonitor()
    
    if not monitor.bot_token or monitor.bot_token == 'your_bot_token_here':
        print("❌ Error: Set TELEGRAM_BOT_TOKEN in .env file")
        print("\n1. Create bot via @BotFather on Telegram")
        print("2. Copy token and add to .env")
        return
    
    print("="*60)
    print("GULMS Notice Monitor")
    print("="*60)
    print(f"Bot Token: {monitor.bot_token[:10]}...{monitor.bot_token[-10:]}")
    print(f"Check Interval: {monitor.check_interval} hour(s)")
    print("="*60)
    
    try:
        bot = TelegramBot(monitor)
        await bot.run()
    except KeyboardInterrupt:
        print("\n\n👋 Stopped by user")
    except Exception as e:
        print(f"\n❌ Fatal error: {e}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n✓ Exited cleanly")
