import asyncio
import os
import io
import base64
import logging
from datetime import datetime, timedelta, timezone
import html
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, ContextTypes, CommandHandler, CallbackQueryHandler
from app.config.config import SYMBOL_MAP, CATEGORIES
from app.core.historical import get_historical_prices, YFINANCE_TICKERS
from app.core.ai_provider import get_ai_client
from app.core.intelligence import get_intelligence_engine
from app.core.vision_agent import get_vision_agent
from app.core import technical
from app.core.ticker_resolver import get_ticker_resolver, get_cached_aliases_display
from app.core.websocket_manager import WebSocketManager
from app.core import yfinance as yf_core
from app.core.nlp_service import NLPService
from app.core.synergy_provider import get_synergy_provider

import pandas as pd
import re
import yfinance as yf

logger = logging.getLogger(__name__)

# ── Helpers ────────────────────────────────────────────────────────────────
async def register_subscriber(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Helper to record the chat_id for flash alerts."""
    chat_id = update.effective_chat.id
    news_store = context.application.bot_data.get("news_store")
    if news_store:
        news_store.add_subscriber(chat_id)

def get_sentiment_emoji(label: str, score: float) -> str:
    if label == 'positive' and score > 0.7: return "🟢"
    if label == 'negative' and score > 0.7: return "🔴"
    return "⚖️"

def format_enriched_article(a: dict) -> str:
    title = html.escape(a.get("title", "No title"))
    url = a.get("url", "#")
    pub = html.escape(a.get("publisher", ""))
    
    enrichment = ""
    if a.get("enriched"):
        category = a.get("category", "General")
        sentiment = a.get("sentiment", {})
        emoji = get_sentiment_emoji(sentiment.get("label"), sentiment.get("score", 0))
        enrichment = f"<i>[{category}]</i> {emoji}"
    
    return f"• <a href='{url}'>{title}</a> {enrichment}\n  <i>{pub}</i>\n\n"

def format_intelligence(raw_text: str) -> str:
    """Parses [MARKER] identifiers and returns themed HTML."""
    sections = {
        "[TLDR]": ("🚀", "ANALYSIS TL;DR"),
        "[DYNAMICS]": ("📊", "MARKET DYNAMICS"),
        "[TECHNICAL]": ("📉", "TECHNICAL BREAKDOWN"),
        "[MACRO]": ("🌍", "GEOPOLITICAL & MACRO"),
        "[VERDICT]": ("💡", "ANALYST VERDICT")
    }
    
    text = html.escape(raw_text)
    for marker, (emoji, title) in sections.items():
        header = f"\n{emoji} <b>{title}</b>\n"
        text = text.replace(marker, header)
    
    text = re.sub(r'</b>\s*-&gt;\s*', '</b>', text)
    return text.strip()

def format_vision_analysis(analysis: dict) -> str:
    """Formats the Vision Agent's JSON output for Telegram."""
    if not isinstance(analysis, dict):
        return html.escape(str(analysis))
    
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

async def monitor_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Geopolitical & OSINT Monitor command.
    Fetches real-time signals and synthesizes a threat level assessment.
    """
    await register_subscriber(update, context)
    await update.effective_message.reply_text("🌍 Synchronizing global OSINT signals...")
    
    try:
        news_store = context.application.bot_data.get("news_store")
        from app.core.osint.monitor_manager import MonitorManager
        manager = MonitorManager(news_store)
        
        # Get data (Lazy-Fetch)
        osint_data = await manager.get_latest_monitor_data()
        
        # Synthesize with active AI provider
        engine = get_intelligence_engine()
        analysis = await engine.synthesize_geopolitical_threat(osint_data)
        
        # Format and Send
        freshness = "Fresh"
        last_updated = osint_data.get("last_updated")
        if last_updated:
            diff = datetime.now(timezone.utc) - last_updated
            freshness = f"{int(diff.total_seconds() / 60)}m ago"
            
        header = f"🌍 <b>GEOPOLITICAL MONITOR</b> (Data: {freshness})\n"
        threat_level = osint_data.get("threat_level", "Unknown").upper()
        threat_score = osint_data.get("threat_score", 0)
        threat_emoji = {"GREEN": "🟢", "YELLOW": "🟡", "RED": "🔴", "BLACK": "⚫"}.get(threat_level, "⚪")
        
        status_line = f"{threat_emoji} <b>THREAT LEVEL: {threat_level} ({threat_score}/100)</b>\n"
        
        formatted_analysis = format_intelligence(analysis)
        
        await update.effective_message.reply_html(f"{header}{status_line}\n{formatted_analysis}")
        
    except Exception as e:
        logger.error(f"Monitor error: {e}")
        await update.effective_message.reply_text(f"Monitor error: {str(e)}")

async def world_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Full global situational awareness digest."""
    await register_subscriber(update, context)
    await update.effective_message.reply_text("🌍 Compiling comprehensive world situational digest...")
    
    try:
        news_store = context.application.bot_data.get("news_store")
        from app.core.osint.monitor_manager import MonitorManager
        manager = MonitorManager(news_store)
        
        # Force refresh for /world
        osint_data = await manager.refresh_monitor_data()
        
        engine = get_intelligence_engine()
        analysis = await engine.synthesize_geopolitical_threat(osint_data)
        
        header = f"🌍 <b>WORLD MONITOR DIGEST</b> ({datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')} UTC)\n"
        threat_level = osint_data.get("threat_level", "Unknown").upper()
        threat_score = osint_data.get("threat_score", 0)
        threat_emoji = {"GREEN": "🟢", "YELLOW": "🟡", "RED": "🔴", "BLACK": "⚫"}.get(threat_level, "⚪")
        
        status_line = f"{threat_emoji} <b>STATUS: {threat_level} ({threat_score}/100)</b>\n"
        
        # Add top signals to the digest
        signals = osint_data.get("signals", [])
        top_signals = sorted(signals, key=lambda x: x.get("threat_points", 0), reverse=True)[:5]
        
        signals_text = "\n<b>📍 Key OSINT Anomalies</b>\n"
        for s in top_signals:
            source = s.get("source", "").upper()
            snippet = s.get("raw_snippet") or s.get("title") or ""
            signals_text += f"• <i>{source}</i>: {html.escape(snippet[:100])}...\n"
            
        formatted_analysis = format_intelligence(analysis)
        
        await update.effective_message.reply_html(f"{header}{status_line}{signals_text}\n{formatted_analysis}")
        
    except Exception as e:
        logger.error(f"World Monitor error: {e}")
        await update.effective_message.reply_text(f"Digest error: {str(e)}")

async def flash_alert_watchdog(context: ContextTypes.DEFAULT_TYPE):
    """
    Background job: checks for threat escalation and pushes alerts.
    """
    app_data = context.application.bot_data
    news_store = app_data.get("news_store")
    if not news_store:
        return

    from app.core.osint.monitor_manager import MonitorManager
    manager = MonitorManager(news_store)
    
    # We'll store the previous level in bot_data
    previous_level = app_data.get("previous_threat_level", "GREEN")
    
    try:
        # 1. Run OSINT cycle
        osint_data = await manager.refresh_monitor_data()
        current_level = osint_data.get("threat_level", "GREEN").upper()
        current_score = osint_data.get("threat_score", 0)
        
        # 2. Check for escalation: GREEN/YELLOW -> RED/BLACK
        escalated = (previous_level in ("GREEN", "YELLOW") and current_level in ("RED", "BLACK"))
        
        if escalated:
            threat_emoji = {"RED": "🔴", "BLACK": "⚫"}.get(current_level, "🚨")
            
            top_signals = sorted(osint_data.get("signals", []), key=lambda x: x.get("threat_points", 0), reverse=True)[:3]
            signals_list = "\n".join([f"• {s.get('raw_snippet', '')[:80]}..." for s in top_signals])
            
            msg = (
                f"🚨 <b>FLASH ALERT: THREAT ESCALATION</b>\n\n"
                f"{threat_emoji} <b>{current_level}</b> | Score: {current_score}/100\n\n"
                f"<b>Key Anomalies:</b>\n{signals_list}\n\n"
                f"_Use /monitor for detailed analysis_"
            )
            
            subscribers = news_store.get_subscribers()
            for chat_id in subscribers:
                try:
                    await context.bot.send_message(chat_id=chat_id, text=msg, parse_mode='HTML')
                except Exception as e:
                    logger.warning(f"Failed to send flash alert to {chat_id}: {e}")
        
        # 3. Update state
        app_data["previous_threat_level"] = current_level
        
    except Exception as e:
        logger.error(f"Flash Watchdog error: {e}")

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await register_subscriber(update, context)
    user = update.effective_user.first_name
    message = (
        f"Hi {user}! Welcome to the Commodity Price Tracker Bot.\n\n"
        "Commands:\n"
        "/price <symbol>      - Get real-time data\n"
        "/news [symbol]       - Market news (Enriched with AI)\n"
        "/mood <symbol>       - High-density vibe check (News + Tech)\n"
        "/monitor             - Geopolitical & OSINT Threat Monitor\n"
        "/world               - Full Global Situational Awareness digest\n"
        "/intel <symbol>      - Market Intelligence report\n"
        "/analyze <symbol>    - Technical analysis summary\n"
        "/vision <symbol>     - AI Visual analysis (chart + reasoning)\n"
        "/chart <symbol>      - Historical price chart with technicals\n"
        "/chat <symbol> <q>   - Chat about a specific asset\n"
        "/resolve <query>     - Check how the bot interprets a symbol\n"
        "/calendar <symbol>   - Upcoming earnings & dividend dates\n"
        "/dividends <symbol>  - Historical dividend payouts\n"
        "/sentiment <symbol>  - Analyst ratings & news consensus\n"
        "/movers [type]       - Top gainers, losers, or most active\n"
        "/aliases             - Show all supported asset aliases\n"
        "/provider [name]     - View/switch AI provider & Ollama Cloud models\n"
        "/help                - Show all commands"
    )
    await update.effective_message.reply_text(message)


async def provider_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """View or switch the active AI provider (ollama / gemini) and Ollama Cloud models."""
    ai_client = get_ai_client()
    args = context.args or []

    if not args:
        status = ai_client.get_status()
        avail = status["available_providers"]
        msg = (
            f"🤖 <b>ACTIVE AI PROVIDER</b>\n"
            f"• Provider: <code>{html.escape(status['provider'])}</code> "
            f"({'✅ ready' if status['configured'] else '⚠️ missing API key'})\n"
            f"• Text Model: <code>{html.escape(status['model'])}</code>\n"
            f"• Vision Model: <code>{html.escape(status['vision_model'])}</code>\n\n"
            f"<b>Configured Providers</b>\n"
            f"• <code>ollama</code>: {'✅' if avail['ollama']['configured'] else '❌'} "
            f"(<code>{html.escape(avail['ollama']['model'])}</code> / <code>{html.escape(avail['ollama']['vision_model'])}</code>)\n"
            f"• <code>gemini</code>: {'✅' if avail['gemini']['configured'] else '❌'} "
            f"(<code>{html.escape(avail['gemini']['model'])}</code>)\n\n"
            f"<b>Usage:</b>\n"
            f"• <code>/provider ollama [model] [vision_model]</code>\n"
            f"• <code>/provider gemini [model]</code>\n"
            f"• <code>/provider models</code> (list Ollama Cloud models)"
        )
        await update.effective_message.reply_html(msg)
        return

    subcmd = args[0].lower()
    if subcmd == "models":
        try:
            models = await ai_client.list_ollama_models()
            if not models:
                await update.effective_message.reply_text("No Ollama Cloud models returned.")
                return
            names = [m.get("name", "") for m in models if m.get("name")][:30]
            lines = "\n".join(f"• <code>{html.escape(n)}</code>" for n in names)
            await update.effective_message.reply_html(
                f"☁️ <b>OLLAMA CLOUD MODELS</b> ({len(models)} total)\n{lines}"
            )
        except Exception as e:
            await update.effective_message.reply_text(f"Failed to list Ollama Cloud models: {str(e)}")
        return

    model_arg = args[1] if len(args) > 1 else None
    vision_arg = args[2] if len(args) > 2 else None
    try:
        status = ai_client.select_provider(subcmd, model=model_arg, vision_model=vision_arg)
        warn = "" if status["configured"] else f"\n⚠️ {html.escape(ai_client.missing_key_message())}"
        await update.effective_message.reply_html(
            f"✅ Switched AI provider to <code>{html.escape(status['provider'])}</code>\n"
            f"• Text Model: <code>{html.escape(status['model'])}</code>\n"
            f"• Vision Model: <code>{html.escape(status['vision_model'])}</code>{warn}"
        )
    except ValueError as e:
        await update.effective_message.reply_text(str(e))

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start_command(update, context)

async def price_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /price <symbol>")
        return

    resolver = get_ticker_resolver()
    resolution = await resolver.resolve(context.args[0])
    
    if not resolution["key"]:
        await update.effective_message.reply_text(f"❓ Could not resolve '{context.args[0]}'.")
        return

    actual_symbol = resolution["display"]
    yahoo_ticker = resolution["yf"]
    finnhub_ticker = resolution.get("fh") or actual_symbol
    
    if resolution["matched_via"] in ["inferred", "fuzzy"]:
        await update.effective_message.reply_html(f"🔍 Interpreting '{context.args[0]}' as <b>{resolution['key']}</b> ({actual_symbol})")

    price = None
    source = None

    try:
        ws_manager: WebSocketManager = context.application.bot_data.get("ws_manager")
        if ws_manager and finnhub_ticker:
            result = await ws_manager.fetch(finnhub_ticker, timeout=3.0)
            if result and result.get("price"):
                price = result["price"]
                source = "Finnhub"
    except Exception as e:
        logger.warning(f"Finnhub WS failed: {e}")

    extended_info = {}
    if price is None:
        try:
            loop = asyncio.get_running_loop()
            extended_info = await loop.run_in_executor(None, yf_core.get_ticker_info, yahoo_ticker)
            if extended_info:
                price = extended_info.get("last_price")
                source = "Yahoo Finance"
        except Exception as e:
            logger.warning(f"Yahoo Finance failed: {e}")

    if price is not None:
        currency = extended_info.get("currency", "")
        change_pct = extended_info.get("change_pct")
        arrow = "🟢" if (change_pct or 0) >= 0 else "🔴"
        change_str = f"{arrow} <code>{change_pct:+.2f}%</code>" if change_pct is not None else "N/A"
        source_line = "⚡ <i>Finnhub (live)</i>" if source == "Finnhub" else "📡 <i>Yahoo Finance (fallback)</i>"
        
        msg = (
            f"<b>📊 ═══ {actual_symbol} ═══</b>\n"
            f"💰 Price: <code>{price:.4f} {currency}</code>\n"
            f"📉 Change: {change_str}\n"
            f"{source_line}"
        )
        await update.effective_message.reply_html(msg)
    else:
        await update.effective_message.reply_text(f"❓ Could not fetch price for {actual_symbol}.")

async def news_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    symbol = None
    display_name = "GLOBAL MARKET"
    
    if context.args:
        resolver = get_ticker_resolver()
        res = await resolver.resolve(context.args[0])
        if res["key"]:
            symbol = res["yf"]
            display_name = res["display"]
        else:
            await update.effective_message.reply_text(f"❓ Unknown symbol: {context.args[0]}")
            return

    await update.effective_message.reply_text(f"🔄 Fetching enriched news for {display_name}...")
    
    provider = get_synergy_provider()
    news_store = context.application.bot_data.get("news_store")
    data = await provider.get_synergy_data(symbol, news_store=news_store)
    articles = data.get("articles", [])
    
    if not articles:
        await update.effective_message.reply_text(f"No news found for {display_name}.")
        return

    msg = f"<b>📰 ═══ NEWS: {display_name} ═══</b>\n\n"
    for a in articles[:5]:
        msg += format_enriched_article(a)

    keyboard = None
    if len(articles) > 5:
        cb_data = f"more_news:{symbol or 'GLOBAL'}"
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("📰 Show 10 More", callback_data=cb_data)
        ]])

    await update.effective_message.reply_html(msg, disable_web_page_preview=True, reply_markup=keyboard)

