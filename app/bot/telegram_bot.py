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
from app.core.ticker_resolver import get_ticker_resolver, get_cached_aliases_display
from app.core.WebSocket import WebSocketManager
from app.core import yfinance as yf_core
from app.core.nlp_service import NLPService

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
        "/price <symbol>      - Get real-time data\n"
        "/news [symbol]       - Market news (optional: ticker-specific)\n"
        "/intel <symbol>      - Market Intelligence report\n"
        "/analyze <symbol>    - Technical analysis summary\n"
        "/vision <symbol>     - AI Visual analysis (chart + reasoning)\n"
        "/chart <symbol>      - Historical price chart with technicals\n"
        "/chat <symbol> <q>   - Chat about a specific asset\n"
        "/resolve <query>     - Check how the bot interprets a symbol\n"
        "/calendar <symbol>   - Upcoming earnings & dividend dates\n"
        "/dividends <symbol>  - Historical dividend payouts\n"
        "/sentiment <symbol>  - Analyst buy/sell/hold ratings\n"
        "/movers [type]       - Top gainers, losers, or most active\n"
        "/help                - Show all commands"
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
    extended_info = {}
    if price is None:
        try:
            loop = asyncio.get_running_loop()
            extended_info = await loop.run_in_executor(None, yf_core.get_ticker_info, yahoo_ticker)
            if extended_info:
                price = extended_info.get("last_price")
                source = "Yahoo Finance"
        except Exception as e:
            logger.warning(f"[price_command] Yahoo Finance failed for {yahoo_ticker}: {e}")
    else:
        # If we got price from Finnhub, still try to get extended info for market cap etc.
        try:
            loop = asyncio.get_running_loop()
            extended_info = await loop.run_in_executor(None, yf_core.get_ticker_info, yahoo_ticker)
        except Exception as e:
            logger.warning(f"[price_command] Yahoo extended info fetch failed: {e}")

    # ── 3. Reply ──────────────────────────────────────────────────────────────
    if price is not None:
        prev_close = extended_info.get("previous_close")
        mkt_cap = extended_info.get("market_cap")
        currency = extended_info.get("currency", "")
        change_pct = extended_info.get("change_pct")
        
        arrow = "🟢" if (change_pct or 0) >= 0 else "🔴"
        change_str = f"{arrow} <code>{change_pct:+.2f}%</code>" if change_pct is not None else "N/A"
        
        cap_val = f"{mkt_cap / 1e9:.2f}B" if mkt_cap and mkt_cap > 1e9 else f"{mkt_cap / 1e6:.2f}M" if mkt_cap else "N/A"
        cap_str = f"<code>{cap_val} {currency}</code>"
        
        source_line = "⚡ <i>Finnhub (live)</i>" if source == "Finnhub" else "📡 <i>Yahoo Finance (fallback)</i>"
        
        msg = (
            f"<b>📊 ═══ {actual_symbol} ═══</b>\n"
            f"💰 Price: <code>{price:.4f} {currency}</code>\n"
            f"📉 Change: {change_str}\n"
            f"🏦 Mkt Cap: {cap_str}\n"
            f"{source_line}"
        )
        await update.effective_message.reply_html(msg)
    else:
        await update.effective_message.reply_text(f"❓ Could not fetch price for {actual_symbol} from any source.")

