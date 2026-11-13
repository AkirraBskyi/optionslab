# OptionsLab — спецификация v1

Публичный учебно-исследовательский проект: веб-приложение (Streamlit) для изучения
дельта-хеджирования опционов. Интерфейс, код, README и коммиты — на английском.
Этот файл — рабочая спека на русском.

## Цель

Показать, откуда берётся P&L дельта-хеджированной опционной позиции
(заложенная vs реализованная волатильность), на искусственных траекториях
и на реальной истории SPY. Не инструмент для реальной торговли.

## Решения (согласованы с пользователем 13.11.2026)

- Актив: SPY. Дневные данные.
- Режимы v1: Simulator (GBM) и History (реальные цены SPY, цена опциона по
  Блэку–Шоулзу, IV = VIX/100). Живой демо-счёт — вне v1.
- Позиции: long/short × call/put/straddle.
- Экспирация: переключатель `single` (одна сделка до экспирации) / `rolling`
  (после экспирации в тот же день открывается следующий опцион).
- Ре-хедж: `time` (каждые N торговых дней, по умолчанию 1) или `band`
  (когда |дельта портфеля| превышает порог, в акциях на контракт).
- Опцион по умолчанию: ATM, 30 календарных дней; страйк задаётся как
  moneyness K/S (1.00 = ATM), срок — в днях.
- Размер: контракты × 100 акций. Дробные акции в хедже разрешены.
- Издержки (настраиваемые, по умолчанию не нулевые):
  акция — комиссия $0.005/акц. + полуспред 1 б.п.;
  опцион — полуспред 1% от цены + $0.65 за контракт.
- Ставка r и дивидендная доходность q — константы (по умолчанию 4% и 1.3%).
  Свободный кэш начисляется по r.

## Модули

```
optionslab/
  bs.py       цена и греки Блэка–Шоулза (с дивидендной доходностью q)
  engine.py   движок хеджирования по одной траектории
  sim.py      генерация GBM-траекторий, пакетный прогон, статистика
  data.py     загрузка и кэш SPY/VIX (yfinance), снимок данных в репозитории
app.py        Streamlit-интерфейс
tests/        pytest
data/         snapshot CSV (в git) + cache/ (вне git)
```

### bs.py

`price(S, K, T, r, sigma, kind, q=0.0)`, `delta`, `gamma`, `vega`, `theta`.
`kind` ∈ {"call", "put"}. Аргументы — скаляры или numpy-массивы (broadcast).
T в годах. Vega — на 1.00 волатильности, theta — в год.

Краевые случаи:
- `T <= 0`: цена = внутренняя стоимость; delta колла = 1 при S > K, 0 при S < K,
  0.5 при S == K (пут: −1 / 0 / −0.5); gamma = vega = theta = 0.
- `sigma <= 0` при T > 0: детерминированный предел (форвард против страйка),
  без деления на ноль, без NaN.
- `S <= 0` или `K <= 0` → `ValueError`. Неизвестный `kind` → `ValueError`.

### engine.py

`run_hedge(spot, iv, config, dates=None) -> HedgeResult`

- `spot`: 1-D массив цен закрытия, `iv`: скаляр или массив той же длины.
- `dates`: если даны — время до экспирации считается по календарным дням/365;
  если нет — шаг = 1 торговый день = 1/252 года.
- На шаге t используются только `spot[:t+1]` и `iv[:t+1]`. Сделки исполняются
  по цене закрытия t (± издержки). Заглядывания вперёд нет.
- Экспирация: в первый бар, где оставшееся время ≤ 0, опцион рассчитывается по
  внутренней стоимости, хедж закрывается. В `rolling` в тот же бар открывается
  новый опцион (страйк от текущей цены). В `single` прогон заканчивается.
- В `rolling`, если экспирация пришлась на последний бар данных, новый опцион
  не открывается (его пришлось бы сразу закрыть); `truncated=False`.
- Если данные кончились раньше экспирации — позиция закрывается по модельной
  цене последнего бара, в результате флаг `truncated=True`.
- `HedgeResult`: DataFrame по барам (spot, iv, option_value, delta, gamma,
  hedge_shares, cash, equity, pnl), список сделок, итоги (total_pnl,
  option_pnl, hedge_pnl, costs, n_rehedges, truncated).
