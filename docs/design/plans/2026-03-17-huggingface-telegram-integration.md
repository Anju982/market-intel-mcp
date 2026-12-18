> **Historical document.** Written before the feature was built and not maintained since. Module paths and behaviour may have changed; see [docs/architecture.md](../../architecture.md) and the code for current state.

# Hugging Face Telegram Integration Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Integrate Hugging Face NLP features (Sentiment Analysis and Categorization) into the Telegram bot to provide real-time news enrichment.

**Architecture:** On-the-fly enrichment of news data in the `telegram_bot.py` handlers using `NLPService`.

**Tech Stack:** Python, `python-telegram-bot`, `huggingface-hub`, `asyncio`.

---

### Task 1: Update News Command with Enrichment

**Files:**
- Modify: `app/bot/telegram_bot.py`

- [ ] **Step 1: Import NLPService**
Add `from app.core.nlp_service import NLPService` at the top of the file.

- [ ] **Step 2: Update `news_command` to enrich news**

```python
async def news_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # --- existing code to get articles ---
    # ...
    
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
```

- [ ] **Step 3: Commit changes**
```bash
git add app/bot/telegram_bot.py
git commit -m "feat: enrich /news command with NLP sentiment and categorization"
```
---

### Task 2: Update Sentiment Command with News Summary

**Files:**
- Modify: `app/bot/telegram_bot.py`

- [ ] **Step 1: Update `sentiment_command` for news sentiment**

```python
async def sentiment_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # --- existing code to get analyst sentiment ---
    # ...
    
    # News Sentiment
    loop = asyncio.get_running_loop()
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
```

- [ ] **Step 2: Commit changes**
```bash
git add app/bot/telegram_bot.py
git commit -m "feat: add news sentiment summary to /sentiment command"
```
---

### Task 3: Implement /mood Command

**Files:**
- Modify: `app/bot/telegram_bot.py`
- Modify: `app/services/main.py`

- [ ] **Step 1: Add the `/mood` command handler**
In `app/services/main.py` (or wherever handlers are registered):
`application.add_handler(CommandHandler("mood", mood_command))`

- [ ] **Step 2: Implement `mood_command`**
```python
import pandas as pd
from datetime import datetime, timedelta
import html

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

    # 1. News Scalar
    loop = asyncio.get_running_loop()
    articles = await loop.run_in_executor(None, yf_core.get_ticker_news, yahoo_ticker)
    news_scalar = 0.0
    top_signal_headline = "N/A"
    top_signal_score = 0.0

    if articles:
        nlp_service = NLPService()
        tasks = [nlp_service.get_sentiment(a.get("title", "")) for a in articles[:3]]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        scalars = []
        for i, r in enumerate(results):
            if isinstance(r, dict):
                label = r.get("label")
                score = r.get("score", 0.0)
                mapped_score = 0.0
                if label == 'positive': mapped_score = 1.0 * score
                elif label == 'negative': mapped_score = -1.0 * score
                
                if abs(mapped_score) > abs(top_signal_score):
                    top_signal_score = mapped_score
                    top_signal_headline = articles[i].get("title", "N/A")

                scalars.append(mapped_score)
        
        if scalars:
            news_scalar = sum(scalars) / len(scalars)

    # 2. Technical Scalar
    now = datetime.now()
    hist_data = await loop.run_in_executor(None, get_historical_prices, yahoo_ticker, now - timedelta(days=30), now)
    technical_scalar = 0.0
    if hist_data:
        df = pd.DataFrame(hist_data)
        df = technical.calculate_indicators(df)
        latest = technical.get_latest_indicators(df)
        if latest.get('price') and latest.get('SMA_20'):
            technical_scalar = 1.0 if latest['price'] > latest['SMA_20'] else -1.0
            
    # 3. Mood Score
    mood_score = (news_scalar * 0.6) + (technical_scalar * 0.4)
    mood_label = "Bullish" if mood_score > 0.3 else "Bearish" if mood_score < -0.3 else "Neutral"
    mood_emoji = "🚀" if mood_score > 0.3 else "📉" if mood_score < -0.3 else "⚖️"
    
    msg = (
        f"<b>{mood_emoji} ═══ MARKET MOOD: {actual_symbol} ═══</b>\n\n"
        f"• Verdict: <b>{mood_label}</b> (<code>{mood_score:.2f}</code>)\n"
        f"• Top Signal: <i>{html.escape(top_signal_headline)}</i>\n"
    )
    await update.effective_message.reply_html(msg, disable_web_page_preview=True)

```
- [ ] **Step 3: Commit changes**
```bash
git add app/bot/telegram_bot.py app/services/main.py
git commit -m "feat: implement /mood command for aggregated sentiment"
```
