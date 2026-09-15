# Email Digest — отчет за пощата 3 пъти дневно

Приложение, което чете два Gmail акаунта, приоритизира писма от Азбуки /
образователни сайтове, резюмира съдържанието им (включително линковете
вътре, дори ако са на английски — превежда на български), и веднъж дневно
напомня за писма, които чакат твой отговор, с чернова на предложение.

Работи локално/на свой сървър през `cron`. Не е свързано с Claude connectors
— използва directно Gmail API с твои собствени credentials.

## 1. Изисквания

```bash
cd email-digest
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## 2. Google Cloud — OAuth credentials (за всеки от двата акаунта)

1. Отиди на https://console.cloud.google.com/ и създай (или избери) проект.
2. **APIs & Services → Library** → включи **Gmail API**.
3. **APIs & Services → OAuth consent screen** → тип "External", добави своя
   имейл като тестов потребител (test user) — стига за личен акаунт, не е
   нужно да минава Google review.
4. **APIs & Services → Credentials → Create Credentials → OAuth client ID**
   → тип **Desktop app**.
5. Изтегли JSON файла. Направи го два пъти (или ползвай същия OAuth client
   за двата акаунта — работи, само token файловете ще са различни).

## 3. Настройка на config.yaml

```bash
cp config.example.yaml config.yaml
mkdir -p state
```

Редактирай `config.yaml`:
- Постави своите два имейл адреса.
- Копирай изтеглените credentials JSON файлове в `state/` с имената,
  посочени в `credentials_file`.
- Провери/добави домейни в `priority_senders` и `educational_domains`
  (по подразбиране включва azbuki.bg, mon.bg и др.).
- По желание — Anthropic API ключ (`anthropic_api_key` в config.yaml или
  environment variable `ANTHROPIC_API_KEY`) за по-качествени резюмета и
  превод от английски. Без ключ приложението пак работи, но резюметата са
  по-семпли (първите изречения) и не превежда автоматично.

## 4. Първо пускане (ръчно, за OAuth съгласие)

```bash
python digest.py --dry-run
```

При първо пускане за всеки акаунт ще се отвори браузър да влезеш с Google
и да разрешиш достъп (readonly + send). След това се създава `token_*.json`
в `state/` и следващите пускания минават автоматично, без браузър — важно
за cron.

> Ако пускаш на сървър без графичен браузър: направи първото пускане
> локално на компютъра си (за да генерираш `token_*.json` файловете),
> после качи `state/*_token.json` на сървъра.

## 5. Тестово изпращане

```bash
python digest.py            # изпраща реален отчет на report_recipient
python digest.py --dry-run  # само записва HTML файл в state/, не изпраща
```

## 6. Автоматизация с cron (3 пъти дневно + 1 напомняне)

```bash
crontab -e
```

Добави (пример за 08:00, 13:00, 19:00 — само сутрешното пускане включва
напомнянето за чакащи отговор писма):

```cron
0 8 * * * cd /път/до/Mil/email-digest && venv/bin/python digest.py --reply-reminder >> state/cron.log 2>&1
0 13 * * * cd /път/до/Mil/email-digest && venv/bin/python digest.py >> state/cron.log 2>&1
0 19 * * * cd /път/до/Mil/email-digest && venv/bin/python digest.py >> state/cron.log 2>&1
```

## Как работи приоритизацията

- Писмо е **приоритетно**, ако подателят е от домейн в `priority_senders`
  (напр. azbuki.bg) или от домейн/с ключови думи в `educational_domains` /
  `educational_keywords`.
- Всеки линк в писмото се отваря, заглавието/текстът се проверяват срещу
  същите списъци — ако е образователен, се маркира и резюмира на български
  (с превод, ако е на английски — изисква Anthropic ключ за качествен
  превод; без ключ линкът пак се маркира, но резюмето е по-грубо).
- Писмо се маркира като **очакващо отговор**, ако съдържа фрази от
  `reply_expected_keywords` или директен въпрос в кратък текст. Веднъж
  засечено, остава в списъка (файл `state/pending_replies.json`), докато:
  - не изпратиш отговор в нишката (проверява се през Gmail API), или
  - не изтече `reply_reminder_max_age_days` (по подразбиране 14 дни).

## Алтернатива без код

Ако не искаш да поддържаш скрипт и cron: Claude/claude.ai има вграден
Gmail connector (Settings → Connectors → Gmail) — свързваш акаунт(и) и в
обикновен чат можеш да molиш Claude периодично (през Tasks/планирани
съобщения) да провери пощата ти. Ограничение: за два отделни Gmail
акаунта обикновено трябват две отделни свързвания/сесии, и няма толкова
фина настройка на приоритизация като тук.

## Поверителност

`config.yaml`, `state/*credentials*.json`, `state/*token*.json` и
`state/pending_replies.json` са в `.gitignore` — никога не се качват в
git хранилището. Пази ги само локално.
