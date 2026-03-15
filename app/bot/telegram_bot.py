import asyncio
import os
import io
import base64
import logging
from datetime import datetime, timedelta
import html
from telegram import Update
from telegram.ext import ApplicationBuilder, ContextTypes, CommandHandler
from app.config.config import SYMBOL_MAP, CATEGORIES
from app.core.historical import get_historical_prices, YFINANCE_TICKERS
from app.core.intelligence import get_intelligence_engine
from app.core.vision_agent import get_vision_agent
from app.core import technical
from app.core.ticker_resolver import get_ticker_resolver
from app.core.WebSocket import WebSocketManager

import pandas as pd
import re
import yfinance as yf

logger = logging.getLogger(__name__)

# ── Helpers ────────────────────────────────────────────────────────────────
def format_intelligence(raw_text: str) -> str:
    """Parses [MARKER] identifiers and returns themed HTML."""
    sections = {
        "[TLDR]": ("🚀", "ANALYSIS TL;DR"),
        "[DYNAMICS]": ("📊", "MARKET DYNAMICS"),
        "[TECHNICAL]": ("📉", "TECHNICAL BREAKDOWN"),
        "[MACRO]": ("🌍", "GEOPOLITICAL & MACRO"),
        "[VERDICT]": ("💡", "ANALYST VERDICT")
    }
    
    # Escape the whole text first for safety
    text = html.escape(raw_text)
    
    # Process each section
    for marker, (emoji, title) in sections.items():
        # Replace marker with bold header and emoji
        header = f"\n{emoji} <b>{title}</b>\n"
        text = text.replace(marker, header)
    
    # Basic cleanup: remove any leftover -> or unnecessary leading spaces from markers
    text = re.sub(r'</b>\s*-&gt;\s*', '</b>', text)
    
    return text.strip()

def format_vision_analysis(analysis: dict) -> str:
    """Formats the Vision Agent's JSON output for Telegram."""
    if not isinstance(analysis, dict):
        return html.escape(str(analysis))
    
    # Extract fields with safe defaults
    dir_val = analysis.get("direction", "NEUTRAL").upper()
    dir_emoji = "🚀" if "BULL" in dir_val else "📉" if "BEAR" in dir_val else "➡️"
    
    rec_val = analysis.get("recommendation", "HOLD").upper()
    rec_emoji = "✅" if "BUY" in rec_val else "🛑" if "SELL" in rec_val else "⚖️"
    
    levels = analysis.get("key_levels", {})
    supp = f"<code>{levels.get('support', 'N/A')}</code>"
    res = f"<code>{levels.get('resistance', 'N/A')}</code>"
    
    narrative = html.escape(analysis.get("narrative", "No narrative provided."))
    signals = html.escape(analysis.get("web_signals", "No web signals provided."))
    
    msg = (
        f"{dir_emoji} <b>Direction</b>: <code>{dir_val}</code>\n"
        f"{rec_emoji} <b>Recommendation</b>: <b>{rec_val}</b>\n\n"
        f"<b>📍 Key Levels</b>\n"
        f"• Support: {supp}\n"
        f"• Resistance: {res}\n\n"
        f"<b>🧠 Narrative</b>\n<i>{narrative}</i>\n\n"
        f"<b>🌍 Web Context</b>\n<i>{signals}</i>"
    )
    return msg

# ── Telegram Bot Handlers ──────────────────────────────────────────────────
async def hello_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user.first_name
    await update.effective_message.reply_text(f"Hello {user}! Integriti Market Bot is synced with FastAPI.")

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user.first_name
    message = (
        f"Hi {user}! Welcome to the Commodity Price Tracker Bot.\n\n"
        "Commands:\n"
        "/price <symbol> - Get real-time data\n"
        "/news - Latest market news\n"
        "/intel <symbol> - Market Intelligence report\n"
        "/analyze <symbol> - Technical analysis summary\n"
        "/vision <symbol> - AI Visual analysis (chart + reasoning)\n"
        "/chart <symbol> - Historical price chart with technicals\n"
        "/chat <symbol> <query> - Chat about a specific asset\n"
        "/resolve <query> - Check how the bot interprets a symbol\n"
        "/help - Show all commands"
    )
    await update.effective_message.reply_text(message)

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start_command(update, context)

