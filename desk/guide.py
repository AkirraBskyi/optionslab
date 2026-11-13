"""Words of the app: the first-run tour, the Guide tab and the "?" help under every chart.

Every text exists in English and Russian. Texts are Markdown. No logic here except tour_move.
"""
from __future__ import annotations


def tour_move(step, action, n):
    """Next tour step. -1 means the tour is closed; None is treated as the first step."""
    if action == "open":
        return 0
    if action == "close":
        return -1
    step = 0 if step is None else int(step)
    if step < 0:
        return -1
    if action == "next":
        return step + 1 if step + 1 < n else -1
    if action == "back":
        return max(step - 1, 0)
    return step


# ---------- first-run tour ----------

TOUR = [
    {"tab": "market",
     "title": {"en": "Welcome to OptionsLab Desk", "ru": "Добро пожаловать в OptionsLab Desk"},
     "text": {
         "en": "This is a practice desk for options. The money is **virtual** ($100,000), quotes are real "
               "but about 15 minutes late. Nothing here places real orders.\n\n"
               "This panel walks you through the app in a few steps. You can keep clicking in the window "
               "while it is open. Prefer Russian? Press **RU** in the top bar.",
         "ru": "Это тренажёр по опционам. Деньги **виртуальные** ($100 000), котировки настоящие, "
               "но с задержкой около 15 минут. Реальных заявок приложение не отправляет.\n\n"
               "Эта панель за несколько шагов покажет, что где находится. Пока она открыта, окном можно "
               "пользоваться как обычно. Язык подсказок переключается кнопками **EN / RU** вверху."}},
    {"tab": "market",
     "title": {"en": "Step 1 · Pick a stock", "ru": "Шаг 1 · Выбери акцию"},
     "text": {
         "en": "Type a ticker or a company name in the search box at the top (for example `AAPL` or `QQQ`) "
               "and pick it from the list. SPY, the S&P 500 fund, is loaded by default.\n\n"
               "The chart shows the price of the stock. An option is always a bet on this price, "
               "so start by looking at where it has been.",
         "ru": "В поле поиска вверху введи тикер или название компании (например `AAPL` или `QQQ`) "
               "и выбери из списка. По умолчанию открыт SPY — фонд на индекс S&P 500.\n\n"
               "График показывает цену акции. Опцион — это всегда ставка на эту цену, "
               "поэтому сначала посмотри, как она вела себя раньше."}},
    {"tab": "market",
     "title": {"en": "Step 2 · Read the option chain", "ru": "Шаг 2 · Доска опционов"},
     "text": {
         "en": "The table below the chart is the **option chain**: one row per strike, calls on the left, "
               "puts on the right. The yellow line marks the strike closest to the current price.\n\n"
               "**Ask** is what you pay to buy, **Bid** is what you get when you sell. "
               "Click an Ask to buy that option or a Bid to sell it: it is added to your ticket on the "
               "Trade tab. Nothing is bought yet.",
         "ru": "Таблица под графиком — **доска опционов**: одна строка на страйк, слева коллы, справа путы. "
               "Жёлтая линия отмечает страйк, ближайший к текущей цене.\n\n"
               "**Ask** — цена, по которой покупаешь, **Bid** — цена, по которой продаёшь. "
               "Клик по Ask добавляет покупку этого опциона, клик по Bid — продажу. Опцион попадает "
               "в заявку на вкладке Trade, сделки пока нет."}},
    {"tab": "vol",
     "title": {"en": "Step 3 · Look at volatility", "ru": "Шаг 3 · Посмотри на волатильность"},
     "text": {
         "en": "**Implied volatility (IV)** is the price of an option translated into “how big a move the "
               "market expects”. High IV means expensive options.\n\n"
               "Rotate the 3-D surface with the mouse: one axis is the strike, another is the time to "
               "expiry, the height is IV. Below are the same data as flat slices. "
               "Every chart has a **?** under it that explains how to read it.",
         "ru": "**Implied volatility (IV)**, подразумеваемая волатильность, — это цена опциона, "
               "переведённая в «какого движения ждёт рынок». Высокая IV значит дорогие опционы.\n\n"
               "Покрути 3D-поверхность мышкой: одна ось — страйк, другая — срок до экспирации, "
               "высота — IV. Ниже те же данные в виде плоских срезов. "
               "Под каждым графиком есть значок **?** с объяснением, как его читать."}},
    {"tab": "trade",
     "title": {"en": "Step 4 · Build a strategy", "ru": "Шаг 4 · Собери стратегию"},
     "text": {
         "en": "Choose a template (start with **Straddle**, direction **Long**: you buy a call and a put on one strike), "
               "an expiry about a month away, and press **Build**.\n\n"
               "On the right you immediately see what it costs, the most you can lose, and the payoff "
               "chart: your profit for every possible stock price. Change the template and watch the "
               "shape change. Nothing is opened until you press the big button.",
         "ru": "Выбери шаблон (начни со **Straddle**, направление **Long** — покупаешь колл и пут на одном страйке), экспирацию "
               "примерно через месяц и нажми **Build**.\n\n"
               "Справа сразу видно, сколько это стоит, сколько максимум можно потерять, и график "
               "доходности: прибыль при любой цене акции. Поменяй шаблон и посмотри, как меняется форма. "
               "Пока не нажата большая кнопка, ничего не открывается."}},
    {"tab": "trade",
     "title": {"en": "Step 5 · Hedge and open", "ru": "Шаг 5 · Захеджируй и открой"},
     "text": {
         "en": "In block 3 leave **Delta-hedge with shares right away** ticked: the app buys or sells "
               "just enough shares so that small price moves no longer change your result.\n\n"
               "You can also set a re-hedge rule (every N minutes, or when delta drifts too far). "
               "Then press **Open virtual position**.",
         "ru": "В блоке 3 оставь галочку **Delta-hedge with shares right away**: приложение купит или "
               "продаст столько акций, чтобы небольшие движения цены перестали менять результат.\n\n"
               "Можно задать правило повторного хеджа (каждые N минут или когда дельта ушла слишком "
               "далеко). Затем нажми **Open virtual position**."}},
    {"tab": "positions",
     "title": {"en": "Step 6 · Watch the position", "ru": "Шаг 6 · Наблюдай за позицией"},
     "text": {
         "en": "This tab shows every open position. The result is split into **Option P&L**, "
               "**Hedge P&L** and **Costs**, so you can see what actually makes or loses the money.\n\n"
               "Pick a position to see its legs, its payoff chart, and the **hedge chart**: the stock price "
               "with a triangle at every moment you (or the rule) bought or sold shares. "
               "The buttons re-hedge by hand or close the position.",
         "ru": "Здесь все открытые позиции. Результат разбит на **Option P&L** (опционы), "
               "**Hedge P&L** (хедж акциями) и **Costs** (издержки), чтобы было видно, что именно "
               "зарабатывает и что теряет.\n\n"
               "Выбери позицию — появятся её ноги, график доходности и **график хеджа**: цена акции "
               "с треугольником в каждой точке, где ты (или правило) покупал или продавал акции. "
               "Кнопками можно хеджировать вручную и закрыть позицию."}},
    {"tab": "guide",
     "title": {"en": "Step 7 · Where to read more", "ru": "Шаг 7 · Где читать дальше"},
     "text": {
         "en": "The **Guide** tab has two parts: how to use the app, and a short theory of options "
               "written for this app (what a call and a put are, what the greeks mean, why delta hedging "
               "works).\n\n"
               "To see this tour again press **Tour** in the top bar. Good first experiment: open a hedged "
               "long straddle and check in a day which part made money.",
         "ru": "На вкладке **Guide** две части: как пользоваться приложением и короткая теория опционов "
               "под это приложение (что такое колл и пут, что значат греки, почему работает "
               "дельта-хедж).\n\n"
               "Чтобы пройти тур ещё раз, нажми **Тур** вверху. Хороший первый опыт: открой "
               "захеджированный long straddle и через день посмотри, какая часть заработала."}},
]


