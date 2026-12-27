# Diamond Dynasty on Fastball

Fastball's local packages server, with show26-pc's Diamond Dynasty server added. The game logs in to it as for Road
to the Show's packages, and its Diamond Dynasty requests are answered on your PC: a team of your own, cards, packs,
Stubs, programs, Conquest, Showdown, Mini Seasons, Moments, Diamond Quest and Storylines, all offline. Ranked, Battle
Royale, Events, Co-op and Play vs Friend stay unavailable (the game says so itself).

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
| Unlock all stadiums (`MLB_DD_UNLOCK_ALL_STADIUMS`) | on | every stadium can be picked for Diamond Dynasty games; off: those that packs and rewards gave |
| Unlock all equipment and unlockables (`MLB_DD_UNLOCK_ALL_COSMETICS`) | on | every bat skin, pair of socks, icon, banner, uniform, stadium sound and home run call in the game files is owned |

More for testing, only in `mlb.cfg`: `MLB_DD_SHORT_QUEST_GAMES=1` (Diamond Quest stadium games last one inning),
`MLB_DD_TRACE=1` (every request and reply saved in `profile\offline-packages\dd-trace\`), and `MLB_DD_LOGOS=0` and
`MLB_DD_RINGS=0` (without the game's two code patches for Diamond Dynasty, see Known limitations).

Fixed: Fast Play presentation (as the game sets it), no card animations (without their art layers the game shows
those cards zoomed), rosters put in the game's cache and never downloaded.

## What's in it

- **Cards**: the disc's Live cards from the install's roster files, plus every card on the public list (Legends,
  Flashbacks, program cards). The Live cards use the website's Live picture. About 230 people on the list aren't on the
  game's roster (retired players that came with an update, World Baseball Classic players, the 2026 draft). They have
  their own name, number, build and ratings, and whatever the game holds of them: about 90 their real face, about 70
  their own batting stance or pitching motion, and the announcers call most of them by name. The others have the face of
  a roster player who looks like them.
- **Team equipment**: every bat skin and pair of socks. 279 of the 362 bat skins are on theshow.com's list and have
  SDS's names and makers, the others are named after their files. Five that the game has no picture for (Seoul Series,
  A Tribute to the Negro Leagues, the Speedway Classic's three) get one drawn from their design. A bat skin shows on
  every player; socks show on the players who wear Stance socks.
- **Player gear**: each player wears his own batting gloves, wristbands, sleeves, elbow guard, eye black and socks.
  His fielding glove, shoes and glasses aren't in what the game reads for Diamond Dynasty players.
- **Uniforms**: Uniform Selection's MLB/MiLB lists hold every kit in the game's uniform list (home, road, alternates,
  City Connect, throwbacks), SDS's 37 of the Negro Leagues and those of the Mini Season clubs, each pickable for Home or
  Road and named as theshow.com sells them; the created Custom kits work as before.
- **Team details**: Name and Details keeps the team's name, abbreviation, location, colours and the announcers'
  Location and Name calls (the game's own lists of recorded places and nicknames). The Logo Editor keeps your logos, all
  nine as you draw them.
- **Audio unlockables**: every stadium sound (named as theshow.com sells them) for the stadium sound rows, and the
  home run and No Doubt home run calls for the commentary rows, all with preview. Four calls the game can't play from
  that screen are left out.
- **Parallels and Mods**: cards earn Parallel XP in Play vs CPU, Conquest, Mini Seasons and Diamond Quest at The Show
  26's rates, level up at 500, 1,500, 3,000, 6,000 and 10,000, and unlock SDS's 57 Mods. A card earns nothing from a
  lost game with fewer than 8 plate appearances, as the game's own help says.
- **Programs**: SDS's 121 programs of the season, from the Starter Program to Captain Blizzard: Themed, Player,
  Spotlight, My Legacy and Multiplayer, with their missions, their reward paths, the packs those give and 733 Moments.
  Nobody plays online here, so what SDS asks for in Ranked, Events and its other multiplayer modes counts in every mode.
- **Moments**: you play as the card's club, or his country, with the card in it: a hitter bats first, a pitcher starts.
  One that lasts a game, or two innings on the mound, goes from one of his plays to the next and counts nobody else's.
  Against the All-Time Teams your own squad plays.
- **Collections**: SDS's Live Series with its rewards for every team, division, league and all of MLB, the 42 series of
  Legends and Flashbacks with their cards and vouchers, and the five players those lead to: Miguel Cabrera, Victor
  Martinez, Carlos Beltran, Ben Zobrist and Elly De La Cruz. Then the Lightning and Retro Lightning collections of the
  six Spotlight months, the 9th Inning's bosses, and the small ones that programs ask for. Equipment, uniforms and
  unlockables count too, once a pack or a reward gave them. What is collected can't be sold any more.
- **Team Affinity**: SDS's reward path for each of the 30 clubs, with its two Jolt captains, two 83 cards, icons,
  banner, bats and City Connect items, and its #1 Fan program with the club's records. A club's Uniform Choice Pack
  offers all of its throwbacks and alternates.
- **Exchanges**: cards handed in stay in the exchange's bar until it is full.
- **Games**: Play vs CPU games last nine innings. Every game moves the XP Reward Path on by the XP that the game counts
  itself, and the page after it shows the path: in Moments, Storylines and Showdown too, and in Play Now and Road to the
  Show. Franchise counts none. A game you leave early is a loss that still pays XP and Parallel XP, but counts for no
  mission.
- **Card stats**: every stat of the game's own report, shown on the card's stats page.
- **Captains**: one hitter and one pitcher a squad, with SDS's groups and tiers.
- **Quick Sell**: SDS's prices. A no-sell copy and a card used in a squad stay.
- **Conquest**: SDS's 38 maps with their boards, clubs, hidden rewards and prizes. The CPU teams move after your
  attacks: they take ground, attack each other and you, and you defend your Strongholds yourself. Battles away from a
  Stronghold can be simulated, by the game's own dice. A repeatable map can be played again for its hidden packs and for
  the goals marked repeatable.
- **Mini Seasons**: SDS's sixteen seasons, 7 or 28 games of 3 or 9 innings, then best-of-five semifinals and finals.
  Games on the road are in the clubs' own ballparks, from Cairo to Tokyo. Their Stats tab and End of Season Overview
  hold the whole league. A game you quit is a loss, and the season goes on.
- **World Baseball Classic**: the Mini Season with the game's own pages for it. Your squad takes the place of one of the
  20 countries: four games in its pool, then a single-elimination quarterfinal, semifinal and final, in the
  tournament's parks and against its uniforms.
- **Storylines**: The Negro Leagues, Season 4, from the main menu or the last tile of the Home tab. Ten players with
  their films and seven levels each, in the clubs' uniforms and ballparks. In a level you play that one player's
  at-bats, pitches or chances in the field, nobody else's. The levels have SDS's numbers, so the announcers' lines for
  each of them play, and the game stages the ones that it directs itself, such as a home run taken back at the wall. All
  seven levels give the player's card, the first four players the captain, Cool Papa Bell, and each level pays one of
  the player's seven rewards: SDS's Negro Leagues uniforms, ballparks and icons, Stubs and XP.
- **Showdown**: the game's eleven Showdowns. You draft nine hitters and a perk; every Mini Boss you beat gives another
  hitter and another perk, better ones later in the run. Three perks are equipped at a time, and you can change them and
  the squad between steps or skip ahead to the Final Showdown.
- **Perks**: 85 for Showdown, Bronze to Diamond, and Diamond Quest's, all with SDS's names and texts. A perk does what
  its text says, through the game's own perk engine.
- **Profile**: your name (`MLB_NICKNAME` in `mlb.cfg`), an icon and a banner. Pick those two in the Profile Hub, My
  Collection, with an item's Equip: SDS's 520 icons and 123 banners, by their names. My Profile shows them with the time
  you played each mode and, under Online Stats, your Diamond Dynasty games.
- **Hub tabs**: Recently Played with each mode's progress, Programs Overview and Recently Progressed, the Live Series
  collection by club, division and league, and the cards earned last.
- **Daily login**: the first start of a day stamps your login card, and the ninth stamp is a pack. The Progress tab's
  calendar shows the month.
- **Handbook**: the button on every Diamond Dynasty tab and on the Conquest map explains the modes.
- **Bonus wheel**: past the last level of the 10th Inning XP Path and of Multiplayer Forever, every 30,000 XP is one
  spin.
- **Stats**: the statistics of your players and team, and Game History with each game's line score.
- **Where to Get**: a card's page lists the packs, programs, collections, exchanges and modes it comes from, and the
  shop's Pack Odds page each pack's odds.

## Known limitations

- Leaderboards aren't served, and Player Updates stay empty. The Logo Vault is empty as well: it holds other players'
  logos.
- Storylines: the level names and goals of Roy Campanella, Mule Suttles, Pop Lloyd and Peanut Johnson are SDS's. Those
  of the other six players aren't on record: theirs follow SDS's picture of each level and what the announcers say in
  it, but are ours. The clubs, the opponents and how a level starts (score, inning, outs, runners, who pitches) follow
  the announcers' lines, and are ours where those leave something open, as most ballparks are. So are all texts. What a
  player's levels pay is SDS's, but not which level pays which, nor the 500 Stubs and 1,500 XP. Players without a card
  fill the teams up under made-up names.
- Moments: their names, texts and cards are SDS's, but what they ask for, how they start and how hard they are isn't
  published. That is on record for a few programs, such as All-Time Teams, Spooky and Retro World Series; the others
  follow SDS's text, or the card where it says nothing, and are ours. So are the Moments of Team Affinity except the
  Braves', and how many cards a club's TA pack holds.
- Programs: SDS's lists don't say which players some packs draw, nor their odds. The My Legacy icons that two programs
  ask for come by themselves at 1,500 hits, 300 home runs, 600 strikeouts and 250,000 Parallel XP.
- About 240 of the uniforms have no picture, such as those of St. Patrick's Day and Armed Forces Day: the game's files
  hold none. SDS doesn't offer them in Diamond Dynasty, but you can wear them here.
- Collections: G.O.A.T. & My Legacy's own are left out, as what they take isn't published. What the five uniform
  collections take and pay, and the Stubs for a league, are ours. Jackie Robinson Day takes the 48 cards that SDS's site
  shows and the other ones of The Negro Leagues. The filter on a collection's page is empty: SDS's aren't on record.
- Standings and statistics hold your own team only, Mini Seasons aside. There nobody plays the games between the CPU
  clubs: their results and their players' numbers are made up.
- Conquest follows SDS's rules, but not everything about it is recorded: how often the CPU teams move, the fans in their
  Strongholds at the start, and the goals, which follow the pattern of the Field of Dreams map, the only one on record.
- Showdown has SDS's bosses, Stubs and prizes. The goals (only Jacob deGrom's are on record), the rounds of the drafts
  and how much each perk adds aren't published and are ours. Its perks are the ones SDS listed for The Show 24.
- The XP path's wheel gives SDS's Rewind Choice Pack and Chase Pack. Its other four rewards and the odds aren't
  published and are ours.
- SDS's daily login rewards and the text of its Handbook aren't on record. Both are ours: a player a day at The Show
  Pack's odds, and a The Show Pack for the ninth stamp.
- Two things need code patches that only game 1.0.20 has (`dd_logos` and `dd_rings` in `tools/data/patches-1.0.20.txt`).
  On 1.0.15 a logo you save shows from the next time you open Diamond Dynasty, the team's logo, the home cap and the
  helmets share one, and Recently Played shows one ring for a mode instead of three.
- A World Baseball Classic country has the big leaguers who play for it, by the 2026 tournament or their birthplace.
  Those with few of them, like Brazil and Czechia, are filled up with lesser American players.

## FAQ

**Does this connect to SDS's servers or the Marketplace?**
No. The game talks only to the small server on your own PC. With the packages on, Fastball points every one of The
Show's server names at 127.0.0.1 and refuses connections to anything else, so nothing the game sends leaves your PC.
There is no Marketplace: no buying or selling between players and no market prices. The only time anything is
downloaded is the setup's step, which fetches the public card list and pictures from the mlb26.theshow.com and
cards.theshow.com websites, the same pages anyone can open in a browser, with no login.

**What modes work?**
Play vs CPU, Conquest, Showdown, Mini Seasons, Moments, Diamond Quest, Storylines, the programs and the collections,
with packs, the Show Shop, Exchanges and Stubs.

**Does it use or touch my real MLB The Show account?**
No. There is no sign-in. Nothing is read from or written to an online account, and progress here never shows up on a
console or the other way round.

**How do I change my name?**
Add a line `MLB_NICKNAME=YourName` to `<install>\mlb.cfg` (up to 32 characters) and start the game again. On a console
the game takes it from the account; it has no screen for it. Without that line you are "OfflinePlayer".

**Do I need an internet connection to play?**
Only for the setup's downloads. After that Diamond Dynasty plays fully offline.

**Why do Ranked, Battle Royale, Events and Co-op say I need Nintendo Switch Online?**
Those are online modes against other players. The game checks for an online membership before it starts them,
doesn't find one, and says so; you stay on the Play tab. They can't be played here.

**Can I play against a friend?**
No. Play vs Friend finds no friends list, and there is no online play.

**Some cards have no picture. What now?**
Run `repack-card-art.bat` in `<install>\packages\` with the game closed. It packs the pictures that were downloaded but
not used by an older version, and keeps the rest.

**Where is my team saved? Will an update or repair wipe it?**
In `<install>\profile\offline-packages\dd-state.json`. Updates and repairs leave it alone, and so does turning
Diamond Dynasty off. Back up that file (or the whole `profile` folder) before trying anything risky.

**How do I get Max Stubs or unlock all cards?**
F1, Diamond Dynasty, then restart the game. Until your build has that tab, add `MLB_DD_MAX_STUBS=1` or
`MLB_DD_UNLOCK_ALL_CARDS=1` to `<install>\mlb.cfg`. Turning Max Stubs off again brings back the Stubs you earned.

**Why did my Road to the Show equipment get locked?**
Diamond Dynasty runs on the Road to the Show packages server, and with the packages on, RTTS equipment is earned
from packs like online. Removing Diamond Dynasty and the packages in the setup unlocks it again.

**Why do some cards show a silhouette?**
A card shows a silhouette when the website has no picture for it or its download failed; run `fetch-cards.bat` in
`packages\` to fetch what's missing. Right after an update some can be missing until the next start.

**Why does Diamond Dynasty report a network error?**
The game waits 30 seconds for the server as it starts. If the server takes longer, Diamond Dynasty is off until you
close the game and start it again. If it's the same then, `<install>\logs\packages-server.log` says why.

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