async def news_more_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    parts = query.data.split(":")
    symbol = parts[1] if parts[1] != "GLOBAL" else None
    display_name = symbol if symbol else "GLOBAL MARKET"
    
    provider = get_synergy_provider()
    news_store = context.application.bot_data.get("news_store")
    data = await provider.get_synergy_data(symbol, news_store=news_store)
    articles = data.get("articles", [])
    
    if len(articles) <= 5:
        return

    msg = f"<b>📰 ═══ MORE NEWS: {display_name} ═══</b>\n\n"
    for a in articles[5:15]:
        msg += format_enriched_article(a)
        
    await context.bot.send_message(
        chat_id=update.effective_chat.id,
        text=msg,
        parse_mode='HTML',
        disable_web_page_preview=True
    )

async def mood_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /mood <symbol>")
        return

    resolver = get_ticker_resolver()
    resolution = await resolver.resolve(context.args[0])
    
    if not resolution["key"]:
        await update.effective_message.reply_text(f"❓ Could not resolve '{context.args[0]}'.")
        return

    actual_symbol = resolution["display"]
    yahoo_ticker = resolution["yf"]
    
    await update.effective_message.reply_text(f"🧘 Checking the mood for {actual_symbol}...")

    provider = get_synergy_provider()
    news_store = context.application.bot_data.get("news_store")
    data = await provider.get_synergy_data(yahoo_ticker, news_store=news_store)
    
    news_scalar = data.get("consensus_score", 0.0)
    tech = data.get("technical", {})
    tech_scalar = 1.0 if tech.get("bullish") else -1.0 if tech.get("price") else 0.0
    
    mood_score = (news_scalar * 0.6) + (tech_scalar * 0.4)
    mood_label = "Bullish" if mood_score > 0.3 else "Bearish" if mood_score < -0.3 else "Neutral"
    mood_emoji = "🚀" if mood_score > 0.3 else "📉" if mood_score < -0.3 else "⚖️"
    
    articles = data.get("articles", [])
    top_signal = "N/A"
    if articles:
        enriched = [a for a in articles if a.get("enriched")]
        if enriched:
            best_a = max(enriched, key=lambda x: abs(x.get("sentiment", {}).get("score", 0)))
            top_signal = best_a.get("title", "N/A")

    msg = (
        f"<b>{mood_emoji} ═══ MARKET MOOD: {actual_symbol} ═══</b>\n\n"
        f"• Verdict: <b>{mood_label}</b> (<code>{mood_score:.2f}</code>)\n"
        f"• Top Signal: <i>{html.escape(top_signal)}</i>\n"
    )
    await update.effective_message.reply_html(msg, disable_web_page_preview=True)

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

        total = int(latest.get("strongBuy", 0)) + int(latest.get("buy", 0)) + int(latest.get("hold", 0)) + int(latest.get("sell", 0)) + int(latest.get("strongSell", 0)) or 1

        msg = (
            f"<b>📊 ═══ ANALYST SENTIMENT: {actual_symbol} ═══</b>\n\n"
            f"✅ Strong Buy:  {int(latest.get('strongBuy', 0))}\n"
            f"🟢 Buy:         {int(latest.get('buy', 0))}\n"
            f"⚖️ Hold:        {int(latest.get('hold', 0))}\n"
            f"🔴 Sell:        {int(latest.get('sell', 0))}\n"
            f"🛑 Strong Sell: {int(latest.get('strongSell', 0))}\n"
        )
        
        provider = get_synergy_provider()
        news_store = context.application.bot_data.get("news_store")
        data = await provider.get_synergy_data(yahoo_ticker, news_store=news_store)
        news_scalar = data.get("consensus_score", 0.0)

        news_label = "Bullish" if news_scalar > 0.3 else "Bearish" if news_scalar < -0.3 else "Neutral"
        news_emoji = "🟢" if news_scalar > 0.3 else "🔴" if news_scalar < -0.3 else "⚖️"
        
        msg += f"\n<b>📰 ═══ NEWS SENTIMENT ═══</b>\n"
        msg += f"{news_emoji} {news_label} (Score: <code>{news_scalar:.2f}</code>)\n"
        
        await update.effective_message.reply_html(msg)
    except Exception as e:
        await update.effective_message.reply_text(f"Sentiment error: {str(e)}")