async def news_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # ── NEW: if a ticker is provided, fetch ticker-specific news ──────────
    if context.args:
        resolver = get_ticker_resolver()
        resolution = await resolver.resolve(context.args[0])
        
        if resolution["key"]:
            yahoo_ticker = resolution["yf"]
            actual_symbol = resolution["display"]
            
            await update.effective_message.reply_text(f"🔄 Fetching news for {actual_symbol}...")
            
            loop = asyncio.get_running_loop()
            articles = await loop.run_in_executor(None, yf_core.get_ticker_news, yahoo_ticker)
            
            if not articles:
                await update.effective_message.reply_text(f"No recent news found for {actual_symbol}.")
                return

            msg = f"<b>📰 ═══ NEWS: {actual_symbol} ═══</b>\n\n"
    
            # NLP Enrichment
            nlp_service = NLPService()
            tasks = []
            for a in articles[:3]: # Enrich top 3 as per spec
                tasks.append(nlp_service.get_sentiment(a.get("title", "")))
                tasks.append(nlp_service.categorize_news(a.get("title", ""), ["Energy", "Tech", "Finance", "Commodities", "Macroeconomics"]))
            
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            sentiments = results[0::2]
            categories = results[1::2]
            
            for i, a in enumerate(articles):
                title = html.escape(a.get("title", "No title"))
                url = a.get("link", "#")
                pub = html.escape(a.get("publisher", ""))
                
                enrichment_str = ""
                if i < 3: # Only show for enriched articles
                    sentiment = sentiments[i]
                    category = categories[i]
                    
                    if isinstance(sentiment, dict) and isinstance(category, str):
                        s_label = sentiment.get("label", "neutral")
                        s_score = sentiment.get("score", 0.0)
                        
                        emoji = "⚖️"
                        if s_label == 'positive' and s_score > 0.7: emoji = "🟢"
                        if s_label == 'negative' and s_score > 0.7: emoji = "🔴"
                        
                        enrichment_str = f"<i>[{category}]</i> {emoji}"

                if i < 15: # Show up to 15 articles
                     msg += f"• <a href='{url}'>{title}</a> {enrichment_str}\n"
                     msg += f"  <i>{pub}</i>\n\n"

            if len(articles) > 15:
                msg += f"\n<i>... and {len(articles) - 15} more articles.</i>"
                
            await update.effective_message.reply_html(msg, disable_web_page_preview=True)
            return

    # ── EXISTING: general market news from news_store ─────────────────────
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

async def calendar_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /calendar <symbol>")
        return

    resolver = get_ticker_resolver()
    resolution = await resolver.resolve(context.args[0])

    if not resolution["key"]:
        await update.effective_message.reply_text(f"❓ Could not resolve '{context.args[0]}'.")
        return

    actual_symbol = resolution["display"]
    yahoo_ticker = resolution["yf"]

    await update.effective_message.reply_text(f"📅 Fetching calendar for {actual_symbol}...")

    try:
        loop = asyncio.get_running_loop()
        cal = await loop.run_in_executor(None, yf_core.get_ticker_calendar, yahoo_ticker)

        if not cal:
            await update.effective_message.reply_text("No calendar data available.")
            return

        def fmt_date(val):
            if isinstance(val, list) and val:
                val = val[0]
            return html.escape(str(val)) if val else "N/A"

        msg = (
            f"<b>📅 ═══ CALENDAR: {actual_symbol} ═══</b>\n\n"
            f"📢 Earnings Date:      <code>{fmt_date(cal.get('Earnings Date'))}</code>\n"
            f"💵 Dividend Date:      <code>{fmt_date(cal.get('Dividend Date'))}</code>\n"
            f"📌 Ex-Dividend Date:   <code>{fmt_date(cal.get('Ex-Dividend Date'))}</code>\n"
        )
        await update.effective_message.reply_html(msg)

    except Exception as e:
        await update.effective_message.reply_text(f"Calendar error: {str(e)}")

async def dividends_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /dividends <symbol>")
        return

    resolver = get_ticker_resolver()
    resolution = await resolver.resolve(context.args[0])

    if not resolution["key"]:
        await update.effective_message.reply_text(f"❓ Could not resolve '{context.args[0]}'.")
        return

    actual_symbol = resolution["display"]
    yahoo_ticker = resolution["yf"]

    try:
        loop = asyncio.get_running_loop()
        divs = await loop.run_in_executor(None, yf_core.get_ticker_dividends, yahoo_ticker)

        if divs is None or divs.empty:
            await update.effective_message.reply_text(f"No dividend history for {actual_symbol}.")
            return

        lines = [f"<b>💵 ═══ DIVIDENDS: {actual_symbol} ═══</b>\n"]
        for date, amount in divs.items():
            lines.append(f"• <code>{date.strftime('%Y-%m-%d')}</code>  →  <code>${amount:.4f}</code>")

        await update.effective_message.reply_html("\n".join(lines))

    except Exception as e:
        await update.effective_message.reply_text(f"Dividends error: {str(e)}")