- Тождество учёта: `equity = cash + option_value*pos + hedge_shares*spot`,
  `pnl[t] = equity[t] − equity[0 до сделок]`; сумма по компонентам сходится
  с `total_pnl` до 1e-6.
- Ошибки: пустой/с NaN/неположительный `spot` → `ValueError`; длина `iv` не
  совпадает → `ValueError`; меньше 2 баров → `ValueError`.

### sim.py

`gbm_paths(s0, mu, sigma, n_days, n_paths, seed)` → массив (n_paths, n_days+1).
`run_simulation(config, sim_params)` → P&L по каждой траектории + сводка
(mean, median, std, доля прибыльных, 5%/95% квантили, худший/лучший).
Один и тот же seed → идентичный результат.

### data.py

`load_history(start, end)` → DataFrame [date, spy_close, vix_close].
Порядок источников: кэш на диске → yfinance → снимок из репозитория.
Нет сети и нет снимка на запрошенный диапазон → `DataUnavailableError` с
понятным текстом. Пропуски VIX — forward-fill не более 3 дней, иначе строка
отбрасывается. Никаких будущих значений в прошлое.

### app.py

Вкладки: Simulator, History, Methodology (формулы, допущения, ограничения).
Графики (plotly): цена акции с отметками ре-хеджа; цена опциона и дельта;
кривая P&L с разложением option / hedge / costs; гистограмма P&L (Simulator).
Ошибки данных показываются сообщением, приложение не падает.
На вкладке History — явная пометка, что цена опциона модельная.

## Этапы и критерии приёмки

1. **bs.py** — готово, когда: эталон Hull (S=42, K=40, r=10%, σ=20%, T=0.5:
   call 4.76, put 0.81); паритет колл-пут; греки совпадают с численными
   производными; краевые случаи не дают NaN.
2. **engine.py** — готово, когда: без издержек на мелком шаге P&L лонг-опциона
   с хеджем ≈ Σ ½·Γ·S²·(σ_real² − σ_impl²)·dt; short = −long без издержек;
   издержки только уменьшают P&L; тест на look-ahead (изменение будущих цен не
   меняет прошлые строки результата); тождество учёта; rolling открывает
   новый опцион в день экспирации.
3. **sim.py** — готово, когда: при σ_real = σ_impl и нулевых издержках средний
   P&L ≈ 0 (в пределах 3 стандартных ошибок); σ_real > σ_impl → лонг в плюсе;
   воспроизводимость по seed.
4. **data.py** — готово, когда: работает от снимка без сети (сеть в тестах
   замокана); понятная ошибка при отсутствии данных; прогон History на снимке
   воспроизводим.
5. **app.py** — готово, когда: `streamlit run app.py` стартует, оба режима
   отрабатывают по кнопке (smoke-тест через `streamlit.testing.AppTest`).
6. **Публикация** — README (EN) со скриншотами и выводами, GitHub Actions с
   тестами, заметка FINDINGS.md, деплой на Streamlit Community Cloud.
   Публикация на GitHub и деплой — только после подтверждения пользователя.

## Ограничения (писать и в приложении)

- История: цена опциона модельная (BS + VIX), без улыбки волатильности и
  реальных котировок; VIX усредняет много страйков и обычно выше ATM-волатильности,
  поэтому результат продавца опционов завышен.
- Дневной шаг: внутридневной хедж не моделируется.
- Американское исполнение и дискретные дивиденды не учитываются.

---

# v2 — настольное приложение (сделано 13.11.2026)

Запрос пользователя 13.11.2026: приложение-окно на ноутбук, чтобы во время торгов
наблюдать рынок опционов, открывать виртуальные позиции, хеджировать и понимать,
что работает и почему. Браузерная версия v1 остаётся как есть.

## Решения (согласованы 13.11.2026)

- Данные: бесплатные, Yahoo Finance, задержка ~15 минут. Платный поток не берём.
- Book map: настоящего стакана по опционам нет — вместо него тепловая карта доски
  (страйк × срок; цвет — объём, открытый интерес или спред bid/ask).
- Объём: всё сразу, одним релизом (ниже — порядок сборки внутри него).