# ---------- Guide tab: how to use the app ----------

HOWTO = [
    {"title": {"en": "What this app is", "ru": "Что это за приложение"},
     "text": {
         "en": "A practice desk: real option quotes (Yahoo Finance, about 15 minutes late), a virtual "
               "account of $100,000, no real orders. Data refresh once a minute while the US market is "
               "open (15:30–22:00 Warsaw time); outside those hours the numbers stand still.\n\n"
               "Positions are saved on this computer and are still there after a restart.",
         "ru": "Тренажёр: настоящие котировки опционов (Yahoo Finance, задержка около 15 минут), "
               "виртуальный счёт $100 000, реальных заявок нет. Данные обновляются раз в минуту, пока "
               "открыт рынок США (15:30–22:00 по Варшаве); в остальное время цифры стоят.\n\n"
               "Позиции сохраняются на этом компьютере и остаются после перезапуска."}},
    {"title": {"en": "A first trade in five steps", "ru": "Первая сделка за пять шагов"},
     "text": {
         "en": "1. **Market** — pick a ticker in the search box at the top.\n"
               "2. **Trade** — choose a template, an expiry, press **Build**.\n"
               "3. Read the right side: cost, maximum loss, breakevens, payoff chart.\n"
               "4. Keep the hedge box ticked and press **Open virtual position**.\n"
               "5. **Positions** — watch Option P&L against Hedge P&L; re-hedge or close with the buttons.",
         "ru": "1. **Market** — выбери тикер в поиске вверху.\n"
               "2. **Trade** — выбери шаблон, экспирацию, нажми **Build**.\n"
               "3. Прочитай правую часть: стоимость, максимальный убыток, точки безубыточности, "
               "график доходности.\n"
               "4. Оставь галочку хеджа и нажми **Open virtual position**.\n"
               "5. **Positions** — сравнивай Option P&L и Hedge P&L; кнопками хеджируй или закрывай."}},
    {"title": {"en": "The tabs", "ru": "Вкладки"},
     "text": {
         "en": "- **Market** — price chart and the option chain. Click an Ask to buy, a Bid to sell.\n"
               "- **Volatility** — the 3-D implied volatility surface, the smile, the term structure and a "
               "heat map of the chain.\n"
               "- **Trade** — the strategy builder and its payoff before you open anything.\n"
               "- **Positions** — open positions, hedging, the hedge chart, closed positions, the journal "
               "of every trade, and the account reset.\n"
               "- **Guide** — this page.",
         "ru": "- **Market** — график цены и доска опционов. Клик по Ask — купить, по Bid — продать.\n"
               "- **Volatility** — 3D-поверхность волатильности, улыбка, срочная структура и тепловая "
               "карта доски.\n"
               "- **Trade** — конструктор стратегии и её доходность до открытия.\n"
               "- **Positions** — открытые позиции, хедж, график хеджа, закрытые позиции, журнал всех "
               "сделок и сброс счёта.\n"
               "- **Guide** — эта страница."}},
    {"title": {"en": "How trades are priced", "ru": "По каким ценам идут сделки"},
     "text": {
         "en": "Options are bought at the ask and sold at the bid, plus $0.65 per contract. One contract "
               "is 100 shares, so a price of 3.20 costs $320. Shares trade at the last price ± 0.01% and "
               "$0.005 per share. Because of the bid/ask spread a position shows a small loss the moment "
               "it is opened — that is realistic.\n\n"
               "Options that reach expiry are settled in cash at the closing price of that day.",
         "ru": "Опционы покупаются по ask и продаются по bid, плюс $0.65 за контракт. Один контракт — "
               "это 100 акций, то есть цена 3.20 стоит $320. Акции торгуются по последней цене ± 0.01% "
               "и $0.005 за акцию. Из-за спреда между bid и ask позиция сразу после открытия показывает "
               "небольшой минус — так и в жизни.\n\n"
               "Опционы, дожившие до экспирации, рассчитываются деньгами по цене закрытия того дня."}},
    {"title": {"en": "Hedging in the app", "ru": "Хедж в приложении"},
     "text": {
         "en": "Three ways, all on the Positions tab for the selected position:\n\n"
               "- **Buy shares / Sell shares** — by hand, any amount.\n"
               "- **Hedge to delta-neutral** — one click trades exactly the shares needed to bring net "
               "delta to zero.\n"
               "- **Re-hedge rule** — *Every N minutes*, or *When delta leaves a band* (for example when "
               "net delta is more than 10 shares away from zero). The rule runs only while this window is "
               "open and the market is in its regular session.\n\n"
               "Each hedge trade costs a little. Hedging more often keeps the result smoother and costs "
               "more — finding the balance is the whole exercise.",
         "ru": "Три способа, все на вкладке Positions для выбранной позиции:\n\n"
               "- **Buy shares / Sell shares** — вручную, любое количество.\n"
               "- **Hedge to delta-neutral** — одним кликом совершается сделка ровно на столько акций, "
               "чтобы чистая дельта стала нулём.\n"
               "- **Re-hedge rule** — *Every N minutes* (каждые N минут) или *When delta leaves a band* "
               "(когда чистая дельта ушла от нуля больше чем, например, на 10 акций). Правило работает, "
               "только пока окно открыто и идёт основная сессия.\n\n"
               "Каждая сделка хеджа немного стоит. Чем чаще хеджируешь, тем ровнее результат и тем "
               "больше издержки — найти баланс и есть суть упражнения."}},
    {"title": {"en": "What the app does not do", "ru": "Чего приложение не умеет"},
     "text": {
         "en": "- Quotes are delayed and there is no real order book, so fills are simpler than in life.\n"
               "- Volatility is computed without dividends, so calls and puts of one strike can differ "
               "slightly.\n"
               "- Early exercise and assignment of American options are not simulated.\n"
               "- It is an educational tool, not trading advice.",
         "ru": "- Котировки с задержкой, настоящего стакана нет, поэтому исполнение проще, чем в жизни.\n"
               "- Волатильность считается без дивидендов, поэтому у колла и пута одного страйка она "
               "может немного отличаться.\n"
               "- Досрочное исполнение американских опционов не моделируется.\n"
               "- Это учебный инструмент, а не торговый совет."}},
]