async def sentiment_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /sentiment <symbol>")
        return

    resolver = get_ticker_resolver()
    resolution = await resolver.resolve(context.args[0])

    if not resolution["key"]:
        await update.effective_message.reply_text(f"❓ Could not resolve '{context.args[0]}'.")
        return

    actual_symbol = resolution["display"]
    yahoo_ticker = resolution["yf"]

    try:
        loop = asyncio.get_running_loop()
        latest = await loop.run_in_executor(None, yf_core.get_ticker_sentiment, yahoo_ticker)

        if latest is None:
            await update.effective_message.reply_text(f"No analyst data for {actual_symbol}.")
            return

        strong_buy = int(latest.get("strongBuy", 0))
        buy = int(latest.get("buy", 0))
        hold = int(latest.get("hold", 0))
        sell = int(latest.get("sell", 0))
        strong_sell = int(latest.get("strongSell", 0))
        total = strong_buy + buy + hold + sell + strong_sell or 1

        msg = (
            f"<b>📊 ═══ ANALYST SENTIMENT: {actual_symbol} ═══</b>\n\n"
            f"✅ Strong Buy:  <code>{strong_buy}</code>  ({strong_buy/total*100:.0f}%)\n"
            f"🟢 Buy:         <code>{buy}</code>  ({buy/total*100:.0f}%)\n"
            f"⚖️ Hold:        <code>{hold}</code>  ({hold/total*100:.0f}%)\n"
            f"🔴 Sell:        <code>{sell}</code>  ({sell/total*100:.0f}%)\n"
            f"🛑 Strong Sell: <code>{strong_sell}</code>  ({strong_sell/total*100:.0f}%)\n"
        )
        
        # News Sentiment
        articles = await loop.run_in_executor(None, yf_core.get_ticker_news, yahoo_ticker)
        
        news_scalar = 0.0
        if articles:
            nlp_service = NLPService()
            tasks = [nlp_service.get_sentiment(a.get("title", "")) for a in articles[:3]]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            scalars = []
            for r in results:
                if isinstance(r, dict):
                    label = r.get("label")
                    score = r.get("score", 0.0)
                    if label == 'positive': scalars.append(1.0 * score)
                    elif label == 'negative': scalars.append(-1.0 * score)
                    else: scalars.append(0.0)
            
            if scalars:
                news_scalar = sum(scalars) / len(scalars)

        news_sentiment_label = "Bullish" if news_scalar > 0.3 else "Bearish" if news_scalar < -0.3 else "Neutral"
        news_sentiment_emoji = "🟢" if news_scalar > 0.3 else "🔴" if news_scalar < -0.3 else "⚖️"
        
        msg += f"\n<b>📰 ═══ NEWS SENTIMENT ═══</b>\n"
        msg += f"{news_sentiment_emoji} {news_sentiment_label} (Score: <code>{news_scalar:.2f}</code>)\n"
        
        await update.effective_message.reply_html(msg)

    except Exception as e:
        await update.effective_message.reply_text(f"Sentiment error: {str(e)}")

async def movers_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    m_type = context.args[0] if context.args else "gainers"
    valid_types = ["most_actives", "gainers", "losers", "undervalued_growth_stocks"]
    
    if m_type not in valid_types:
        await update.effective_message.reply_text(f"Invalid type. Use: {', '.join(valid_types)}")
        return

    await update.effective_message.reply_text(f"🚀 Fetching top {m_type}...")
    
    try:
        loop = asyncio.get_running_loop()
        quotes = await loop.run_in_executor(None, yf_core.get_top_movers, m_type)

        if not quotes:
            await update.effective_message.reply_text("No data available.")
            return

        title = m_type.replace("_", " ").title()
        lines = [f"<b>🚀 ═══ TOP {title} ═══</b>\n"]
        for q in quotes:
            sym = q.get("symbol", "?")
            change = q.get("regularMarketChangePercent", 0)
            price = q.get("regularMarketPrice", 0)
            lines.append(f"<code>{sym:<6}</code> {price:.2f}  <code>{change:+.2f}%</code>")

        await update.effective_message.reply_html("\n".join(lines))

    except Exception as e:
        await update.effective_message.reply_text(f"Movers error: {str(e)}")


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

async def aliases_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Returns the pre-cached, alphabetically sorted alias list to the user.
    """
    alias_text = get_cached_aliases_display()
    await update.effective_message.reply_text(alias_text, parse_mode="Markdown")