## Что входит

1. Поиск тикера (акции и фонды США), график цены базового актива.
2. Доска опционов: все сроки и страйки, bid/ask, объём, открытый интерес, IV, греки.
3. 3D-поверхность Implied Volatility (страйк × срок × IV), вращается мышкой;
   срезы: улыбка по одному сроку, срочная структура по одному страйку.
4. Тепловая карта доски (замена book map).
5. Графики доходности позиции: на экспирацию и на сегодня, плюс греки позиции.
6. Виртуальный счёт: открыть/закрыть опцион по текущей котировке (покупка по ask,
   продажа по bid), хедж акцией вручную или по правилу (time/band из v1);
   сохраняется между запусками.
7. Таблица позиций: по каждой — отдельно P&L опциона, P&L хеджа, издержки, греки;
   итог по счёту и журнал сделок.
8. Автообновление во время торгов США (15:30–22:00 по Варшаве); вне торгов —
   последние данные с пометкой времени.

## Открытые вопросы (задать перед стартом)

- Вид окна и стек: предложение — отдельное окно Windows с запуском по ярлыку,
  графики на Plotly (3D уже есть в зависимостях). Решает исполнитель.
- Краевые случаи для опроса: нет сети / Yahoo не отвечает; тикер без опционов;
  нулевой bid или пустая котировка (IV не считается); экспирация открытой позиции,
  пока приложение закрыто; хедж по правилу, когда приложение не запущено;
  начальный размер виртуального счёта и можно ли уходить в минус.
- IV считать самим из середины bid/ask (нужен решатель в bs.py) или брать из Yahoo.

## Решения (согласованы 14.11.2026)

- Виртуальный счёт: старт $100 000, сумма меняется в настройках, счёт можно сбросить.
  Сделка, после которой кэш < 0, отклоняется. Модели маржи нет.
- Автохедж по правилу работает только при открытом приложении и открытом рынке.
  При запуске приложение показывает текущую дельту; задним числом не торгует.
- Позиция = стратегия: несколько опционных ног + свой хедж акцией.
  Шаблоны: call, put, straddle, strangle, vertical spread; ноги можно набрать вручную.
- Стек (решение исполнителя): Dash + Plotly, окно через pywebview, запуск `desk.bat`.
- IV считаем сами из середины bid/ask (`bs.implied_vol`); IV Yahoo хранится рядом
  как `iv_yahoo`. Нет bid/ask или цена вне границ арбитража → IV = NaN.
- Исполнение опционов: покупка по ask, продажа по bid, + $0.65 за контракт.
  Акция: spot ± 1 б.п. + $0.005/акц. Множитель контракта 100.
- Экспирация: нога рассчитывается деньгами по внутренней стоимости от цены закрытия
  базового актива в день экспирации (поставки акций нет). Когда рассчитаны все ноги,
  хедж закрывается по той же цене. Если приложение было закрыто — расчёт происходит
  при следующем запуске; нет цены закрытия — нога ждёт.

## Модули v2

### bs.py — `implied_vol(price, S, K, T, r, kind, q=0.0) -> float`
Скаляры. NaN, если T <= 0, price не число, price <= нижней границы
(дисконтированная внутренняя стоимость форварда) или >= верхней (S·e^{-qT} для
колла, K·e^{-rT} для пута). Поиск корня на [1e-4, 5.0]; вне диапазона — NaN.

### chain.py
- `ChainError` (база), `ChainUnavailableError` (сеть/Yahoo), `NoOptionsError`
  (у тикера нет опционов или тикер не найден).
- `clean_chain(raw, spot, asof, r=0.04, q=0.0) -> DataFrame` — чистая функция.
  `raw`: столбцы contract, kind, expiry (date), strike, bid, ask, last, volume,
  open_interest, iv_yahoo. Результат добавляет: `mid` ((bid+ask)/2, если bid > 0 и
  ask >= bid, иначе NaN), `spread_pct` ((ask−bid)/mid), `dte` (календарных дней от
  asof.date()), `T` (dte/365, минимум 0.5/365 для dte == 0), `iv`, `delta`, `gamma`,
  `vega`, `theta`. NaN в volume/open_interest → 0. Строки с strike <= 0 или
  expiry < даты asof отбрасываются. Сортировка expiry, strike, kind.