async def intel_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /intel <symbol>")
        return
    
    resolver = get_ticker_resolver()
    resolution = await resolver.resolve(context.args[0])
    
    if not resolution["key"]:
        await update.effective_message.reply_text(f"❓ Could not resolve '{context.args[0]}'.")
        return

    actual_symbol = resolution["display"]
    yahoo_ticker = resolution["yf"]
    
    await update.effective_message.reply_text(f"🔍 Synthesizing intelligence for {actual_symbol}...")
    
    try:
        provider = get_synergy_provider()
        news_store = context.application.bot_data.get("news_store")
        synergy_data = await provider.get_synergy_data(yahoo_ticker, news_store=news_store)
        news_scalar = synergy_data.get("consensus_score", 0.0)
        
        news_emoji = "🟢" if news_scalar > 0.3 else "🔴" if news_scalar < -0.3 else "⚖️"
        header = f"<b>═══ MARKET INTELLIGENCE: {actual_symbol} ═══</b>\n"
        header += f"Consensus Web Sentiment: {news_emoji} (<code>{news_scalar:.2f}</code>)\n"

        engine = get_intelligence_engine()
        price_store = context.application.bot_data.get("price_store")
        current_metrics = price_store.get_symbol(actual_symbol) or {}
        category = next((cat for cat, syms in CATEGORIES.items() if actual_symbol.upper() in [s.upper() for s in syms]), "General")
        
        now = datetime.now()
        loop = asyncio.get_running_loop()
        historical_data = await loop.run_in_executor(None, get_historical_prices, yahoo_ticker, now - timedelta(days=7), now)
        
        analysis = await engine.synthesize_market_view(actual_symbol, category, current_metrics, historical_data)
        await update.effective_message.reply_html(f"{header}{format_intelligence(analysis)}")
    except Exception as e:
        await update.effective_message.reply_text(f"Error: {str(e)}")