# ---------- Guide tab: options in ten minutes ----------

THEORY = [
    {"title": {"en": "1 · What an option is", "ru": "1 · Что такое опцион"},
     "text": {
         "en": "An option is a contract on a stock with three numbers: a **strike** (a fixed price), an "
               "**expiry** (a date) and a **premium** (what the option itself costs).\n\n"
               "- A **call** is the right to *buy* the stock at the strike. It gains when the stock rises.\n"
               "- A **put** is the right to *sell* the stock at the strike. It gains when the stock falls.\n\n"
               "The buyer pays the premium and cannot lose more than that. The seller receives the "
               "premium and takes the risk. One contract covers 100 shares.\n\n"
               "Example: the stock is at $100. A call with strike 105 expiring in a month costs $1.50, "
               "that is $150 per contract. If the stock ends at $110 the call is worth $5 ($500), "
               "profit $350. If it ends below $105 the call is worth nothing, loss $150.",
         "ru": "Опцион — это контракт на акцию с тремя числами: **страйк** (фиксированная цена), "
               "**экспирация** (дата) и **премия** (цена самого опциона).\n\n"
               "- **Колл (call)** — право *купить* акцию по страйку. Зарабатывает, когда акция растёт.\n"
               "- **Пут (put)** — право *продать* акцию по страйку. Зарабатывает, когда акция падает.\n\n"
               "Покупатель платит премию и больше неё потерять не может. Продавец получает премию "
               "и берёт на себя риск. Один контракт — это 100 акций.\n\n"
               "Пример: акция стоит $100. Колл со страйком 105 и сроком месяц стоит $1.50, то есть "
               "$150 за контракт. Если акция закончит на $110, колл стоит $5 ($500), прибыль $350. "
               "Если ниже $105 — колл ничего не стоит, убыток $150."}},
    {"title": {"en": "2 · In, at and out of the money", "ru": "2 · В деньгах, на деньгах, вне денег"},
     "text": {
         "en": "- **In the money (ITM)**: exercising now would pay something. A call with a strike below "
               "the price, a put with a strike above it.\n"
               "- **At the money (ATM)**: strike about equal to the price.\n"
               "- **Out of the money (OTM)**: exercising now pays nothing. The option is only a chance.\n\n"
               "The premium has two parts. **Intrinsic value** is what exercising would pay right now. "
               "**Time value** is everything on top: the price of the chance that things improve before "
               "expiry. Time value is largest at the money and melts to zero at expiry.",
         "ru": "- **В деньгах (ITM)**: если исполнить сейчас, что-то получишь. Колл со страйком ниже "
               "цены, пут со страйком выше.\n"
               "- **На деньгах (ATM)**: страйк примерно равен цене.\n"
               "- **Вне денег (OTM)**: исполнять сейчас бессмысленно. Опцион — только шанс.\n\n"
               "Премия состоит из двух частей. **Внутренняя стоимость** — сколько дало бы исполнение "
               "прямо сейчас. **Временная стоимость** — всё, что сверху: цена шанса, что до экспирации "
               "станет лучше. Она максимальна на деньгах и к экспирации тает до нуля."}},
    {"title": {"en": "3 · The payoff chart", "ru": "3 · График доходности"},
     "text": {
         "en": "The payoff chart answers one question: *if the stock is at price X, how much do I make "
               "or lose?* The solid line is the result at expiry — it is made of straight pieces with "
               "kinks at the strikes. The dashed line is the result today, when options still have time "
               "value, so it is smooth.\n\n"
               "Where the line crosses zero is a **breakeven**. The gap between the dashed and the solid "
               "line is the time value you still own (or still owe).",
         "ru": "График доходности отвечает на один вопрос: *если акция будет стоить X, сколько я "
               "заработаю или потеряю?* Сплошная линия — результат на экспирацию; она состоит из "
               "прямых отрезков с изломами на страйках. Пунктирная — результат сегодня, пока у опционов "
               "ещё есть временная стоимость, поэтому она плавная.\n\n"
               "Точка, где линия пересекает ноль, — **точка безубыточности** (breakeven). Разрыв между "
               "пунктирной и сплошной линией — это временная стоимость, которой ты ещё владеешь "
               "(или которую ещё должен)."}},
    {"title": {"en": "4 · Implied volatility", "ru": "4 · Implied volatility"},
     "text": {
         "en": "Volatility is how much the stock moves, as a percent per year. 20% a year is roughly "
               "1.25% a day (divide by 16).\n\n"
               "Nobody knows future volatility, but an option price contains a guess. **Implied "
               "volatility (IV)** is that guess: the volatility that makes the Black–Scholes formula "
               "give exactly the market price. So IV is just the option price in other units — "
               "high IV = expensive options, low IV = cheap options.\n\n"
               "**Realized volatility** is what the stock actually did afterwards. An option buyer wins "
               "when realized turns out higher than the implied one they paid for; a seller wins when it "
               "turns out lower. On average IV is a bit above realized: that is the seller's pay for risk.",
         "ru": "Волатильность — это размах движений акции в процентах годовых. 20% в год — это "
               "примерно 1,25% в день (делим на 16).\n\n"
               "Будущую волатильность не знает никто, но в цене опциона зашита оценка. **Implied "
               "volatility (IV)**, подразумеваемая волатильность, — это такая волатильность, при "
               "которой формула Блэка–Шоулза даёт ровно рыночную цену. То есть IV — это цена опциона "
               "в других единицах: высокая IV = дорогие опционы, низкая = дешёвые.\n\n"
               "**Реализованная волатильность** — то, как акция двигалась на самом деле. Покупатель "
               "опциона выигрывает, когда реализованная оказалась выше той implied volatility, "
               "за которую он заплатил; продавец — когда ниже. В среднем IV немного выше "
               "реализованной: это плата продавцу за риск."}},
    {"title": {"en": "5 · Smile, skew and term structure", "ru": "5 · Улыбка, перекос и срочная структура"},
     "text": {
         "en": "If Black–Scholes were exactly right, every strike would have the same IV. It does not.\n\n"
               "- **Smile / skew**: IV plotted against the strike. For stocks and indexes it is usually "
               "higher on the left: puts far below the price are expensive, because many people buy "
               "them as crash insurance.\n"
               "- **Term structure**: IV plotted against time to expiry. Normally it rises gently. When "
               "near expiries are above far ones, the market is afraid of something soon (earnings, a "
               "central bank meeting, a sell-off).\n"
               "- The **surface** is both at once.",
         "ru": "Если бы модель Блэка–Шоулза была точной, у всех страйков была бы одна IV. Это не так.\n\n"
               "- **Улыбка / перекос (smile / skew)**: IV по страйкам. У акций и индексов она обычно "
               "выше слева: путы далеко под ценой дорогие, потому что их покупают как страховку от "
               "обвала.\n"
               "- **Срочная структура (term structure)**: IV по срокам. Обычно она плавно растёт. "
               "Если ближние сроки выше дальних, рынок боится чего-то скорого (отчёт, заседание "
               "центробанка, распродажа).\n"
               "- **Поверхность** — это и то и другое сразу."}},
    {"title": {"en": "6 · The greeks", "ru": "6 · Греки"},
     "text": {
         "en": "The greeks say how the option price reacts to each thing that can change.\n\n"
               "- **Delta** — change in price when the stock moves $1. A call has delta from 0 to 1, a put "
               "from −1 to 0; at the money it is about ±0.5. A position with delta +50 behaves right now "
               "like 50 shares.\n"
               "- **Gamma** — how fast delta itself changes. Bought options have positive gamma: delta "
               "grows when the stock rises and shrinks when it falls, which works in your favour.\n"
               "- **Theta** — what the position loses per day just because time passes. This is the price "
               "of owning gamma.\n"
               "- **Vega** — change in price when IV moves by one percentage point.\n\n"
               "Bought options: + gamma, − theta, + vega. Sold options: the opposite.",
         "ru": "Греки показывают, как цена опциона реагирует на каждую вещь, которая может измениться.\n\n"
               "- **Дельта (delta)** — на сколько меняется цена, когда акция сдвинулась на $1. У колла "
               "от 0 до 1, у пута от −1 до 0; на деньгах около ±0,5. Позиция с дельтой +50 ведёт себя "
               "сейчас как 50 акций.\n"
               "- **Гамма (gamma)** — как быстро меняется сама дельта. У купленных опционов гамма "
               "положительная: дельта растёт при росте акции и падает при падении, и это играет "
               "в твою пользу.\n"
               "- **Тета (theta)** — сколько позиция теряет за день просто от течения времени. "
               "Это плата за владение гаммой.\n"
               "- **Вега (vega)** — на сколько меняется цена, когда IV сдвинулась на один процентный "
               "пункт.\n\n"
               "Купленные опционы: + гамма, − тета, + вега. Проданные — наоборот."}},
    {"title": {"en": "7 · Delta hedging", "ru": "7 · Дельта-хедж"},
     "text": {
         "en": "A hedge removes the bet on direction. If your options have delta +52, you **sell 52 "
               "shares**: now a small move of the stock changes nothing. That is being *delta-neutral*.\n\n"
               "It does not last. The stock moves, gamma changes the delta, and you have to trade again:\n\n"
               "- With **bought** options you end up selling shares after a rise and buying after a fall "
               "— selling high and buying low. Each round earns a little. This is called gamma scalping. "
               "Against it stands theta: every day the options lose time value.\n"
               "- With **sold** options it is the mirror image: you collect theta every day and lose a "
               "little on each re-hedge.\n\n"
               "The final result of a hedged position is therefore a contest: **how much the stock really "
               "moved against how much movement was paid for in IV**. Direction no longer matters. "
               "That is why the Positions tab splits the result into Option P&L and Hedge P&L.",
         "ru": "Хедж убирает ставку на направление. Если у твоих опционов дельта +52, ты **продаёшь "
               "52 акции**: теперь небольшое движение цены ничего не меняет. Это и есть "
               "*дельта-нейтральная* позиция.\n\n"
               "Надолго её не хватает. Акция двигается, гамма меняет дельту, и нужно торговать снова:\n\n"
               "- С **купленными** опционами получается, что после роста ты продаёшь акции, а после "
               "падения покупаешь — продаёшь дорого и покупаешь дёшево. Каждый круг приносит немного "
               "денег. Это называется гамма-скальпинг. Против него работает тета: опционы каждый день "
               "теряют временную стоимость.\n"
               "- С **проданными** опционами всё зеркально: каждый день получаешь тету и немного "
               "теряешь на каждом перехеджировании.\n\n"
               "Итог захеджированной позиции — это спор: **насколько акция двигалась на самом деле "
               "против того, сколько движения было оплачено в IV**. Направление уже неважно. "
               "Поэтому вкладка Positions делит результат на Option P&L и Hedge P&L."}},
    {"title": {"en": "8 · The strategies in the builder", "ru": "8 · Стратегии из конструктора"},
     "text": {
         "en": "- **Long call / long put** — a bet on direction with a limited loss (the premium).\n"
               "- **Straddle** — a call and a put on one strike. Bought, it wins from a big move either "
               "way and loses the premium if nothing happens. Sold, the opposite.\n"
               "- **Strangle** — the same with two different out-of-the-money strikes: cheaper, needs a "
               "bigger move.\n"
               "- **Vertical spread** — buy one option and sell another further away. Cheaper than a "
               "single option, but the profit is capped.\n\n"
               "Good experiments: a hedged long straddle against a hedged short straddle on the same "
               "day; the same straddle with a re-hedge every 15 minutes against a wide delta band.",
         "ru": "- **Long call / long put** — ставка на направление с ограниченным убытком (премия).\n"
               "- **Straddle (стрэддл)** — колл и пут на одном страйке. Купленный выигрывает от "
               "сильного движения в любую сторону и теряет премию, если ничего не произошло. "
               "Проданный — наоборот.\n"
               "- **Strangle (стрэнгл)** — то же самое с двумя разными страйками вне денег: дешевле, "
               "но движение нужно больше.\n"
               "- **Vertical spread (вертикальный спред)** — один опцион купить, другой подальше "
               "продать. Дешевле одиночного опциона, но прибыль ограничена.\n\n"
               "Хорошие опыты: захеджированный long straddle против захеджированного short straddle "
               "в один день; один и тот же стрэддл с перехеджем каждые 15 минут против широкого "
               "коридора по дельте."}},
    {"title": {"en": "9 · Words you will meet", "ru": "9 · Словарик"},
     "text": {
         "en": "- **Bid / Ask** — the best price to sell at / to buy at. The gap is the spread.\n"
               "- **Mid** — halfway between bid and ask.\n"
               "- **Volume** — contracts traded today. **Open interest (OI)** — contracts that exist now.\n"
               "- **DTE** — days to expiry.\n"
               "- **Leg** — one option inside a strategy.\n"
               "- **P&L** — profit and loss.\n"
               "- **Long / short** — bought / sold.",
         "ru": "- **Bid / Ask** — лучшая цена, по которой можно продать / купить. Разница — спред.\n"
               "- **Mid** — середина между bid и ask.\n"
               "- **Volume** — сколько контрактов сторговано сегодня. **Open interest (OI)** — сколько "
               "контрактов существует сейчас.\n"
               "- **DTE** — дней до экспирации.\n"
               "- **Leg (нога)** — один опцион внутри стратегии.\n"
               "- **P&L** — прибыль и убыток.\n"
               "- **Long / short** — куплено / продано."}},
]