async def price_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /price <symbol>")
        return

    # Resolve ticker using the new resolver
    resolver = get_ticker_resolver()
    resolution = await resolver.resolve(context.args[0])
    
    if not resolution["key"]:
        await update.effective_message.reply_text(
            f"❓ Could not resolve '{context.args[0]}'. {resolution.get('suggestion', '')}"
        )
        return

    actual_symbol = resolution["display"]
    yahoo_ticker = resolution["yf"]
    finnhub_ticker = resolution.get("fh") or actual_symbol
    
    # Add a small note if resolution was inferred
    if resolution["matched_via"] in ["inferred", "fuzzy"]:
        await update.effective_message.reply_text(
            f"🔍 Interpreting '{context.args[0]}' as <b>{resolution['key']}</b> ({actual_symbol})",
            parse_mode='HTML'
        )

    price = None
    source = None

    # ── 1. Try Finnhub WebSocket ──────────────────────────────────────────────
    try:
        ws_manager: WebSocketManager = context.application.bot_data.get("ws_manager")
        if ws_manager and finnhub_ticker:
            # Shortened timeout to 3.0 seconds so fallback is faster if Finnhub has no immediate tick
            result = await ws_manager.fetch(finnhub_ticker, timeout=3.0)
            if result and result.get("price"):
                price = result["price"]
                source = "Finnhub"
    except Exception as e:
        logger.warning(f"[price_command] Finnhub WS failed for {finnhub_ticker}: {e}")

    # ── 2. Fallback to Yahoo Finance ──────────────────────────────────────────
    if price is None:
        try:
            loop = asyncio.get_running_loop()

            def fetch_yf():
                t = yf.Ticker(yahoo_ticker)
                info = t.fast_info
                p = getattr(info, "last_price", None) or getattr(info, "regular_market_price", None)
                if p is None:
                    h = t.history(period="1d")
                    p = float(h["Close"].iloc[-1]) if not h.empty else None
                return p

            price = await loop.run_in_executor(None, fetch_yf)
            if price is not None:
                source = "Yahoo Finance"
        except Exception as e:
            logger.warning(f"[price_command] Yahoo Finance failed for {yahoo_ticker}: {e}")

    # ── 3. Reply ──────────────────────────────────────────────────────────────
    if price is not None:
        source_line = "⚡ <i>Finnhub (live)</i>" if source == "Finnhub" else "📡 <i>Yahoo Finance (fallback)</i>"
        await update.effective_message.reply_html(
            f"<b>📊 ═══ {actual_symbol} ═══</b>\n"
            f"💰 Price: <code>{price:.4f}</code>\n"
            f"{source_line}"
        )
    else:
        await update.effective_message.reply_text(f"❓ Could not fetch price for {actual_symbol} from any source.")

async def news_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    news_store = context.application.bot_data.get("news_store")
    if not news_store:
        await update.effective_message.reply_text("News system offline.")
        return
    
    await update.effective_message.reply_text("🔄 Fetching latest market news...")
    
    try:
        await news_store.update_news()
        news = news_store.get_news_since()
        items = news.get("items", [])[:5]
    except Exception as e:
        await update.effective_message.reply_text(f"Error updating news: {str(e)}")
        return
    
    msg = "<b>📰 ═══ LATEST MARKET NEWS ═══</b>\n\n"
    for item in items:
        msg += f"• <a href='{item['url']}'>{item['title']}</a>\n"
        msg += f"  <i>Source: {item['source_name']}</i>\n\n"
    
    await update.effective_message.reply_html(msg, disable_web_page_preview=True)

