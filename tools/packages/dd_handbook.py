"""The Handbook (Online\\ol_Handbook): the topics of the Diamond Dynasty tabs and of the Conquest map. SDS's own
text isn't on record. This one is ours and explains the modes as they play here."""

CONQUEST = ('Conquest', '''
Take every rival's Stronghold to conquer the map. A territory belongs to whoever has fans on it, and every turn has
five phases.

Attack: pick one of your territories with two fans or more, then one next to it. An empty one is simply taken.
Against a Stronghold you play a game of three innings; anywhere else you can play or simulate, and a simulation is a
throw of dice for every fight, so more fans mean better chances. The more fans you bring against the rival's, the
easier the difficulties you can choose: Rookie needs four times his.

MLB teams: they take ground and attack each other and you. If one goes for your Stronghold, you defend it yourself.
A team is out once it has no Stronghold left.

Steal Fans: one game against a rival's Stronghold, without a battle. Win it, and some of its fans come over to you,
more of them on a higher difficulty.

Reinforce: you get one fan for every three territories, plus the ones you stole. Place them where you need them.

Move: shift fans between territories that are joined. Then the next turn begins.

Some territories hide packs and Stubs, and each map has its own goals. A repeatable map can be played again for its
hidden packs and for the goals marked repeatable.''')

TOPICS = {'CONQUEST': (CONQUEST,), 'ARENA': (
    ('Diamond Dynasty', '''
Build a team out of player cards: today's big leaguers and the greats of every era. Cards come from packs, programs,
collections, exchanges and the modes on the Play tab.

Every game pays Stubs, for the Show Shop, and XP, for the XP Reward Path.

The overall rating sets a card's rarity: Common below 65, Bronze from 65, Silver from 75, Gold from 80, Diamond from
85 and Red Diamond from 95.'''),
    ('Your Squad', '''
A squad has 26 cards: nine hitters with a designated hitter, four on the bench, five starting pitchers and eight
relievers. Change it with My Squad on the Build tab. Generate Best Squad picks your best cards for you, and you can
keep up to ten squads.

A hitter can play his own position and his secondary ones. Anywhere else he is out of position and fields worse.

Uniforms, logo, stadium, equipment and stadium sounds are on the Build tab too.'''),
    ('Parallels and Mods', '''
A card earns Parallel XP for what its player does in Play vs CPU, Conquest, Mini Seasons and Diamond Quest, more on
a higher difficulty. At 500, 1,500, 3,000, 6,000 and 10,000 it goes up one Parallel, five in all, and every Parallel
adds a point to its ratings.

Parallels and the card's statistics also unlock Mods. A Mod raises the ratings it names instead of all of them. Pick
it on the card's own page.

A game you lose with fewer than eight plate appearances earns no Parallel XP.'''),
    ('Captains', '''
Some cards can be captains, one hitter and one pitcher a squad. A captain raises the ratings of the cards he names,
such as those of a club or a series. The more of them are in your squad, the higher his tier and the bigger the
boost.'''),
    ('Programs', '''
A program has missions, moments and other tasks. Each pays points, and the points unlock the rewards along its path.
You get them at once.

The XP Reward Path moves with the XP of every game here, in Play Now and in Road to the Show. Past its last level,
every 30,000 XP is a spin of the bonus wheel.

The first time you start the game on a day stamps your login card. Eight stamps give a player each, the ninth a
pack.'''),
    ('Packs, Collections and Exchanges', '''
The Show Shop sells packs for Stubs, and Pack Odds shows what can be in them. Choice packs let you pick.

Collections reward you for owning a group of cards, such as a club's Live Series. Exchanges take cards you can spare
and give a pack or a player.

Quick Sell turns a spare copy into Stubs. A card in one of your squads and a No Sell card stay.'''),
    ('Moments', '''
A Moment puts you into a situation with a goal, such as one extra-base hit in three at-bats. Try as often as you
like. It pays the first time you make it.'''),
    ('Storylines', '''
Ten players of the Negro Leagues, each with four films and seven levels. In a level you play that player's part alone:
the at-bats, the pitches or the chances in the field. The game skips what lies between them.

A level opens the next one. You can skip one and come back to it, but the player's card is for all seven. Each level
also pays something the first time: a uniform, a ballpark, an icon, Stubs or XP. The first four players lead to a
captain.'''),
    ('Diamond Quest', '''
Roll the dice and move over the board to a stadium. On the way are Moments, a mystery space, treasure and a
concession stand, which takes the peanuts you collect. Perks help you and Yips hurt you. Keep away from the Zone
Sweeper: if he catches you, you have to beat him.

Win at a stadium for a chance at its rewards; a higher difficulty makes the best ones likelier. Then escape with all
you have found, or go on to the next stadium. Lose there and the quest is over, with nothing kept.'''),
    ('Mini Seasons', '''
A short season against seven CPU teams, 7 or 28 games of three or nine innings. The best four go to the playoffs: a
best-of-five semifinal and final. Each season has its own missions and rewards, and you can play it again.

In the World Baseball Classic your squad takes the place of one of 20 countries. The best two of each pool of five
go to the quarterfinals, and from there one loss is the end.'''),
    CONQUEST,
    ('Showdown', '''
Draft nine hitters and a perk, then work through the steps to the Final Boss. Moments and Mini Bosses pay bonus runs
for the last game, and each Mini Boss you beat gives you another hitter and another perk.

Three perks are equipped at a time. Between steps you can swap them, change your squad, or skip ahead to the Final
Showdown with the runs you have.

In the Final Showdown you have to score more than the boss before you run out of outs. Lose, and the run starts
over.'''),
    ('Playing Offline', '''
Here Diamond Dynasty runs on your own PC. Ranked, Battle Royale, Events and Co-op need other players and stay
closed, and there is no Marketplace.

Your name: put a line MLB_NICKNAME=YourName into mlb.cfg in the game's folder and start the game again. Pick your
icon and banner in the Profile Hub under My Collection.

Unlock all cards, Max Stubs and the other options are under F1, Diamond Dynasty. They take effect at the next start.

Your team is saved in profile, offline-packages, dd-state.json. Keep a copy of it now and then.'''))}


def text(source):
    """Paragraphs as the page shows them: ^n^ is its line break."""
    return '^n^^n^'.join(' '.join(paragraph.split()) for paragraph in source.strip().split('\n\n'))


def reply(node, response, params):
    """document.view. Without topics for a category the page closes again."""
    topics = TOPICS.get(params.get('document_category'))
    if topics is None:
        return False
    rows = node(response, 'documents', page=1, total_pages=1)
    for title, source in topics:
        node(rows, 'document', title=title, content=text(source))
    return True