async def analyze_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /analyze <symbol>")
        return
    
    resolver = get_ticker_resolver()
    res = await resolver.resolve(context.args[0])
    if not res["key"]:
        await update.effective_message.reply_text(f"❓ Unknown: {context.args[0]}")
        return

    actual_symbol = res["display"]
    yahoo_ticker = res["yf"]
    
    try:
        now = datetime.now()
        loop = asyncio.get_running_loop()
        hist_data = await loop.run_in_executor(None, get_historical_prices, yahoo_ticker, now - timedelta(days=30), now)
        
        df = pd.DataFrame(hist_data)
        df['date'] = pd.to_datetime(df['date'])
        df = technical.calculate_indicators(df)
        ind = technical.get_latest_indicators(df)
        
        msg = f"<b>📉 ═══ TECHNICAL INDICATORS: {actual_symbol} ═══</b>\n\n"
        msg += f"💰 Price: <code>{ind['price']:.2f}</code>\n"
        msg += f"📊 SMA 20: <code>{ind.get('SMA_20', 0):.2f}</code>\n"
        msg += f"🎯 RSI 14: <code>{ind.get('RSI_14', 0):.2f}</code>\n"
        await update.effective_message.reply_html(msg)
    except Exception as e:
        await update.effective_message.reply_text(f"Error: {str(e)}")