async def intel_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /intel <symbol>")
        return
    
    # Resolve ticker
    resolver = get_ticker_resolver()
    resolution = await resolver.resolve(context.args[0])
    
    if not resolution["key"]:
        await update.effective_message.reply_text(f"❓ Could not resolve '{context.args[0]}'.")
        return

    actual_symbol = resolution["display"]
    yahoo_ticker = resolution["yf"]
    price_store = context.application.bot_data.get("price_store")
    
    await update.effective_message.reply_text(f"🔍 Synthesizing intelligence for {actual_symbol}...")
    
    try:
        engine = get_intelligence_engine()
        current_metrics = price_store.get_symbol(actual_symbol) or {}
        category = next((cat for cat, syms in CATEGORIES.items() if actual_symbol.upper() in [s.upper() for s in syms]), "General")
        
        # Use resolved Yahoo ticker
        now = datetime.now()
        loop = asyncio.get_running_loop()
        historical_data = await loop.run_in_executor(None, get_historical_prices, yahoo_ticker, now - timedelta(days=7), now)
        
        analysis = await engine.synthesize_market_view(actual_symbol, category, current_metrics, historical_data)
        formatted_analysis = format_intelligence(analysis)
        header = f"<b>═══ MARKET INTELLIGENCE: {actual_symbol} ═══</b>"
        await update.effective_message.reply_html(f"{header}\n{formatted_analysis}")
    except Exception as e:
        await update.effective_message.reply_text(f"Error generating intelligence: {str(e)}")

async def analyze_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /analyze <symbol>")
        return
    
    # Resolve
    resolver = get_ticker_resolver()
    resolution = await resolver.resolve(context.args[0])
    
    if not resolution["key"]:
        await update.effective_message.reply_text(f"❓ Could not resolve '{context.args[0]}'.")
        return

    actual_symbol = resolution["display"]
    yahoo_ticker = resolution["yf"]
    
    await update.effective_message.reply_text(f"📉 Running technical analysis for {actual_symbol}...")
    
    try:
        now = datetime.now()
        loop = asyncio.get_running_loop()
        hist_data = await loop.run_in_executor(None, get_historical_prices, yahoo_ticker, now - timedelta(days=30), now)
        
        if not hist_data:
            await update.effective_message.reply_text("Could not fetch historical data for analysis.")
            return
            
        df = pd.DataFrame(hist_data)
        df['date'] = pd.to_datetime(df['date'])
        df = technical.calculate_indicators(df)
        ind = technical.get_latest_indicators(df)
        
        msg = f"<b>📉 ═══ TECHNICAL INDICATORS: {actual_symbol} ═══</b>\n\n"
        msg += f"💰 Price: <code>{ind['price']:.2f}</code>\n"
        msg += f"📊 SMA 20: <code>{ind.get('SMA_20', 0):.2f}</code>\n"
        msg += f"🎯 RSI 14: <code>{ind.get('RSI_14', 0):.2f}</code>\n"
        msg += f"📈 Upper BB: <code>{ind.get('BB_Upper', 0):.2f}</code>\n"
        msg += f"📉 Lower BB: <code>{ind.get('BB_Lower', 0):.2f}</code>\n"
        
        await update.effective_message.reply_html(msg)
    except Exception as e:
        await update.effective_message.reply_text(f"Error: {str(e)}")

async def vision_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /vision <symbol>")
        return
    
    resolver = get_ticker_resolver()
    resolution = await resolver.resolve(context.args[0])
    
    if not resolution["key"]:
        await update.effective_message.reply_text(f"❓ Could not resolve '{context.args[0]}'.")
        return

    actual_symbol = resolution["display"]
    yahoo_ticker = resolution["yf"]
    
    await update.effective_message.reply_text(f"👁️ Generating multimodal AI analysis for {actual_symbol}...\n(This take up to 30 seconds)")
    
    try:
        vision_agent = get_vision_agent()
        now = datetime.now()
        loop = asyncio.get_running_loop()
        hist_data = await loop.run_in_executor(None, get_historical_prices, yahoo_ticker, now - timedelta(days=90), now)
        
        if not hist_data:
            await update.effective_message.reply_text("Historical data unavailable.")
            return
            
        df = pd.DataFrame(hist_data)
        df['date'] = pd.to_datetime(df['date'])
        
        vis_sym, analysis, image_path = await vision_agent.process_ticker_with_data(
            actual_symbol, df, ["SMA 20", "Bollinger Bands", "RSI 14"]
        )
        
        if image_path and os.path.exists(image_path):
            with open(image_path, 'rb') as photo:
                themed_analysis = format_vision_analysis(analysis)
                caption = f"<b>🧠 ═══ AI VISION ANALYSIS: {actual_symbol} ═══</b>\n\n{themed_analysis}"
                # Telegram caption limit is 1024. If it's too long, we might need to trim or send as message.
                if len(caption) > 1024:
                    caption = caption[:1021] + "..."
                
                await update.effective_message.reply_photo(photo=photo, caption=caption, parse_mode='HTML')
            os.remove(image_path)
        else:
            themed_analysis = format_vision_analysis(analysis)
            await update.effective_message.reply_html(f"<b>🧠 ═══ AI VISION ANALYSIS: {actual_symbol} ═══</b>\n\n{themed_analysis}")
            
    except Exception as e:
        await update.effective_message.reply_text(f"Vision error: {str(e)}")