- `ChainSnapshot` (dataclass): symbol, spot, asof (datetime, UTC), market_state,
  quotes (DataFrame).
- `load_chain(symbol, max_expiries=12, fetch=None, r=0.04, q=0.0) -> ChainSnapshot`.
  `fetch(symbol, max_expiries) -> (raw, spot, asof, market_state)`; по умолчанию
  `fetch_yahoo`. Пустой raw → `NoOptionsError`; исключение сети →
  `ChainUnavailableError` с понятным текстом.
- `search_tickers(query, fetch=None, limit=8) -> list[dict(symbol, name, type)]` —
  только EQUITY и ETF; пустой запрос → []; ошибка сети → [].

### surface.py
- `otm_quotes(quotes, spot)` — путы со strike < spot, коллы со strike >= spot,
  только строки с конечной iv.
- `iv_grid(quotes, spot, moneyness=(0.8, 1.2)) -> (strikes, expiries, z)` —
  z формы (len(expiries), len(strikes)), NaN где котировки нет; по OTM-опционам.
- `heat_grid(quotes, metric, kind) -> (strikes, expiries, z)`; metric ∈
  {"volume", "open_interest", "spread_pct"}, kind ∈ {"call", "put", "both"}
  (both: сумма для volume/open_interest, среднее для spread_pct).
  Неизвестный metric/kind → ValueError.
- `smile(quotes, spot, expiry) -> DataFrame[strike, iv]`,
  `term_structure(quotes, spot) -> DataFrame[expiry, dte, iv]` (IV ближайшего к
  spot OTM-страйка на каждый срок).

### portfolio.py
- Ошибки: `PortfolioError` (база), `QuoteError`, `InsufficientFundsError`,
  `AccountFileError`.
- `Fees(option_per_contract=0.65, stock_per_share=0.005, stock_half_spread_bps=1.0)`.
- `Leg`: contract, kind, strike, expiry (ISO-строка), qty (контракты, знак =
  long/short), entry_price, exit_price (None, пока открыта).
- `Position`: id, symbol, name, legs, hedge_shares, option_cash, hedge_cash, costs,
  status ("open" | "closed" | "expired"), opened_at, closed_at, hedge_rule
  (None | {"type": "time", "every_minutes": N} | {"type": "band", "band": акций}),
  last_hedge_at.
- `Account`: start_cash, cash, positions, trades (журнал: time, position_id, symbol,
  instrument "option"|"stock", contract, qty, price, cost, reason), fees.
- `new_account(start_cash=100_000.0, fees=None)`.
- `open_position(account, symbol, legs, quotes, now, name=None, hedge_rule=None)`,
  `legs` = [(contract, qty), ...]. Покупка по ask, продажа по bid. `QuoteError`:
  контракта нет в quotes; ask не число или <= 0 при покупке; bid не число или <= 0
  при продаже. `ValueError`: пустой список, qty == 0, дубли контракта.
  `InsufficientFundsError`: кэш после сделки < 0 (счёт не меняется).
- `hedge_trade(account, pos_id, shares, spot, now, reason="manual")` — знак =
  купить/продать; кэш < 0 → `InsufficientFundsError`.
- `option_delta(position, quotes)` — Σ qty·100·delta по открытым ногам; delta NaN →
  `QuoteError`. `hedge_to_neutral(account, pos_id, quotes, spot, now, reason)` —
  сделка на −(option_delta + hedge_shares); |сделка| < 1e-9 → сделки нет.
- `auto_hedge(account, snapshots, now) -> list[trade]`, `snapshots` =
  {symbol: ChainSnapshot}. Правило time: прошло >= every_minutes с last_hedge_at
  (или с opened_at); band: |чистая дельта| > band. Позиции без правила, без
  снимка или с QuoteError пропускаются.
- `close_position(account, pos_id, quotes, spot, now)` — длинные ноги по bid
  (bid == 0 допустим, NaN → `QuoteError`), короткие по ask (должен быть > 0),
  хедж в ноль, status "closed".