# ---------- "?" help under every chart and table ----------

HELP = {
    "price": {
        "en": "**What it is.** The daily price of the stock: each candle is one day (green — closed "
              "higher than it opened, red — lower). The yellow line is the average of the last 20 days.\n\n"
              "**How to use it.** Switch the period with the buttons above. Look at how large the usual "
              "daily and monthly moves are: an option only pays if the move is bigger than the one already "
              "in its price.",
        "ru": "**Что это.** Дневная цена акции: каждая свеча — один день (зелёная — закрылась выше "
              "открытия, красная — ниже). Жёлтая линия — среднее за последние 20 дней.\n\n"
              "**Как пользоваться.** Период переключается кнопками сверху. Смотри, какого размера обычные "
              "движения за день и за месяц: опцион приносит деньги, только если движение больше того, "
              "что уже заложено в его цену."},
    "chain": {
        "en": "**What it is.** Every option of the chosen expiry. One row is one strike; calls on the "
              "left, puts on the right. The yellow line is the strike nearest to the current price.\n\n"
              "- **Bid / Ask** — you sell at the bid and buy at the ask (per share; multiply by 100).\n"
              "- **IV %** — implied volatility: how expensive the option is.\n"
              "- **Delta** — how much the option moves when the stock moves $1; also roughly the chance "
              "it ends in the money.\n"
              "- **Volume / OI** — traded today / contracts open. Low numbers mean wide spreads.\n\n"
              "**How to use it.** Click an **Ask** to buy that option, a **Bid** to sell it. It lands in "
              "the ticket on the Trade tab.",
        "ru": "**Что это.** Все опционы выбранной экспирации. Строка — один страйк; слева коллы, справа "
              "путы. Жёлтая линия — страйк, ближайший к текущей цене.\n\n"
              "- **Bid / Ask** — продаёшь по bid, покупаешь по ask (цена за одну акцию; умножай на 100).\n"
              "- **IV %** — подразумеваемая волатильность: насколько опцион дорогой.\n"
              "- **Delta** — на сколько сдвинется опцион при движении акции на $1; заодно примерная "
              "вероятность, что он окажется в деньгах.\n"
              "- **Volume / OI** — сторговано сегодня / открыто контрактов. Маленькие числа означают "
              "широкий спред.\n\n"
              "**Как пользоваться.** Клик по **Ask** — купить этот опцион, по **Bid** — продать. "
              "Он попадёт в заявку на вкладке Trade."},
    "surface": {
        "en": "**What it is.** Implied volatility of every option at once. One horizontal axis is the "
              "strike, the other is days to expiry, the height and colour are IV in percent. Higher = "
              "the market pays more for options there.\n\n"
              "**How to read it.** A slope that rises toward low strikes is the *skew*: crash protection "
              "is expensive. A ridge at short expiries means the market expects something soon. A flat "
              "calm sheet means no particular fear.\n\n"
              "**How to use it.** Drag to rotate, scroll to zoom, hover for exact numbers. Compare a calm "
              "ETF (SPY) with a single stock before its earnings report. Built from out-of-the-money "
              "options; expiries under a week and very wide quotes are left out.",
        "ru": "**Что это.** Подразумеваемая волатильность всех опционов сразу. Одна горизонтальная ось — "
              "страйк, другая — дни до экспирации, высота и цвет — IV в процентах. Чем выше, тем дороже "
              "рынок оценивает опционы в этом месте.\n\n"
              "**Как читать.** Подъём в сторону низких страйков — это *перекос (skew)*: защита от обвала "
              "стоит дорого. Гребень на коротких сроках значит, что рынок ждёт чего-то скоро. Ровный "
              "спокойный лист — особого страха нет.\n\n"
              "**Как пользоваться.** Тяни мышкой, чтобы крутить, колесом приближай, наводи курсор для "
              "точных чисел. Сравни спокойный фонд (SPY) с отдельной акцией перед отчётом. Поверхность "
              "строится по опционам вне денег; сроки меньше недели и очень широкие котировки не входят."},
    "smile": {
        "en": "**What it is.** One slice of the surface: implied volatility by strike, one line per "
              "expiry. The dotted vertical line is the current price.\n\n"
              "**How to read it.** If the lines were flat, all strikes would be equally expensive. "
              "Usually the left side is higher (puts below the price cost more — the *skew*). A "
              "U-shape, a real *smile*, means the market fears a big move in either direction.\n\n"
              "**How to use it.** It shows which strikes are relatively expensive. Selling the high part "
              "and buying the low part is the idea behind spreads.",
        "ru": "**Что это.** Срез поверхности: подразумеваемая волатильность по страйкам, одна линия на "
              "экспирацию. Пунктирная вертикаль — текущая цена.\n\n"
              "**Как читать.** Если бы линии были ровными, все страйки стоили бы одинаково дорого. "
              "Обычно левая часть выше (путы под ценой дороже — это *перекос*). Форма буквы U, "
              "настоящая *улыбка*, значит, что рынок боится сильного движения в любую сторону.\n\n"
              "**Как пользоваться.** Видно, какие страйки относительно дорогие. Продать дорогую часть "
              "и купить дешёвую — идея, на которой построены спреды."},
    "term": {
        "en": "**What it is.** Implied volatility of at-the-money options by days to expiry: how the "
              "expected size of moves depends on the horizon.\n\n"
              "**How to read it.** A line rising to the right is the normal, calm state. A line falling "
              "to the right (near expiries more expensive than far ones) means stress or an event close "
              "ahead.\n\n"
              "**How to use it.** It helps to choose an expiry: a bump at one date usually marks an "
              "earnings report or a central bank meeting inside that period.",
        "ru": "**Что это.** Подразумеваемая волатильность опционов на деньгах по срокам: как ожидаемый "
              "размах движений зависит от горизонта.\n\n"
              "**Как читать.** Линия, растущая вправо, — обычное спокойное состояние. Линия, падающая "
              "вправо (ближние сроки дороже дальних), — стресс или близкое событие.\n\n"
              "**Как пользоваться.** Помогает выбрать экспирацию: бугор на одной дате обычно означает "
              "отчёт или заседание центробанка внутри этого срока."},
    "heat": {
        "en": "**What it is.** A map of the whole chain: strikes across, expiries down, colour = the "
              "chosen number (open interest, today's volume, or the bid/ask spread). The dotted line is "
              "the current price. This is not a real order book — free data has no market depth.\n\n"
              "**How to read it.** Bright spots in open interest are strikes where many contracts sit; "
              "prices often slow down near them. Bright volume shows where people trade today. A bright "
              "spread means expensive entry and exit.\n\n"
              "**How to use it.** Before trading an option check that it is not in a dark, illiquid "
              "corner with a wide spread.",
        "ru": "**Что это.** Карта всей доски: по горизонтали страйки, по вертикали экспирации, цвет — "
              "выбранное число (открытый интерес, объём за сегодня или спред bid/ask). Пунктир — "
              "текущая цена. Это не настоящий стакан: в бесплатных данных нет глубины рынка.\n\n"
              "**Как читать.** Яркие пятна открытого интереса — страйки, где стоит много контрактов; "
              "цена возле них часто притормаживает. Яркий объём показывает, где торгуют сегодня. "
              "Яркий спред значит дорогой вход и выход.\n\n"
              "**Как пользоваться.** Перед сделкой проверь, что опцион не в тёмном неликвидном углу "
              "с широким спредом."},
    "builder": {
        "en": "**What it is.** Ready-made strategies. Pick a template, a direction (Long = you buy it, "
              "Short = you sell it), an expiry and the number of contracts, then press **Build**.\n\n"
              "**Wing distance** is used by strangles and spreads: how far from the current price, in "
              "percent, the second strike is placed.\n\n"
              "**Tip.** Start with one contract and an expiry 3–6 weeks away: short enough to see time "
              "decay, long enough not to be a lottery ticket.",
        "ru": "**Что это.** Готовые стратегии. Выбери шаблон, направление (Long — покупаешь, Short — "
              "продаёшь), экспирацию и число контрактов, затем нажми **Build**.\n\n"
              "**Wing distance** нужен стрэнглам и спредам: на сколько процентов от текущей цены "
              "отстоит второй страйк.\n\n"
              "**Совет.** Начинай с одного контракта и экспирации через 3–6 недель: достаточно близко, "
              "чтобы увидеть временной распад, и достаточно далеко, чтобы это не было лотереей."},
    "legs": {
        "en": "**What it is.** Your ticket: every option of the strategy is a *leg*. **Buy** legs cost "
              "money, **Sell** legs bring money in and add risk.\n\n"
              "**How to use it.** Change Side or Qty right in the table, remove a leg with ×. Add any "
              "option by clicking its Bid or Ask on the Market tab. The payoff on the right redraws "
              "after every change.",
        "ru": "**Что это.** Твоя заявка: каждый опцион стратегии — это *нога (leg)*. Ноги **Buy** стоят "
              "денег, ноги **Sell** приносят деньги и добавляют риск.\n\n"
              "**Как пользоваться.** Side и Qty меняются прямо в таблице, нога удаляется крестиком. "
              "Любой опцион добавляется кликом по его Bid или Ask на вкладке Market. График справа "
              "перерисовывается после каждого изменения."},
    "hedge_open": {
        "en": "**Delta-hedge right away** trades shares at the moment of opening so that the position "
              "starts delta-neutral: small moves of the stock stop changing the result.\n\n"
              "**Re-hedge rule** keeps it that way automatically:\n"
              "- *Every N minutes* — back to neutral on a timer.\n"
              "- *When delta leaves a band* — only when net delta drifts more than N shares from zero.\n\n"
              "Frequent hedging = smoother result, higher costs. The rule works only while the window is "
              "open and the market is in its regular session.",
        "ru": "**Delta-hedge right away** в момент открытия совершает сделку акциями, чтобы позиция "
              "стартовала дельта-нейтральной: небольшие движения акции перестают менять результат.\n\n"
              "**Re-hedge rule** поддерживает это автоматически:\n"
              "- *Every N minutes* — возврат в ноль по таймеру.\n"
              "- *When delta leaves a band* — только когда чистая дельта ушла от нуля больше чем на "
              "N акций.\n\n"
              "Частый хедж = ровнее результат, выше издержки. Правило работает, только пока окно "
              "открыто и идёт основная сессия."},
    "payoff": {
        "en": "**What it is.** Profit or loss of the strategy for every possible stock price. Blue solid "
              "line — at expiry. Yellow dashed line — today, at the current implied volatility. Green "
              "area is profit, red area is loss.\n\n"
              "**Marks.** *now* — the current price. *breakeven* — where the result at expiry crosses "
              "zero. *strike* — the strikes of your legs, where the blue line bends.\n\n"
              "**How to read it.** The gap between yellow and blue is time value: for bought options the "
              "yellow line sinks to the blue one day by day (theta). The slope of the yellow line at "
              "*now* is your delta; its curvature is gamma.\n\n"
              "The numbers above: **Cost to open** — cash you pay (“credit” = you receive it). **Max "
              "loss / profit** — within the chart range. **Delta** in shares, **Theta** in dollars per "
              "day, **Vega** in dollars per 1 point of IV.",
        "ru": "**Что это.** Прибыль или убыток стратегии при любой цене акции. Синяя сплошная линия — "
              "на экспирацию. Жёлтая пунктирная — сегодня, при текущей подразумеваемой волатильности. "
              "Зелёная область — прибыль, красная — убыток.\n\n"
              "**Отметки.** *now* — текущая цена. *breakeven* — где результат на экспирацию пересекает "
              "ноль. *strike* — страйки твоих ног, в них синяя линия ломается.\n\n"
              "**Как читать.** Разрыв между жёлтой и синей — временная стоимость: у купленных опционов "
              "жёлтая линия день за днём опускается к синей (тета). Наклон жёлтой линии в точке *now* — "
              "это твоя дельта, её изгиб — гамма.\n\n"
              "Числа сверху: **Cost to open** — сколько денег платишь («credit» = получаешь). **Max "
              "loss / profit** — в пределах графика. **Delta** в акциях, **Theta** в долларах в день, "
              "**Vega** в долларах на 1 пункт IV."},
    "positions": {
        "en": "**What it is.** Every open position, marked at current quotes.\n\n"
              "- **Option P&L** — result of the options alone.\n"
              "- **Hedge P&L** — result of the shares bought or sold as a hedge.\n"
              "- **Costs** — commissions and spread paid so far.\n"
              "- **Total P&L** = Option + Hedge − Costs.\n"
              "- **Option delta / Hedge shares / Net delta** — in shares. Net delta near zero means the "
              "position is hedged.\n"
              "- **Gamma** — how many shares the delta changes per $1 move. **Theta / day** — dollars "
              "lost or earned per day from time. **Vega / 1%** — dollars per 1 point of IV.\n\n"
              "**How to use it.** In a hedged position Option P&L and Hedge P&L usually have opposite "
              "signs; what matters is the sum.",
        "ru": "**Что это.** Все открытые позиции, оценённые по текущим котировкам.\n\n"
              "- **Option P&L** — результат одних опционов.\n"
              "- **Hedge P&L** — результат акций, купленных или проданных для хеджа.\n"
              "- **Costs** — комиссии и спред, уплаченные на этот момент.\n"
              "- **Total P&L** = Option + Hedge − Costs.\n"
              "- **Option delta / Hedge shares / Net delta** — в акциях. Net delta около нуля значит, "
              "что позиция захеджирована.\n"
              "- **Gamma** — на сколько акций меняется дельта при движении на $1. **Theta / day** — "
              "сколько долларов в день уходит или приходит от времени. **Vega / 1%** — долларов на "
              "1 пункт IV.\n\n"
              "**Как пользоваться.** В захеджированной позиции Option P&L и Hedge P&L обычно разного "
              "знака; важна их сумма."},
    "selected": {
        "en": "**What it is.** The legs of the selected position (entry price, price now, result of "
              "each) and the hedge controls.\n\n"
              "- **Buy shares / Sell shares** — trade the number typed in *Shares*.\n"
              "- **Hedge to delta-neutral** — trades exactly what is needed to make Net delta zero.\n"
              "- **Save rule** — store the re-hedge rule chosen above the button.\n"
              "- **Close position** — sells bought options at the bid, buys back sold ones at the ask "
              "and flattens the shares.\n\n"
              "**Tip.** If Option delta is +52, being neutral means holding −52 hedge shares.",
        "ru": "**Что это.** Ноги выбранной позиции (цена входа, цена сейчас, результат каждой) "
              "и управление хеджем.\n\n"
              "- **Buy shares / Sell shares** — сделка на число акций из поля *Shares*.\n"
              "- **Hedge to delta-neutral** — сделка ровно на столько, чтобы Net delta стала нулём.\n"
              "- **Save rule** — сохранить правило перехеджа, выбранное над кнопкой.\n"
              "- **Close position** — купленные опционы продаются по bid, проданные откупаются по ask, "
              "акции закрываются.\n\n"
              "**Совет.** Если Option delta равна +52, нейтральная позиция — это −52 акции в хедже."},
    "pos_payoff": {
        "en": "**What it is.** The same payoff chart as on the Trade tab, but for the live position: it "
              "includes the shares you hold as a hedge and all costs paid so far.\n\n"
              "**How to read it.** A hedged long straddle looks like a bowl with *now* near the bottom "
              "of the yellow line: flat around the current price (delta-neutral), rising on both sides "
              "(gamma). After the stock moves, the bowl is no longer centred — that is the moment to "
              "re-hedge.",
        "ru": "**Что это.** Тот же график доходности, что на вкладке Trade, но для живой позиции: "
              "в него входят акции хеджа и все уплаченные издержки.\n\n"
              "**Как читать.** Захеджированный long straddle выглядит как чаша, и *now* стоит возле дна "
              "жёлтой линии: вокруг текущей цены линия плоская (дельта-нейтрально), по обе стороны "
              "растёт (гамма). Когда акция сдвинулась, чаша уже не по центру — это и есть момент "
              "для перехеджа."},
    "hedge_chart": {
        "en": "**What it is.** The stock price since the position was opened, with every hedge trade "
              "marked. Green triangle up — shares were bought, red triangle down — shares were sold. "
              "The vertical line is the moment the position was opened; dotted horizontal lines are your "
              "strikes. The lower panel shows how many shares the hedge holds over time.\n\n"
              "**How to read it.** With bought options the red triangles should sit higher than the "
              "green ones: you sell after rises and buy after falls, and each such pair is a small "
              "profit (gamma scalping). With sold options it is the other way round, and each pair is a "
              "small loss paid for the theta you collect.\n\n"
              "**How to use it.** Hover a triangle for the size, price and reason (open, manual, rule). "
              "Many triangles close together mean the rule hedges too often and costs add up.",
        "ru": "**Что это.** Цена акции с момента открытия позиции, на которой отмечена каждая сделка "
              "хеджа. Зелёный треугольник вверх — акции куплены, красный вниз — проданы. Вертикальная "
              "линия — момент открытия позиции, пунктирные горизонтали — твои страйки. Нижняя панель "
              "показывает, сколько акций держит хедж в каждый момент.\n\n"
              "**Как читать.** С купленными опционами красные треугольники должны стоять выше зелёных: "
              "ты продаёшь после роста и покупаешь после падения, и каждая такая пара — небольшая "
              "прибыль (гамма-скальпинг). С проданными опционами наоборот, и каждая пара — небольшой "
              "убыток, плата за получаемую тету.\n\n"
              "**Как пользоваться.** Наведи курсор на треугольник: увидишь объём, цену и причину "
              "(open — при открытии, manual — вручную, rule — по правилу). Много треугольников подряд "
              "значит, что правило хеджирует слишком часто и издержки копятся."},
    "pnl_bars": {
        "en": "**What it is.** The result of the selected position split into its parts: options, "
              "hedge, costs, and the total.\n\n"
              "**How to read it.** For a hedged long straddle on a day with big swings: Options may be "
              "negative (time decay), Hedge positive (gamma scalping). If the swings were smaller than "
              "the IV you paid for, the hedge will not cover the decay. Costs are always negative and "
              "grow with every re-hedge.",
        "ru": "**Что это.** Результат выбранной позиции по частям: опционы, хедж, издержки и итог.\n\n"
              "**Как читать.** У захеджированного long straddle в день с сильными колебаниями: "
              "Options может быть в минусе (временной распад), Hedge в плюсе (гамма-скальпинг). "
              "Если колебания оказались меньше, чем заложено в оплаченной IV, хедж распад не покроет. "
              "Costs всегда в минусе и растут с каждым перехеджем."},
    "closed": {
        "en": "**What it is.** Positions that were closed by you or expired, with their final result "
              "split the same way: options, hedge, costs.\n\n"
              "**How to use it.** This is your record of experiments. Give positions clear names when "
              "you open them (for example “straddle, hedge every 15 min”) so the comparison is easy later.",
        "ru": "**Что это.** Позиции, которые ты закрыл или которые истекли, с итоговым результатом "
              "в той же разбивке: опционы, хедж, издержки.\n\n"
              "**Как пользоваться.** Это твой журнал опытов. Давай позициям понятные имена при открытии "
              "(например «straddle, hedge every 15 min»), чтобы потом было легко сравнивать."},
    "journal": {
        "en": "**What it is.** Every single trade, newest first: options and shares, with quantity, "
              "price, cost and reason.\n\n"
              "**Why column.** *open* / *close* — opening and closing a position; *manual* — your own "
              "hedge trade; *rule* — the automatic rule; *expiry* — settlement of an expired "
              "option.",
        "ru": "**Что это.** Все сделки по одной, новые сверху: опционы и акции, с количеством, ценой, "
              "издержками и причиной.\n\n"
              "**Колонка Why.** *open* / *close* — открытие и закрытие позиции; *manual* — твоя ручная "
              "сделка хеджа; *rule* — автоматическое правило; *expiry* — расчёт истёкшего "
              "опциона."},
    "account": {
        "en": "**What it is.** The virtual account. **Reset account** deletes all positions and history "
              "and starts again with the amount typed on the left.\n\n"
              "In the top bar: **Equity** — what the account is worth now (cash plus positions at "
              "current prices). **Cash** — free money; selling shares short or options adds cash, which "
              "is why it can be above Equity.",
        "ru": "**Что это.** Виртуальный счёт. **Reset account** удаляет все позиции и историю "
              "и начинает заново с суммой из поля слева.\n\n"
              "В верхней строке: **Equity** — сколько счёт стоит сейчас (деньги плюс позиции по текущим "
              "ценам). **Cash** — свободные деньги; продажа акций в шорт или продажа опционов добавляет "
              "деньги, поэтому Cash может быть больше Equity."},
}

# Which help text sits under which chart.
GRAPH_HELP = {
    "price-fig": "price", "surface-fig": "surface", "smile-fig": "smile", "term-fig": "term",
    "heat-fig": "heat", "payoff-fig": "payoff", "pos-payoff-fig": "pos_payoff",
    "hedge-fig": "hedge_chart", "pnl-fig": "pnl_bars",
}