async def chart_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /chart <symbol>")
        return
    
    resolver = get_ticker_resolver()
    resolution = await resolver.resolve(context.args[0])
    
    if not resolution["key"]:
        await update.effective_message.reply_text(f"❓ Could not resolve '{context.args[0]}'.")
        return

    actual_symbol = resolution["display"]
    yahoo_ticker = resolution["yf"]
    
    await update.effective_message.reply_text(f"📊 Generating historical chart for {actual_symbol}...")
    
    try:
        vision_agent = get_vision_agent()
        now = datetime.now()
        loop = asyncio.get_running_loop()
        hist_data = await loop.run_in_executor(None, get_historical_prices, yahoo_ticker, now - timedelta(days=90), now)
        
        if not hist_data:
            await update.effective_message.reply_text("Historical data unavailable.")
            return
            
        df = pd.DataFrame(hist_data)
        df['date'] = pd.to_datetime(df['date'])
        
        # Calculate indicators needed for chart
        df = technical.calculate_indicators(df)
        
        indicators = ["SMA 20", "SMA 50", "Bollinger Bands", "RSI 14"]
        image_path = await vision_agent.generate_chart_image(actual_symbol, df, indicators)
        
        if image_path and os.path.exists(image_path):
            with open(image_path, 'rb') as photo:
                caption = f"<b>📊 ═══ HISTORICAL CHART: {actual_symbol} ═══</b>\n<i>Period: 90 Days | Technicals: SMA, BB, RSI</i>"
                await update.effective_message.reply_photo(photo=photo, caption=caption, parse_mode='HTML')
            os.remove(image_path)
        else:
            await update.effective_message.reply_text("Failed to generate chart image.")
            
    except Exception as e:
        await update.effective_message.reply_text(f"Chart error: {str(e)}")

async def chat_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if len(context.args) < 2:
        await update.effective_message.reply_text("Usage: /chat <symbol> <your question>")
        return
    
    resolver = get_ticker_resolver()
    resolution = await resolver.resolve(context.args[0])
    
    if not resolution["key"]:
        await update.effective_message.reply_text(f"❓ Could not resolve '{context.args[0]}'.")
        return

    actual_symbol = resolution["display"]
    price_store = context.application.bot_data.get("price_store")
    
    query = " ".join(context.args[1:])
    await update.effective_message.reply_text(f"💬 Consulting AI analyst about {actual_symbol}...")
    
    try:
        engine = get_intelligence_engine()
        current_metrics = price_store.get_symbol(actual_symbol) or {}
        response = await engine.chat_with_analyst(actual_symbol, query, {"metrics": current_metrics})
        formatted_response = format_intelligence(response)
        await update.effective_message.reply_html(formatted_response)
    except Exception as e:
        await update.effective_message.reply_text(f"Chat error: {str(e)}")

async def resolve_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /resolve <query>")
        return
    
    query = " ".join(context.args)
    resolver = get_ticker_resolver()
    res = await resolver.resolve(query)
    
    msg = f"<b>🔍 RESOLUTION RESULTS: {query}</b>\n\n"
    msg += f"• Key: <code>{res['key']}</code>\n"
    msg += f"• Display: <code>{res['display']}</code>\n"
    msg += f"• Yahoo: <code>{res['yf']}</code>\n"
    msg += f"• Finnhub: <code>{res.get('fh', 'N/A')}</code>\n"
    msg += f"• Confidence: <code>{res['confidence']}</code>\n"
    msg += f"• Method: <code>{res['matched_via']}</code>\n"
    
    if res.get("suggestion"):
        msg += f"\n💡 {res['suggestion']}"
        
    await update.effective_message.reply_html(msg)