# Bradford: proposal, demos and a working booking bot

A commercial proposal with live demos, made for the Bradford beauty studio in Minsk (45 Gurskogo St): manicure and pedicure while you watch a film. The demos are concepts. They were made without the business's involvement.

Live: https://guzerchuk.site/demo/bradford/

| Path | What it is |
| --- | --- |
| `public/index.html` | Commercial proposal (КП): what we see, the offer, embedded demos, price, timeline |
| `public/bot/` | Web emulator of the Telegram booking bot: service, master, day, slot, film/genre, wishes, contact, reminder, reschedule, review and loyalty, admin view |
| `public/site/` | One-page business card site: film signature, coffee, sterile tools, prices, ratings, map, booking buttons |
| `public/insta/` | Instagram Direct automation emulator (generic `index.html`, Bradford data in `brand.js`) |
| `public/tokens.css` | Shared design tokens (beige/powder, dusty rose accent, Cormorant Garamond + Manrope) |
| `public/img/` | Stock photos from Wikimedia Commons; see `img/CREDITS.txt` for licenses |
| `bot/` | The real Telegram bot: Python 3.11 + aiogram 3 + SQLite, pytest suite, Docker. See `bot/README.md` (Russian) |
| `SHOWCASE.md` | 2-minute demo script and questions for the owner (Russian) |

The web pages are static HTML/CSS/JS with no build step:

```bash
cd public && python3 -m http.server 8080
```

Deploy the pages with `cd .. && ./deploy.sh bradford`. The bot is not deployed: it needs a token from @BotFather (see `bot/README.md`).

Author: Dmitry Guzerchuk, [guzerchuk.site](https://guzerchuk.site), [@guzerchuk](https://t.me/guzerchuk)