async def vision_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /vision <symbol>")
        return
    
    resolver = get_ticker_resolver()
    res = await resolver.resolve(context.args[0])
    if not res["key"]:
        await update.effective_message.reply_text(f"❓ Unknown: {context.args[0]}")
        return

    actual_symbol = res["display"]
    yahoo_ticker = res["yf"]
    
    await update.effective_message.reply_text(f"👁️ Generating AI analysis for {actual_symbol}...")
    
    try:
        vision_agent = get_vision_agent()
        now = datetime.now()
        loop = asyncio.get_running_loop()
        hist_data = await loop.run_in_executor(None, get_historical_prices, yahoo_ticker, now - timedelta(days=90), now)
        
        df = pd.DataFrame(hist_data)
        df['date'] = pd.to_datetime(df['date'])
        
        _, analysis, image_path = await vision_agent.process_ticker_with_data(actual_symbol, df, ["SMA 20", "Bollinger Bands", "RSI 14"])
        
        if image_path and os.path.exists(image_path):
            with open(image_path, 'rb') as photo:
                themed = format_vision_analysis(analysis)
                caption = f"<b>🧠 AI VISION: {actual_symbol}</b>\n\n{themed}"
                if len(caption) > 1024: caption = caption[:1021] + "..."
                await update.effective_message.reply_photo(photo=photo, caption=caption, parse_mode='HTML')
            os.remove(image_path)
        else:
            await update.effective_message.reply_html(format_vision_analysis(analysis))
    except Exception as e:
        await update.effective_message.reply_text(f"Vision error: {str(e)}")

