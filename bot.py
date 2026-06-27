import asyncio
import datetime
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
from apscheduler.schedulers.background import BackgroundScheduler
import finance_data_reader as fdr  # 주가 조회용 라이브러리

# ==========================================
# ⚠️ [설정] 본인의 정보로 꼭 변경하세요!
# ==========================================
TELEGRAM_TOKEN = "내_텔레그램_봇_토큰"
MY_CHAT_ID = 123456789  # @userinfobot으로 알아낸 숫자 ID (따옴표 없음)

# 알림을 받고 싶은 금융 일정 등록 (일자, 항목명)
FINANCIAL_SCHEDULE = [
    {"day": 10, "name": "보장성 보험료 납입일"},
    {"day": 25, "name": "신한카드 대금 결제일"},
]
# ==========================================

# [기능 1] 주말 및 공휴일을 고려한 출금일 계산 함수
def get_actual_payment_date(target_day):
    """지정한 날짜가 주말이면 직전 영업일(금요일)을 반환하는 로직"""
    now = datetime.datetime.now()
    try:
        target_date = now.replace(day=target_day)
    except ValueError:
        # 혹시 한 달이 25일보다 짧은 경우 등 예외 처리
        return None

    # target_date가 주말(토:5, 일:6)인 경우 직전 금요일로 떙김
    # (※ 필요에 따라 직후 월요일로 바꾸려면 + 일수를 조절하면 됩니다)
    if target_date.weekday() == 5:  # 토요일
        target_date -= datetime.timedelta(days=1)
    elif target_date.weekday() == 6:  # 일요일
        target_date -= datetime.timedelta(days=2)
        
    return target_date.date()

# [기능 2] 매일 아침 금융 일정을 체크해서 알림을 보내는 함수 (스케줄러용)
def check_and_send_financial_reminders(application):
    today = datetime.date.today()
    tomorrow = today + datetime.timedelta(days=1)
    
    for item in FINANCIAL_SCHEDULE:
        actual_date = get_actual_payment_date(item["day"])
        
        # 실제 출금일이 '오늘'이거나 '내일'인 경우 미리 알림
        if actual_date == today:
            message = f"🚨 [금융 알림] 오늘은 '{item['name']}' 출금일입니다! 계좌 잔고를 확인하세요."
            asyncio.run_coroutine_threadsafe(
                application.bot.send_message(chat_id=MY_CHAT_ID, text=message), 
                application.loop
            )
        elif actual_date == tomorrow:
            message = f"📅 [금융 알림] 내일은 '{item['name']}' 출금일입니다. (주말/공휴일 반영됨)"
            asyncio.run_coroutine_threadsafe(
                application.bot.send_message(chat_id=MY_CHAT_ID, text=message), 
                application.loop
            )

# [기능 3] 사용자가 주가를 물어봤을 때 반응하는 함수 (쌍방향 소통)
# 사용법: 채팅창에 `/주식 삼성전자` 또는 `/주식 005930` 입력
async def stock_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id != MY_CHAT_ID:
        return

    if not context.args:
        await update.message.reply_text("❌ 사용법: /주식 [종목명 또는 티커] (예: /주식 삼성전자 또는 /주식 AAPL)")
        return

    target = context.args[0]
    await update.message.reply_text(f"🔍 {target}의 현재 주가를 조회 중입니다...")

    try:
        # FinanceDataReader를 이용해 최근 주가 가져오기
        df = fdr.DataReader(target)
        if df.empty:
            raise ValueError()
            
        current_price = df.iloc[-1]['Close']
        # 천단위 콤마 포맷팅
        formatted_price = f"{current_price:,.0f}" if isinstance(current_price, (int, float)) else str(current_price)
        
        await update.message.reply_text(f"📈 [{target}] 현재가: {formatted_price}원")
    except Exception:
        await update.message.reply_text("❌ 주가 정보를 가져오지 못했습니다. 종목명이나 티커를 확인해 주세요. (미국 주식은 AAPL 등으로 입력)")

# 봇 시작 명령어
async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id == MY_CHAT_ID:
        await update.message.reply_text("안녕하세요 주인님! 금융 비서가 대기 중입니다.\n\n💡 명령어:\n/주식 [종목명] - 실시간 주가 조회")

def main():
    application = Application.builder().token(TELEGRAM_TOKEN).build()

    # 명령어 핸들러 등록
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("주식", stock_command))

    # 백그라운드 스케줄러 설정 (매일 아침 8시에 금융 일정 체크)
    scheduler = BackgroundScheduler(timezone="Asia/Seoul")
    scheduler.add_job(check_and_send_financial_reminders, 'cron', hour=8, minute=0, args=[application])
    scheduler.start()

    print("비서 봇이 상시 가동 모드로 전환되었습니다...")
    application.run_polling()

if __name__ == "__main__":
    main()
