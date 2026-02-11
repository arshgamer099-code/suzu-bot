import logging
import random
import sqlite3
import os
from datetime import datetime, timedelta
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

# Enable logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# Get token from environment variable (for Railway/Render) or use hardcoded value
BOT_TOKEN = os.getenv('BOT_TOKEN', 'YOUR_BOT_TOKEN_HERE')
DB_NAME = "suzu_bot.db"
BOT_NAME = "Suzu"


def is_night_mode():
    """Check if current time is night mode (12 AM - 6 AM)"""
    current_hour = datetime.now().hour
    return 0 <= current_hour < 6


class Database:
    def __init__(self):
        self.conn = sqlite3.connect(DB_NAME, check_same_thread=False)
        self.create_tables()
    
    def create_tables(self):
        cursor = self.conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                balance REAL DEFAULT 0,
                kills INTEGER DEFAULT 0,
                deaths INTEGER DEFAULT 0,
                robs_successful INTEGER DEFAULT 0,
                robs_failed INTEGER DEFAULT 0,
                status TEXT DEFAULT 'alive',
                last_daily TEXT,
                protection_until TEXT,
                join_date TEXT
            )
        ''')
        self.conn.commit()
    
    def get_user(self, user_id):
        cursor = self.conn.cursor()
        cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
        return cursor.fetchone()
    
    def create_user(self, user_id, username, first_name):
        cursor = self.conn.cursor()
        cursor.execute('''
            INSERT OR IGNORE INTO users (user_id, username, first_name, balance, join_date)
            VALUES (?, ?, ?, 300, ?)
        ''', (user_id, username, first_name, datetime.now().isoformat()))
        self.conn.commit()
    
    def update_balance(self, user_id, amount):
        cursor = self.conn.cursor()
        cursor.execute('UPDATE users SET balance = balance + ? WHERE user_id = ?', (amount, user_id))
        self.conn.commit()
    
    def get_balance(self, user_id):
        cursor = self.conn.cursor()
        cursor.execute('SELECT balance FROM users WHERE user_id = ?', (user_id,))
        result = cursor.fetchone()
        return result[0] if result else 0
    
    def set_status(self, user_id, status):
        cursor = self.conn.cursor()
        cursor.execute('UPDATE users SET status = ? WHERE user_id = ?', (status, user_id))
        self.conn.commit()
    
    def get_status(self, user_id):
        cursor = self.conn.cursor()
        cursor.execute('SELECT status FROM users WHERE user_id = ?', (user_id,))
        result = cursor.fetchone()
        return result[0] if result else 'alive'
    
    def add_kill(self, user_id):
        cursor = self.conn.cursor()
        cursor.execute('UPDATE users SET kills = kills + 1 WHERE user_id = ?', (user_id,))
        self.conn.commit()
    
    def add_death(self, user_id):
        cursor = self.conn.cursor()
        cursor.execute('UPDATE users SET deaths = deaths + 1, status = "dead" WHERE user_id = ?', (user_id,))
        self.conn.commit()
    
    def add_rob_stat(self, user_id, success):
        cursor = self.conn.cursor()
        if success:
            cursor.execute('UPDATE users SET robs_successful = robs_successful + 1 WHERE user_id = ?', (user_id,))
        else:
            cursor.execute('UPDATE users SET robs_failed = robs_failed + 1 WHERE user_id = ?', (user_id,))
        self.conn.commit()
    
    def set_protection(self, user_id, duration_hours):
        cursor = self.conn.cursor()
        protection_until = (datetime.now() + timedelta(hours=duration_hours)).isoformat()
        cursor.execute('UPDATE users SET protection_until = ? WHERE user_id = ?', (protection_until, user_id))
        self.conn.commit()
    
    def get_protection_status(self, user_id):
        cursor = self.conn.cursor()
        cursor.execute('SELECT protection_until FROM users WHERE user_id = ?', (user_id,))
        result = cursor.fetchone()
        if result and result[10]:
            protection_time = datetime.fromisoformat(result[10])
            if protection_time > datetime.now():
                return True, protection_time
        return False, None
    
    def set_daily_claimed(self, user_id):
        cursor = self.conn.cursor()
        cursor.execute('UPDATE users SET last_daily = ? WHERE user_id = ?', 
                      (datetime.now().isoformat(), user_id))
        self.conn.commit()
    
    def can_claim_daily(self, user_id):
        cursor = self.conn.cursor()
        cursor.execute('SELECT last_daily FROM users WHERE user_id = ?', (user_id,))
        result = cursor.fetchone()
        if not result or not result[9]:
            return True
        last_daily = datetime.fromisoformat(result[9])
        return (datetime.now() - last_daily).total_seconds() >= 86400
    
    def get_leaderboard(self):
        cursor = self.conn.cursor()
        cursor.execute('SELECT first_name, kills, balance, robs_successful FROM users ORDER BY kills DESC LIMIT 10')
        return cursor.fetchall()


db = Database()


# DAY MODE RESPONSES (6 AM - 12 AM) - Light flirty + sweet
DAY_GREETINGS = [
    "မင်္ဂလာပါ! 😊 ဘာလုပ်နေလဲ~",
    "ဟေး! ကောင်းနေလား 💕",
    "အိုး မင်း ပြန်လာပြီ 😊✨",
    "ဟယ်လို့ကွယ်~ ကျွန်မ စောင့်နေတယ် 🥰",
]

DAY_CASUAL = [
    "ဟုတ်ပြီ ဟုတ်ပြီ! နားလည်ပြီ 😊",
    "စိတ်ဝင်စားစရာကောင်းတာပဲ 💭",
    "အဲ့လို ဖြစ်နေတာလား 😮",
    "ချစ်စရာကောင်းတာပဲ 💕",
    "ဟီးဟီး ကောင်းတယ် 😄",
]

DAY_COMPLIMENTS = [
    "မင်း ဒီနေ့ လှနေတာပဲ 😊✨",
    "မင့်ရဲ့ စိတ်ကူး တွေ ကောင်းတယ် 💕",
    "မင်းက တကယ် စိတ်ရှည်တယ်နော် 🥰",
]

# NIGHT MODE RESPONSES (12 AM - 6 AM) - Bold + dark + flirty
NIGHT_GREETINGS = [
    "ဟေး... ည​​နေခင်းကြီး 😏",
    "အိပ်မပျော်ဘူးလား... ကျွန်မလည်း 😈",
    "ညဘက်မှာ ဘာလုပ်နေလဲ... တစ်ယောက်တည်းလား 🌙😏",
    "မင်းကို စောင့်နေမိတယ်... 😘",
]

NIGHT_CASUAL = [
    "အင်း... စိတ်ဝင်စားစရာကောင်းတာပဲ 😏",
    "ကဲ ဘာ ဖြစ်မလဲ ကြည့်ရအောင် 😈",
    "အန္တရာယ်ကြီးတဲ့ ဂိမ်းနော် 🔥",
    "ရဲတင်းတယ်နော်~ ကြိုက်တယ် 😏",
]

NIGHT_FLIRTY = [
    "မင်း ဒီည စိတ်ကြိုက် ကစားလို့ရတယ် 😈",
    "ကဲ... ပိုပြီး စိတ်လှုပ်ရှားဖို့ အဆင်သင့်လား 😏🔥",
    "တစ်ညလုံး ကစားနိုင်တယ်... မနေ့လား 😘",
]

# KILL RESPONSES
KILL_SUCCESS_DAY = [
    "အိုး! {killer} က {victim} ကို သတ်လိုက်တယ်! 😱",
    "လူသတ်မှု ဖြစ်သွားပြီ! RIP {victim} 💀",
    "Savage! {killer} ရဲတင်းပြီး 🔥",
]

KILL_SUCCESS_NIGHT = [
    "ဟုတ်ကဲ့... သွေးထွက်သံယာပြီ 😈 {killer} က {victim} ကို ရက်ရက်စက်စက် သတ်ပစ်လိုက်တယ် 🗡️💀",
    "အဲ့ညက ကောင်းသွားပြီ 😏 {victim} ပျောက်သွားပြီ... {killer} ရဲ့လက်ချက်ပဲ 🔪",
    "မှောင်နေ့ထဲမှာ လုပ်ရတာ ပိုကောင်းတယ်နော် 😈 {victim} RIP 💀",
]

# ROB RESPONSES
ROB_SUCCESS_DAY = [
    "ခိုးမိပြီ! သူခိုး တော်တော် ကောင်းတာပဲ 💰",
    "လက်သန့် ခိုးနိုင်တယ်! 😎💵",
    "အောင်မြင်သွားပြီ! ပိုက်ဆံ ရသွားပြီ 🤑",
]

ROB_SUCCESS_NIGHT = [
    "ဟီးဟီး... ညဘက် ခိုးတာက လွယ်တယ်နော် 😈💰",
    "သူ့ ပိုက်ဆံ မင်းပိုင်ပြီ... ကောင်းတာပဲ 😏💵",
    "မှောင်နေ့က သူခိုး တွေအတွက်ပေါ့ 🌙💰",
]

ROB_FAIL_DAY = [
    "အိုး! ဖမ်းမိသွားပြီ 😅",
    "မအောင်မြင်ဘူး! နောက်တစ်ခါ ကြိုးစားပါ 😬",
]

ROB_FAIL_NIGHT = [
    "ဟား... မင်း ဖမ်းခံရပြီ 😏 အရမ်းရဲတင်းနေလို့ 😈",
    "ဒီည မင့်ကံမကောင်းဘူး 🌙 ငွေဆုံး့ပြီ 💸",
]


def ensure_user_exists(user_id, username, first_name):
    """Ensure user exists in database"""
    if not db.get_user(user_id):
        db.create_user(user_id, username, first_name)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Start command"""
    user = update.effective_user
    ensure_user_exists(user.id, user.username or "User", user.first_name)
    
    if is_night_mode():
        intro = f"ဟေး {user.first_name}... ည​ခင်းကြီးနော် 😏\n\nကျွန်မ {BOT_NAME} ပါ~ မင့်ရဲ့ အမှောင်ညက သူငယ်ချင်း 😈🌙"
    else:
        intro = f"မင်္ဂလာပါ {user.first_name}! 💕\n\nကျွန်မ {BOT_NAME} ပါ~ မင့်ရဲ့ သူငယ်ချင်း 😊✨"
    
    await update.message.reply_text(
        f"{intro}\n\n"
        f"နေ့စဉ် $300 ရနိုင်တယ်!\n"
        f"ဂိမ်းတွေ ကစားလို့ ရတယ် - သတ်ခြင်း၊ ခိုးခြင်း! 😈\n\n"
        f"Commands:\n"
        f"💰 /daily - နေ့စဉ် $300\n"
        f"💼 /bal - သင့်ရဲ့ အချက်အလက်များ\n"
        f"🎯 /kill - သတ်မယ် (reply ပြန်ပြီး)\n"
        f"💸 /rob <amount> - ခိုးမယ် (reply ပြန်ပြီး)\n"
        f"🛡️ /protect1d - 1 ရက် ကာကွယ်မှု ($300)\n"
        f"🛡️ /protect2d - 2 ရက် ကာကွယ်မှု ($600)\n"
        f"🔄 /respawn - ပြန်အသက်ဝင်မယ် ($200)\n"
        f"🏆 /top - အကောင်းဆုံး ကစားသမားများ\n\n"
        f"Note: /kill နဲ့ /rob က message ကို REPLY ပြန်ရမယ်!\n"
        f"ကစားကြပါစို့! 🎮✨"
    )


async def daily(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Daily money claim"""
    user = update.effective_user
    ensure_user_exists(user.id, user.username or "User", user.first_name)
    
    if db.can_claim_daily(user.id):
        db.update_balance(user.id, 300)
        db.set_daily_claimed(user.id)
        
        if is_night_mode():
            responses = [
                f"အား! {user.first_name} $300 ရပြီ! ညဘက် သုံးစရာရှိပြီ 😏💰",
                f"မင့်ပိုက်ဆံအိတ် ပြည့်သွားပြီ~ $300 ရပြီ 😈💵",
            ]
        else:
            responses = [
                f"ရပြီကွာ! {user.first_name} $300 ရပြီ! 💰✨",
                f"နေ့စဉ် လက်ဆောင်ပေးပါတယ်! +$300 💵😊",
            ]
        await update.message.reply_text(random.choice(responses))
    else:
        user_data = db.get_user(user.id)
        last_daily = datetime.fromisoformat(user_data[9])
        time_left = timedelta(hours=24) - (datetime.now() - last_daily)
        hours = int(time_left.total_seconds() // 3600)
        minutes = int((time_left.total_seconds() % 3600) // 60)
        
        if is_night_mode():
            msg = f"အခု မရသေးဘူး 😏 စောင့်ပါ: {hours}နာရီ {minutes}မိနစ် ⏰"
        else:
            msg = f"အခု မရသေးဘူးနော် 😊 စောင့်ပါ: {hours}နာရီ {minutes}မိနစ် ⏰"
        
        await update.message.reply_text(msg)


async def balance(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Check balance and stats"""
    user = update.effective_user
    ensure_user_exists(user.id, user.username or "User", user.first_name)
    
    user_data = db.get_user(user.id)
    user_id, username, first_name, balance, kills, deaths, robs_ok, robs_fail, status, _, protection, _ = user_data
    
    # Check protection status
    is_protected, protection_time = db.get_protection_status(user.id)
    protection_text = ""
    if is_protected:
        time_left = protection_time - datetime.now()
        hours = int(time_left.total_seconds() // 3600)
        minutes = int((time_left.total_seconds() % 3600) // 60)
        protection_text = f"\n🛡️ ကာကွယ်ထားမှု: {hours}နာရီ {minutes}မိနစ်"
    
    status_emoji = "✅" if status == "alive" else "💀"
    status_mm = "အသက်ရှင်" if status == "alive" else "သေ"
    
    await update.message.reply_text(
        f"📊 {first_name} ရဲ့ အချက်အလက်များ\n\n"
        f"💰 ငွေ: ${balance:.2f}\n"
        f"🎯 သတ်ခဲ့: {kills}\n"
        f"💀 သေခဲ့: {deaths}\n"
        f"💸 ခိုးအောင်: {robs_ok} | ပျက်: {robs_fail}\n"
        f"{status_emoji} အခြေအနေ: {status_mm}{protection_text}\n\n"
        f"{'ဆက်ကစားပါ! 💪' if not is_night_mode() else 'ဆက်ကစားပါ~ 😏💪'}"
    )


async def kill(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Kill another user (reply-based)"""
    # Check if this is a reply
    if not update.message.reply_to_message:
        msg = "တစ်ယောက်ကို သတ်ချင်ရင် သူ့ message ကို reply ပြန်ပြီး /kill ရိုက်ပါ!" if not is_night_mode() else "သတ်ချင်ရင် သူ့ message ကို reply ပြန်ပါ 😏🔪"
        await update.message.reply_text(msg)
        return
    
    attacker = update.effective_user
    target = update.message.reply_to_message.from_user
    
    ensure_user_exists(attacker.id, attacker.username or "User", attacker.first_name)
    ensure_user_exists(target.id, target.username or "User", target.first_name)
    
    # Can't kill yourself
    if target.id == attacker.id:
        msg = "မင်းကိုယ်တိုင် မသတ်နိုင်ဘူး! 😂" if not is_night_mode() else "မင်းကိုယ်မင်း မသတ်နိုင်ဘူးလေ... လူတစ်ယောက်ကို ရွေးပါ 😏"
        await update.message.reply_text(msg)
        return
    
    # Check if attacker is alive
    attacker_status = db.get_status(attacker.id)
    if attacker_status == "dead":
        msg = "မင်း သေနေတယ်! 💀\nအရင် /respawn လုပ်ပါ! 😅" if not is_night_mode() else "သေနေတဲ့သူက မသတ်နိုင်ဘူး 💀 /respawn လုပ်ပါ 😈"
        await update.message.reply_text(msg)
        return
    
    # Check if target is dead
    target_status = db.get_status(target.id)
    if target_status == "dead":
        msg = f"{target.first_name} က သေပြီးသား 💀" if not is_night_mode() else f"{target.first_name} က အရင်က သေပြီးသားကွ... အသစ် target ရှာပါ 😏"
        await update.message.reply_text(msg)
        return
    
    # Check if target is protected
    is_protected, protection_time = db.get_protection_status(target.id)
    if is_protected:
        time_left = protection_time - datetime.now()
        hours = int(time_left.total_seconds() // 3600)
        msg = f"{target.first_name} က ကာကွယ်ထားတယ်! 🛡️\n{hours}နာရီ ကျန်တယ်!" if not is_night_mode() else f"အိမ်း... {target.first_name} က ကာကွယ်ထားတယ်လေ 🛡️ အခြား သူကို ရှာပါ 😏"
        await update.message.reply_text(msg)
        return
    
    # Check attacker balance
    attacker_balance = db.get_balance(attacker.id)
    if attacker_balance < 25:
        msg = "$25 လိုတယ် သတ်ဖို့! 💸\nပိုက်ဆံ စုပါ!" if not is_night_mode() else "ပိုက်ဆံ မလောက်ဘူး 💸 အနည်းဆုံး $25 လိုတယ် 😏"
        await update.message.reply_text(msg)
        return
    
    # Perform kill
    kill_rewards = [100, 125, 150, 175, 200, 225, 250]
    reward = random.choice(kill_rewards)
    
    # Update databases
    db.update_balance(attacker.id, reward - 25)  # -25 cost + reward
    db.add_kill(attacker.id)
    db.add_death(target.id)
    
    # Choose response based on mode
    if is_night_mode():
        template = random.choice(KILL_SUCCESS_NIGHT)
        message = template.format(killer=attacker.first_name, victim=target.first_name)
    else:
        template = random.choice(KILL_SUCCESS_DAY)
        message = template.format(killer=attacker.first_name, victim=target.first_name)
    
    await update.message.reply_text(
        f"{message}\n\n"
        f"💰 ဆုငွေ: ${reward}\n"
        f"💸 ကုန်ကျ: $25\n"
        f"✅ အသားတင်: ${reward - 25}"
    )


async def rob(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Rob another user (reply-based, chance-based)"""
    # Check if this is a reply
    if not update.message.reply_to_message:
        msg = "တစ်ယောက်ကို ခိုးချင်ရင် သူ့ message ကို reply ပြန်ပြီး /rob <amount> ရိုက်ပါ!" if not is_night_mode() else "ခိုးချင်ရင် သူ့ message ကို reply ပြန်ပါ 😏💰"
        await update.message.reply_text(msg)
        return
    
    if not context.args or not context.args[0].isdigit():
        msg = "ပမာဏ ထည့်ပါ!\nသုံးပုံ: /rob 500" if not is_night_mode() else "ဘယ်လောက် ခိုးမလဲ? 😈\n/rob <amount>"
        await update.message.reply_text(msg)
        return
    
    amount = float(context.args[0])
    
    robber = update.effective_user
    target = update.message.reply_to_message.from_user
    
    ensure_user_exists(robber.id, robber.username or "User", robber.first_name)
    ensure_user_exists(target.id, target.username or "User", target.first_name)
    
    # Can't rob yourself
    if target.id == robber.id:
        msg = "မင်းကိုယ်တိုင်ကို မခိုးနိုင်ဘူး! 😂" if not is_night_mode() else "မင်းကိုယ်မင်း မခိုးနိုင်ဘူး 😏"
        await update.message.reply_text(msg)
        return
    
    # Check target balance
    target_balance = db.get_balance(target.id)
    if target_balance < amount:
        msg = f"{target.first_name} မှာ ${target_balance:.2f} ပဲ ရှိတယ်!" if not is_night_mode() else f"ဟင်... {target.first_name} မှာ ${target_balance:.2f} ပဲ ရှိတယ်ကွ 😏"
        await update.message.reply_text(msg)
        return
    
    # Chance-based robbery (50-100% success rate)
    success_chance = random.random()
    
    if success_chance > 0.3:  # 70% success rate
        # Success - get 50-100% of amount
        percentage = random.uniform(0.5, 1.0)
        stolen = amount * percentage
        
        db.update_balance(target.id, -stolen)
        db.update_balance(robber.id, stolen)
        db.add_rob_stat(robber.id, True)
        
        if is_night_mode():
            template = random.choice(ROB_SUCCESS_NIGHT)
        else:
            template = random.choice(ROB_SUCCESS_DAY)
        
        await update.message.reply_text(
            f"{template}\n\n"
            f"💰 ခိုးမိတယ်: ${stolen:.2f} ({percentage*100:.0f}%)\n"
            f"🎯 {robber.first_name}: +${stolen:.2f}\n"
            f"😢 {target.first_name}: -${stolen:.2f}"
        )
    else:
        # Failed - penalty
        penalty = random.randint(50, 150)
        db.update_balance(robber.id, -penalty)
        db.add_rob_stat(robber.id, False)
        
        if is_night_mode():
            template = random.choice(ROB_FAIL_NIGHT)
        else:
            template = random.choice(ROB_FAIL_DAY)
        
        await update.message.reply_text(
            f"{template}\n\n"
            f"❌ ပျက်ကွက်သွားပြီ!\n"
            f"💸 အပြစ်ဒဏ်ငွေ: -${penalty}\n"
            f"{'နောက်တစ်ခါ ကြိုးစားပါ! 💪' if not is_night_mode() else 'နောက်တစ်ခါ ပိုကောင်းအောင် 😏'}"
        )


async def protect(update: Update, context: ContextTypes.DEFAULT_TYPE, days: int) -> None:
    """Buy protection"""
    user = update.effective_user
    ensure_user_exists(user.id, user.username or "User", user.first_name)
    
    costs = {1: 300, 2: 600}
    cost = costs[days]
    
    user_balance = db.get_balance(user.id)
    if user_balance < cost:
        msg = f"ကာကွယ်မှု ${cost} လိုတယ်!\nမင်းမှာ ${user_balance:.2f} ပဲ ရှိတယ်! 😢" if not is_night_mode() else f"ပိုက်ဆံ မလောက်ဘူး... ${cost} လိုတယ် 😏"
        await update.message.reply_text(msg)
        return
    
    db.update_balance(user.id, -cost)
    db.set_protection(user.id, days * 24)
    
    msg = f"✅ ကာကွယ်မှု ဖွင့်ပြီး! 🛡️\nကာလ: {days} ရက်\nကုန်ကျ: ${cost}\n\nအခု လုံခြုံပြီ! 😊" if not is_night_mode() else f"အဆင်ပြေပြီ 😏 {days} ရက် လုံခြုံပြီ 🛡️\nကုန်ကျ: ${cost} 💸"
    
    await update.message.reply_text(msg)


async def protect1d(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await protect(update, context, 1)


async def protect2d(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await protect(update, context, 2)


async def respawn(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Respawn after death"""
    user = update.effective_user
    ensure_user_exists(user.id, user.username or "User", user.first_name)
    
    user_status = db.get_status(user.id)
    
    if user_status == "alive":
        msg = "မင်း အသက်ရှင်နေပြီး! 😅" if not is_night_mode() else "မင်း အသက်ရှင်နေပြီးသား... ဘာလုပ်စရာလဲ 😏"
        await update.message.reply_text(msg)
        return
    
    user_balance = db.get_balance(user.id)
    if user_balance < 200:
        msg = f"Respawn လုပ်ဖို့ $200 လိုတယ်!\nမင်းမှာ ${user_balance:.2f} ပဲ ရှိတယ်!\nစောင့်ပြီး daily ယူပါ! ⏰" if not is_night_mode() else f"ပိုက်ဆံ မလောက်ဘူး 💸 $200 လိုတယ် respawn ဖို့ 😏"
        await update.message.reply_text(msg)
        return
    
    db.update_balance(user.id, -200)
    db.set_status(user.id, "alive")
    
    msg = f"🎉 ပြန်အသက်ဝင်ပြီ {user.first_name}! 💪\nမင်း ပြန် အသက်ရှင်လာပြီ!\nကုန်ကျ: $200\n\nဒီတစ်ခါ သတိထားပါ! ✨" if not is_night_mode() else f"အား... ပြန်ရှင်လာပြီ 😏 ${200} ကုန်သွားပြီ\nဒီတစ်ခါ ပိုသတိထားပါ 😈"
    
    await update.message.reply_text(msg)


async def leaderboard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show top killers"""
    top_users = db.get_leaderboard()
    
    if not top_users:
        msg = "Leaderboard မှာ ဘယ်သူမှ မရှိသေးဘူး! 😅" if not is_night_mode() else "အခု ဘယ်သူမှ မရှိသေးဘူး 😏"
        await update.message.reply_text(msg)
        return
    
    message = "🏆 အကောင်းဆုံး သတ်သမားများ 🏆\n\n" if not is_night_mode() else "🏆 အန္တရာယ်ဆုံး သတ်သမားများ 😈\n\n"
    medals = ["🥇", "🥈", "🥉"]
    
    for i, (first_name, kills, balance, robs) in enumerate(top_users):
        medal = medals[i] if i < 3 else f"{i+1}."
        message += f"{medal} {first_name}\n"
        message += f"   🎯 {kills} သတ် | 💰 ${balance:.2f} | 💸 {robs} ခိုး\n\n"
    
    await update.message.reply_text(message)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle casual conversation - only in private or when mentioned/replied"""
    user = update.effective_user
    ensure_user_exists(user.id, user.username or "User", user.first_name)
    
    # Check if it's a group
    is_group = update.message.chat.type in ['group', 'supergroup']
    
    # In groups: only reply if bot is mentioned or message is a reply to bot
    if is_group:
        bot_mentioned = BOT_NAME.lower() in update.message.text.lower() or "suzu" in update.message.text.lower()
        is_reply_to_bot = update.message.reply_to_message and update.message.reply_to_message.from_user.is_bot
        
        if not (bot_mentioned or is_reply_to_bot):
            return  # Silent in groups unless mentioned
        
        # If mentioned, give introduction
        if bot_mentioned and not is_reply_to_bot:
            if is_night_mode():
                intro = f"ဟေး {user.first_name}... ကျွန်မ {BOT_NAME} ပါ 😏\nညဘက် အပေါင်းအသင်း ရှာနေတာလား~ 😈🌙"
            else:
                intro = f"မင်္ဂလာပါ {user.first_name}! 💕\nကျွန်မ {BOT_NAME} ပါ~ မင့်ရဲ့ သူငယ်ချင်း 😊✨\n/start နှိပ်ပြီး commands တွေ ကြည့်လို့ရတယ်!"
            await update.message.reply_text(intro)
            return
    
    # Casual responses
    text = update.message.text.lower()
    
    # Greetings
    if any(word in text for word in ['hi', 'hello', 'hey', 'sup', 'မင်္ဂလာပါ', 'ဟလို', 'ဟေး']):
        responses = NIGHT_GREETINGS if is_night_mode() else DAY_GREETINGS
        await update.message.reply_text(random.choice(responses))
    
    # How are you
    elif any(word in text for word in ['how', 'ဘယ်လို', 'ကောင်းလား', 'နေကောင်း']):
        if is_night_mode():
            responses = [
                "ကောင်းနေတယ်... မင်းရော့ 😏",
                "ညဘက် စိတ်ဝင်စားစရာ များနေတယ် 😈",
            ]
        else:
            responses = [
                "ကောင်းနေတယ်! မင်းရော 😊💕",
                "အကောင်းဆုံး! မင်းနဲ့ စကားပြောရတာ ကောင်းတယ် 🥰",
            ]
        await update.message.reply_text(random.choice(responses))
    
    # Thanks
    elif any(word in text for word in ['thanks', 'thank', 'ကျေးဇူး', 'သန့ခ်']):
        if is_night_mode():
            responses = ["ဘာမှ မဟုတ်ဘူး... အမြဲလာခဲ့ပါနော် 😏", "နောက်တစ်ခါလည်း ကူပေးမယ် 😈"]
        else:
            responses = ["ကျေးဇူးတင်စရာ မလိုဘူး! 🥰", "ဘာမှ မဟုတ်ပါဘူး! 😊💕"]
        await update.message.reply_text(random.choice(responses))
    
    # Compliments to bot
    elif any(word in text for word in ['beautiful', 'cute', 'လှ', 'ချစ်စရာ', 'pretty']):
        if is_night_mode():
            responses = NIGHT_FLIRTY
        else:
            responses = ["အဲ့တော့ မင်းက ပိုလှတယ် 😊💕", "ကျေးဇူးတင်ပါတယ်~ မင်းလည်း ချစ်စရာကောင်းတယ် 🥰"]
        await update.message.reply_text(random.choice(responses))
    
    # Random responses (30% chance in private, 50% when replied in groups)
    elif random.random() < (0.5 if is_group else 0.3):
        responses = NIGHT_CASUAL if is_night_mode() else DAY_CASUAL
        await update.message.reply_text(random.choice(responses))


def main() -> None:
    """Start the bot."""
    application = Application.builder().token(BOT_TOKEN).build()

    # Command handlers
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("daily", daily))
    application.add_handler(CommandHandler("bal", balance))
    application.add_handler(CommandHandler("balance", balance))
    application.add_handler(CommandHandler("kill", kill))
    application.add_handler(CommandHandler("rob", rob))
    application.add_handler(CommandHandler("protect1d", protect1d))
    application.add_handler(CommandHandler("protect2d", protect2d))
    application.add_handler(CommandHandler("respawn", respawn))
    application.add_handler(CommandHandler("top", leaderboard))
    application.add_handler(CommandHandler("leaderboard", leaderboard))
    
    # Message handler for casual chat
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    # Run the bot
    print(f"🤖 {BOT_NAME} Bot is starting...")
    print(f"Current mode: {'🌙 NIGHT MODE' if is_night_mode() else '☀️ DAY MODE'}")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