async def chart_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /chart <symbol>")
        return
    
    resolver = get_ticker_resolver()
    res = await resolver.resolve(context.args[0])
    if not res["key"]:
        await update.effective_message.reply_text(f"❓ Unknown: {context.args[0]}")
        return

    actual_symbol = res["display"]
    yahoo_ticker = res["yf"]
    
    await update.effective_message.reply_text(f"📊 Generating chart for {actual_symbol}...")
    
    try:
        vision_agent = get_vision_agent()
        now = datetime.now()
        loop = asyncio.get_running_loop()
        hist_data = await loop.run_in_executor(None, get_historical_prices, yahoo_ticker, now - timedelta(days=90), now)
        
        df = pd.DataFrame(hist_data)
        df['date'] = pd.to_datetime(df['date'])
        df = technical.calculate_indicators(df)
        
        image_path = await vision_agent.generate_chart_image(actual_symbol, df, ["SMA 20", "Bollinger Bands", "RSI 14"])
        
        if image_path and os.path.exists(image_path):
            with open(image_path, 'rb') as photo:
                await update.effective_message.reply_photo(photo=photo, caption=f"📊 <b>CHART: {actual_symbol}</b>", parse_mode='HTML')
            os.remove(image_path)
    except Exception as e:
        await update.effective_message.reply_text(f"Chart error: {str(e)}")

