# GULMS Notice Monitor 📢

Simple Python bot to monitor Galgotias University LMS for new notices and send via Telegram.

## Features ✨

- 🔄 Auto-checks for new notices every hour
- � Sends notices to all users who started the bot
- 🎯 Keyboard buttons for easy interaction
- � View last 5 notices anytime
- 📎 Includes file download links
- 💾 Stores everything in one simple JSON file

## Quick Setup 🚀

### 1. Install Dependencies

```powershell
pip install -r requirements.txt
```

### 2. Create Telegram Bot

1. Open Telegram, search `@BotFather`
2. Send `/newbot` and follow instructions
3. Copy the bot token

### 3. Configure

Edit `.env` file:

```env
TELEGRAM_BOT_TOKEN=your_token_here
CHECK_INTERVAL_HOURS=1
```

### 4. Run

```powershell
python gulms_monitor.py
```

### 5. Start Bot on Telegram

Find your bot and send `/start`

## Bot Buttons 🎮

- **📊 Status** - Shows number of users and saved notices
- **🔍 Check Now** - Manually check for new notices
- **📋 Last 5 Notices** - View the 5 most recent notices with links

## How It Works 🔧

1. Checks GULMS forum every hour
2. Finds new notices
3. Sends them to all registered users
4. Saves last 10 notices in `data.json`

## Files 📁

```
gulms/
├── gulms_monitor.py    # Main script (200 lines)
├── requirements.txt    # Dependencies
├── .env               # Config
└── data.json          # Users + notices (auto-created)
```

## data.json Structure

```json
{
  "users": [123456789, 987654321],
  "notices": [
    {
      "id": "12345",
      "title": "Notice Title",
      "url": "https://...",
      "attachments": [
        {"name": "file.pdf", "url": "https://..."}
      ],
      "timestamp": "2025-10-27T14:30:00"
    }
  ]
}
```

## Configuration ⚙️

| Variable | Description | Default |
|----------|-------------|---------|
| `TELEGRAM_BOT_TOKEN` | Bot token from @BotFather | Required |
| `CHECK_INTERVAL_HOURS` | Hours between checks | 1 |

---

**Made for Galgotias University students** 🎓
