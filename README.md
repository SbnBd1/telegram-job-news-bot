# Fontenay সকালের অ্যালার্ট বট + ড্যাশবোর্ড

প্রতিদিন সকালে GitHub Actions নিজে চালু হয়ে Fontenay-sous-Bois / Val-de-Marne / কাছের এলাকার নতুন চাকরি আর জরুরি ফ্রেঞ্চ খবর খোঁজে, Telegram-এ পাঠায়, আর এই ড্যাশবোর্ড আপডেট করে।

## কী কী করে
- চাকরি: হোটেল রিসেপশন, রেস্টোরেশন, সুপারমার্কেট ক্যাশ/লিব্র-সার্ভিস, পলিভালেন্ট — Fontenay, Vincennes, Montreuil, Nogent, Champigny, Rosny, Créteil, Paris
- খবর: préfecture/ANEF, CAF, CPAM, France Travail, RER A/transport, mairie, logement, impôts
- একই খবর দুবার পাঠায় না (data/seen.json দিয়ে মনে রাখে)
- ড্যাশবোর্ড: `docs/index.html` — GitHub Pages থেকে দেখা যাবে, শেষ ১২০টি

কোনো পয়সা লাগে না: GitHub Actions + GitHub Pages ফ্রি। Python-এর বাইরের কোনো প্যাকেজ লাগে না।

## ১) Telegram বট বানান (একবার, ২ মিনিট)
1. Telegram অ্যাপে **@BotFather** খুলুন → `/newbot` → বটের নাম দিন (যেমন: Shab Morning Alert) → username দিন (শেষে `bot` থাকতে হবে)।
2. BotFather একটা লম্বা **token** দেবে। এটা কাউকে দেবেন না।
3. আপনার নতুন বটকে খুলে **Start** চাপুন, একটা যেকোনো মেসেজ পাঠান (যেমন `hi`)। এটা না করলে বট মেসেজ পাঠাতে পারবে না।
4. Chat ID বের করতে: ব্রাউজারে খুলুন — `https://api.telegram.org/bot<TOKEN>/getUpdates`
   সেখানে `"chat":{"id": 123456789}` দেখবেন। ওই সংখ্যাটাই আপনার **chat id**।

## ২) GitHub Secrets-এ token ও chat id দিন (গোপন জায়গায়)
Repo → **Settings → Secrets and variables → Actions → New repository secret**:
- `TELEGRAM_BOT_TOKEN` = BotFather-এর token
- `TELEGRAM_CHAT_ID` = উপরের সংখ্যাটা

token কোডে বা README-তে কখনো লিখবেন না।

## ৩) ড্যাশবোর্ড চালু করুন (GitHub Pages)
Repo → **Settings → Pages → Source: Deploy from a branch → branch `main`, folder `/docs`** → Save।
তারপর ঠিকানা হবে: `https://SbnBd1.github.io/telegram-job-news-bot/`

## ৪) প্রথমবার পরীক্ষা
Repo → **Actions → Daily Job and News Alert → Run workflow**।
- Telegram-এ সকালের মেসেজ আসলে সব ঠিক।
- Actions-এর log-এ `Telegram sent.` দেখবেন। Secrets না থাকলে `message printed only` দেখাবে — মানে বট কাজ করছে, শুধু Telegram সেটআপ বাকি।

প্রতিদিন সকাল ~07:30 (Paris সময়) নিজে চলবে। GitHub মাঝে মাঝে কয়েক মিনিট দেরি করতে পারে।

## নিজের কম্পিউটারে পরীক্ষা
```
python bot/alert_bot.py --dry-run          # আসল RSS থেকে, মেসেজ না পাঠিয়ে
python bot/alert_bot.py --sample --dry-run # নমুনা দিয়ে পরীক্ষা (example.org লিংক)
```
দ্বিতীয়বার `--sample` চালালে `new=0` দেখাবে — মানে duplicate আটকায়।

## ফিড বদলাতে চাইলে
`bot/alert_bot.py`-এর উপরে `FEEDS` তালিকায় Google News সার্চ বদলালেই নতুন বিষয় আসবে।

## সতর্কতা
- ফিড থেকে আসা শিরোনাম/লিংক যাচাই করে তবেই আবেদন করুন; সব জব পোস্টিং সত্যি কিনা বট নিশ্চিত করতে পারে না।
- Job/news শুধু খুঁজে পাঠায় — কোনো চাকরিতে নিজে আবেদন করে না।
- Repo public হলে সকালে schedule ৬০ দিন কোনো activity না থাকলে GitHub বন্ধ করতে পারে; বট রোজ data আপডেট commit করে বলে সাধারণত চালু থাকে। মাসে একবার Actions ট্যাবে চলছে কিনা দেখে নিন।

## ফাইল
- `.github/workflows/daily-alert.yml` — রোজের schedule
- `bot/alert_bot.py` — RSS খোঁজা + Telegram পাঠানো
- `docs/index.html` + `docs/data.json` — ড্যাশবোর্ড
- `data/seen.json` — কোনগুলো পাঠানো হয়েছে