- `settle_expired(account, closes, today, now) -> list[pos_id]`, `closes` =
  {symbol: Series цен закрытия с индексом-датой}. Нога с expiry < today
  рассчитывается по закрытию дня экспирации; нет этой даты в closes — ждёт.
- `mark(account, snapshots) -> DataFrame` по открытым позициям: option_value
  (по mid; mid NaN → last, флаг stale), option_pnl (= option_cash + option_value),
  hedge_pnl (= hedge_cash + hedge_shares·spot), costs, total_pnl, delta, net_delta,
  gamma, vega, theta. Нет снимка по тикеру → позиция с NaN и stale=True.
- `summary(account, snapshots) -> dict`: cash, equity, total_pnl, realized_pnl.
- Тождество: `equity = cash + Σ option_value + Σ hedge_shares·spot` и
  `equity − start_cash = Σ total_pnl` по всем позициям (до 1e-6).
- `payoff_curve(position, spot_grid, quotes=None, at="expiry", now=None, r=0.04,
  q=0.0, include_hedge=True)` — P&L позиции на сетке цен: "expiry" — на ближайшую
  экспирацию (более дальние ноги по BS с их iv), "now" — по BS с текущими iv.
- `save(account, path)` / `load(path)` — JSON, запись через временный файл;
  битый файл → `AccountFileError`; после save→load счёт идентичен.

### desk/ — окно приложения
`desk/app.py` (Dash, `build_app(store_path, fetch=None)`), `desk/figures.py`
(Plotly-фигуры из чистых данных), `desktop.py` (сервер + окно pywebview), `desk.bat`.
Экраны: Market (поиск, график цены, доска), Volatility (3D-поверхность, улыбка,
срочная структура, тепловая карта), Trade (конструктор стратегии + payoff),
Positions (таблица, детали, хедж, журнал, настройки счёта). Обновление раз в 60 с.
Ошибки данных — сообщением на экране, приложение не падает.

## Порядок сборки

A. `bs.implied_vol`. Готово, когда: price → implied_vol возвращает исходную σ
   (сетка S/K/T/kind), NaN на границах.
B. `chain.py`. Готово, когда: tests/test_chain.py зелёные без сети.
C. `surface.py`. Готово, когда: tests/test_surface.py зелёные.
D. `portfolio.py`. Готово, когда: tests/test_portfolio.py зелёные, включая
   тождество учёта и неизменность счёта при отклонённой сделке.
E. Окно: figures + app + desktop. Готово, когда: smoke-тесты колбэков зелёные и
   окно открывается по `desk.bat`.
F. Приёмка: все тесты зелёные, ручной прогон на живых данных.

## v2.1 — гайд, тур и подсказки в окне (сделано 13.11.2026)

Запрос пользователя: гайд по приложению и короткая теория опционов прямо в окне;
текст-подсказка при входе; отметки сделок хеджа на графике; больше деталей на графиках;
знак «?» под каждым графиком с объяснением.

- `desk/guide.py` — все тексты на EN и RU: `TOUR` (шаги тура), `HOWTO`, `THEORY`
  (вкладка Guide), `HELP` (подсказки «?»), `GRAPH_HELP` (график → подсказка),
  `tour_move(step, action, n)` (−1 = тур закрыт).
- Окно: вкладка Guide; плавающая панель тура (при первом входе открыта, шаг хранится
  в localStorage, кнопка Tour открывает заново, окно под ней остаётся рабочим);
  переключатель EN/RU (запоминается); `help_box(key)` под каждым графиком и таблицей.
- `figures.hedge_figure(track, trades, strikes)` — цена с момента открытия позиции,
  треугольники покупок/продаж акций, момент открытия, страйки; снизу — акции в хедже.
- `figures.pnl_bars_figure` — результат по частям: опционы, хедж, издержки, итог.
- `payoff_figure(..., strikes=)` — зоны прибыли/убытка и страйки; `price_figure` — средняя 20 дней.
- `Desk.track(pos_id)` (внутридневные цены, кэш 60 с, пустая таблица при ошибке),
  `Desk.position_trades(pos_id)`.

Готово, когда: tests/test_guide.py и новые тесты figures/state зелёные; у каждого
графика есть подсказка на двух языках; ручной прогон на живых данных без ошибок.