async def chat_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if len(context.args) < 2:
        await update.effective_message.reply_text("Usage: /chat <symbol> <question>")
        return
    
    resolver = get_ticker_resolver()
    res = await resolver.resolve(context.args[0])
    if not res["key"]:
        await update.effective_message.reply_text(f"❓ Unknown: {context.args[0]}")
        return

    actual_symbol = res["display"]
    query = " ".join(context.args[1:])
    
    await update.effective_message.reply_text(f"💬 Consulting AI about {actual_symbol}...")
    
    try:
        engine = get_intelligence_engine()
        price_store = context.application.bot_data.get("price_store")
        current_metrics = price_store.get_symbol(actual_symbol) or {}
        response = await engine.chat_with_analyst(actual_symbol, query, {"metrics": current_metrics})
        await update.effective_message.reply_html(format_intelligence(response))
    except Exception as e:
        await update.effective_message.reply_text(f"Chat error: {str(e)}")

async def resolve_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /resolve <query>")
        return
    
    resolver = get_ticker_resolver()
    res = await resolver.resolve(" ".join(context.args))
    
    msg = f"<b>🔍 RESOLUTION:</b>\n• Key: <code>{res['key']}</code>\n• Display: <code>{res['display']}</code>\n• Yahoo: <code>{res['yf']}</code>\n• Method: <code>{res['matched_via']}</code>"
    await update.effective_message.reply_html(msg)

async def aliases_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(get_cached_aliases_display(), parse_mode="Markdown")

async def calendar_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /calendar <symbol>")
        return
    resolver = get_ticker_resolver()
    res = await resolver.resolve(context.args[0])
    if not res["key"]: return
    
    try:
        loop = asyncio.get_running_loop()
        cal = await loop.run_in_executor(None, yf_core.get_ticker_calendar, res["yf"])
        if not cal:
            await update.effective_message.reply_text("No calendar data.")
            return
        msg = f"<b>📅 CALENDAR: {res['display']}</b>\n\n📢 Earnings: <code>{cal.get('Earnings Date', 'N/A')}</code>\n💵 Dividend: <code>{cal.get('Dividend Date', 'N/A')}</code>"
        await update.effective_message.reply_html(msg)
    except Exception as e:
        await update.effective_message.reply_text(f"Error: {str(e)}")

async def dividends_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /dividends <symbol>")
        return
    resolver = get_ticker_resolver()
    res = await resolver.resolve(context.args[0])
    if not res["key"]: return
    
    try:
        loop = asyncio.get_running_loop()
        divs = await loop.run_in_executor(None, yf_core.get_ticker_dividends, res["yf"])
        if divs is None or divs.empty:
            await update.effective_message.reply_text("No dividend history.")
            return
        msg = f"<b>💵 DIVIDENDS: {res['display']}</b>\n"
        for date, amt in divs.items():
            msg += f"• <code>{date.strftime('%Y-%m-%d')}</code>: <code>${amt:.4f}</code>\n"
        await update.effective_message.reply_html(msg)
    except Exception as e:
        await update.effective_message.reply_text(f"Error: {str(e)}")

async def movers_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    m_type = context.args[0] if context.args else "gainers"
    try:
        loop = asyncio.get_running_loop()
        quotes = await loop.run_in_executor(None, yf_core.get_top_movers, m_type)
        if not quotes:
            await update.effective_message.reply_text("No data.")
            return
        msg = f"<b>🚀 TOP {m_type.upper()}</b>\n"
        for q in quotes:
            msg += f"<code>{q.get('symbol', '?'):<6}</code> {q.get('regularMarketPrice', 0):.2f}  <code>{q.get('regularMarketChangePercent', 0):+.2f}%</code>\n"
        await update.effective_message.reply_html(msg)
    except Exception as e:
        await update.effective_message.reply_text(f"Error: {str(e)}")
