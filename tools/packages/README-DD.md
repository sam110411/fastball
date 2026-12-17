# Diamond Dynasty on Fastball

Fastball's local packages server, with show26-pc's Diamond Dynasty server added. The game logs in to it as for Road
to the Show's packages, and its Diamond Dynasty requests are answered on your PC: a team of your own, cards, packs,
Stubs, programs, Conquest, Showdown, Mini Seasons, Moments and Diamond Quest, all offline. Ranked, Battle Royale,
Events, Co-op and Play vs Friend stay unavailable (the game says so itself).

## Install

In the Fastball setup, tick **Add Diamond Dynasty offline**. On an installed game: **Diamond Dynasty, Add** in the
setup window, or `--diamond-dynasty` on the setup's command line. It:

- adds the Road to the Show packages server (`packages\` and `MLB_OFFLINE_PACKAGES=1` in `mlb.cfg`), which Diamond
  Dynasty runs on. With the packages on, Road to the Show's equipment is earned from packs;
- puts `MLB_DIAMOND_DYNASTY=1` in `mlb.cfg`;
- downloads MLB The Show 26's public card list (mlb26.theshow.com), one picture per card (cards.theshow.com) and the
  equipment and unlockables lists, into `packages\content\`. The first time takes about half an hour, the pictures
  most of it. A later setup run, an update or a repair keeps them and fetches only what is missing.

A download that fails doesn't stop the setup: Diamond Dynasty works with the install's own Live cards and whatever
was fetched. Run the setup again, or `fetch-cards.bat` / `fetch-cosmetics.bat` in `packages\`, to fetch the rest.

## Settings

In the game: **F1, Diamond Dynasty**. Each applies after a restart (the server reads `mlb.cfg` when the game starts).

| Setting | Default | |
|---|---|---|
| Diamond Dynasty offline (`MLB_DIAMOND_DYNASTY`) | on (setup) | off: Diamond Dynasty can't be reached, as before |
| Max Stubs (`MLB_DD_MAX_STUBS`) | off | the wallet always shows 9,999,999 Stubs and buying never lowers it |
| Unlock all cards (`MLB_DD_UNLOCK_ALL_CARDS`) | off | any card can go in a squad without owning it |
| Unlock all stadiums (`MLB_DD_UNLOCK_ALL_STADIUMS`) | on | every stadium can be picked for Diamond Dynasty games |
| Unlock all equipment and unlockables (`MLB_DD_UNLOCK_ALL_COSMETICS`) | on | every bat skin, pair of socks, icon and banner in the game files is owned |

Two more, for testing, only in `mlb.cfg`: `MLB_DD_SHORT_QUEST_GAMES=1` (Diamond Quest stadium games last one inning)
and `MLB_DD_TRACE=1` (every request and reply saved in `profile\offline-packages\dd-trace\`).

Fixed: Fast Play presentation (as the game sets it), no card animations (without their art layers the game shows
those cards zoomed), rosters put in the game's cache and never downloaded.

## What's in it

- **Cards**: the disc's Live cards from the install's roster files, plus every card on the public list whose player
  is on the roster (Legends, Flashbacks, program cards). The Live cards use the website's Live picture.
- **Team equipment**: every bat skin and pair of socks, with names, pictures and rarity from theshow.com where it has
  them (readable names from the file names otherwise). A bat skin shows on every player; socks show on the players
  who wear Stance socks.
- **Player gear**: each player wears his own batting gloves, wristbands, sleeves, elbow guard, eye black and socks.
  His fielding glove, shoes and glasses aren't in what the game reads for Diamond Dynasty players.

## Known limitations

- The squad editor's comparison panel shows the pitcher rows (0s) for hitters, and the Build tab's rating boxes stay
  blank: both are filled by the game's own code from data not found yet.
- Captains, Player Updates and level-up popups aren't served.
- A few bat skins have no picture. Audio unlockables aren't there.

## FAQ

**Does this connect to SDS's servers or the Marketplace?**
No. The game talks only to the small server on your own PC. With the packages on, Fastball points every one of The
Show's server names at 127.0.0.1 and refuses connections to anything else, so nothing the game sends leaves your PC.
There is no Marketplace: no buying or selling between players and no market prices. The only time anything is
downloaded is the setup's step, which fetches the public card list and pictures from the mlb26.theshow.com and
cards.theshow.com websites, the same pages anyone can open in a browser, with no login.

**What modes work?**
Play vs CPU, Conquest, Showdown, Mini Seasons, Moments, Diamond Quest and the programs, with packs, the Show Shop,
Exchanges and Stubs.

**Does it use or touch my real MLB The Show account?**
No. There is no sign-in: the game logs in to the local server as "OfflinePlayer". Nothing is read from or written to
an online account, and progress here never shows up on a console or the other way round.

**Do I need an internet connection to play?**
Only for the setup's downloads. After that Diamond Dynasty plays fully offline.

**Why do Ranked, Battle Royale, Events and Co-op say I need Nintendo Switch Online?**
Those are online modes against other players. The game checks for an online membership before it starts them,
doesn't find one, and says so; you stay on the Play tab. They can't be played here.

**Can I play against a friend?**
No. Play vs Friend finds no friends list, and there is no online play.

**Where is my team saved? Will an update or repair wipe it?**
In `<install>\profile\offline-packages\dd-state.json`. Updates and repairs leave it alone, and so does turning
Diamond Dynasty off. Back up that file (or the whole `profile` folder) before trying anything risky.

**How do I get Max Stubs or unlock all cards?**
F1, Diamond Dynasty, then restart the game. Until your build has that tab, add `MLB_DD_MAX_STUBS=1` or
`MLB_DD_UNLOCK_ALL_CARDS=1` to `<install>\mlb.cfg`. Turning Max Stubs off again brings back the Stubs you earned.

**Why did my Road to the Show equipment get locked?**
Diamond Dynasty runs on the Road to the Show packages server, and with the packages on, RTTS equipment is earned
from packs like online. Removing Diamond Dynasty and the packages in the setup unlocks it again.

**Why do some cards show a silhouette, or some bat skins have no picture?**
A card shows a silhouette when the website has no picture for it or its download failed; run `fetch-cards.bat` in
`packages\` to fetch what's missing. A few bat skins have no picture in the game files or on the website at all.

**How do I get new cards?**
Run `fetch-cards.bat` (cards and pictures) or `fetch-cosmetics.bat` (equipment) in `packages\` with the game
closed, or run the setup again. Both fetch only what's missing.

**How do I turn Diamond Dynasty off?**
F1, Diamond Dynasty, "Diamond Dynasty offline" off (or `MLB_DIAMOND_DYNASTY=0` in `mlb.cfg`), or Remove in the
setup. Your team and the downloads stay for next time.

**What should I send with a bug report?**
Add `MLB_DD_TRACE=1` to `mlb.cfg`, reproduce the problem, then send `<install>\logs\packages-server.log`,
`<install>\logs\mlb.log` and the newest folder in `<install>\profile\offline-packages\dd-trace\`, with what you did
and what you saw (a screenshot helps).

## Files

- `<install>\logs\packages-server.log`: every request and how it was answered (`[dd]` and `diamond dynasty` lines).
- `<install>\profile\offline-packages\dd-state.json`: your team and progress. Turning Diamond Dynasty off keeps it.
- `<install>\profile\offline-packages\dd-game-reports\`: the report each finished Diamond Dynasty game uploads.
- `repack-card-art.bat`: packs the downloaded pictures again (`repack-card-art.bat 256` for smaller ones if the game
  runs short of memory).

## Credits

- show26-pc by ChronoRixun (MIT): `dd*.py`, `card_import26.py`, `card_art26.py`, `card_art_runtime.py` and
  `ol_report.py` (from its `olserver.py`).
- Fastball by sam110411 (MIT): the server, login and Road to the Show packages.
- `ddbridge.py` and the `dd_cosmetics` / `fetch_cosmetics` / `match_cosmetics` modules join the two. Both licences
  are in `LICENSE-show26-pc.txt` and `LICENSE-fastball.txt`.
