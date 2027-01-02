# Nuvio openings

Fingerprints of anime openings and endings, and where openings, endings and closing credits are in episodes and films. [Nuvio](https://github.com/bobsupra/NuvioTVOS) for Apple TV recognizes openings and endings by sound, finds closing credits by the picture, and shows its Skip button at the right place, whatever release you play.

**5,010 anime with 14,608 openings and endings.** You can look through them at [Themeprint](https://david325345.github.io/nuvio-openings/).

No sound or video is here. A fingerprint is a short description of how a song sounds, made with Apple's ShazamKit or with Themeprint, Nuvio's own program; the song can't be played back from it.

The openings, endings and everything said about them come from [AnimeThemes.moe](https://animethemes.moe). Thank you!

## What's here

- `data/mal/<MyAnimeList id>.json`: one anime. `anime` is what AnimeThemes says about it: titles, year, season, studio, its numbers at MyAnimeList, AniList and AniDB, its openings and endings with their songs, episodes, versions and videos. `sounds` has the fingerprint of each sound under AnimeThemes' number of the sound. `ids` are its numbers at IMDb, TMDB, TheTVDB, MyAnimeList, AniList, AniDB, Kitsu and a few more sites, and `also` other numbers it has at IMDb: a season there often has an entry of its own next to the whole show's.
- `data/numbers.json`: the `ids` and `also` of all of them in one file, by the MyAnimeList number.
- `data/imdb.json`: which anime an IMDb number is. Most shows are several, so each has its `season` and, when it starts in the middle of one, the `offset` of its episodes, both by TheTVDB.
- `data/by-hand.json`: numbers somebody looked up. They win over the tables.
- `data/index.json`: all of them in one list, without the fingerprints. `index.html` shows it as a page to search in; the posters come straight from [AniList](https://anilist.co), or from [Kitsu](https://kitsu.app) when AniList doesn't answer, and none are kept here.
- `data/ids.json`: the MyAnimeList number for an AniList, Kitsu or AniDB one, as AnimeThemes has them. A number that belongs to more of them (two parts of a season in one entry) isn't there.
- `data/shared/<show>.json`: what viewers found out, by `mal-<number>` for an anime and by the IMDb id for any other show: where the opening, the ending and the recap are in a file of a certain size and length, and openings learned from episodes. Of those, `openings` are the fingerprints ShazamKit made, marked with `"for": "shazam"`; `prints` are the ones Themeprint made, and ShazamKit's written over for it (`"madeFrom": "shazam"`). `recaps` lists the episodes whose recap has a fingerprint in `data/recaps`. A film is season 1, episode 1. `credits` are the closing credits seen in the picture, of a film or of an episode whose ending nothing else told: all their `parts`, so that the scenes between them stay, and the number of the `rule` that found them. No parts mean that there are none, `wrongCredits` that somebody said they don't fit. `without` counts who said that a season (`"2"`) or an episode (`"2:7"`) has no opening, as long as nobody has found one there. `ids` are the show's numbers at IMDb, TMDB, TheTVDB, MyAnimeList, AniList, AniDB and Kitsu; for anime they are the same as in `data/numbers.json`.
- `data/anonymous/<show>.json`: the same from those who shared without an account. It's kept apart, so that it can be cleaned on its own; Nuvio believes `shared` first.
- `from` in the files of these two folders, and beside a fingerprint, is the kind of device that told it (`android`, `tvos`), where it said so. `python3 tools/sent-from.py android --list` picks out all of one kind, from `votes`, the newest first; `all` instead of `android` picks out everything.
- `when` in the same places is when the database took it, in UTC. A device may have sent it some hours before. What came before this was kept has its time from the history of this repository.
- `data/recaps/shared/` and `data/recaps/anonymous/`: how the recap of one episode sounds, a file each, `<show>-<season>-<episode>.json`. No other episode has the same recap, but another release of the episode does, and there Nuvio finds it by that.
- `data/marked.json`: the times viewers set by hand, for the page. In the two folders above they stand among the others, and `byHand` of a file says which ones they are and how many viewers set them. `endingSeen` of a file means that its ending is a chapter of the file, and that Nuvio looked at the pictures before it, as some chapters stand a few cards late: nobody has to look again.
- `data/viewers.json`: how many episodes of each show viewers sent the times of, for the page.
- `data/titles.json`: the name, year and kind of the shows and films that aren't in `data/index.json`, so that the page can show them too, with the number of episodes whose opening or ending viewers sent and of openings learned from them. The names come from [Cinemeta](https://v3-cinemeta.strem.io), and so do their posters, straight to the page.
- `data/news.json`: what came last from viewers and from AnimeThemes, with the day, for the page.
- `data/added.json`: when viewers last added an episode to each show, and `data/released.json`: the day a title came out, from AniList for the anime of this year and the last one and from Cinemeta for the rest. The page goes by them when it shows the newest first.
- `index.html`, `icon.svg`, `icon.png` and `fonts`: the page. The fonts are Onest and, for the name, Bricolage Grotesque, both under the SIL Open Font License.
- `votes`: which account said what, and in `votes/anonymous` which voice.
- `cloudflare`: the inbox for those without an account, and how to set it up.
- `tools`: how it's all made. Fingerprints need a Mac (`make-fingerprints.swift`), the rest runs anywhere. `prints.py` knows both formats and writes one over into the other.

## Where the numbers come from

`tools/find-numbers.py` renews the numbers every week. They come from [Fribb/anime-lists](https://github.com/Fribb/anime-lists), [AniBridge](https://github.com/anibridge/anibridge-mappings) (MIT) and [Wikidata](https://www.wikidata.org) (CC0), and what none of them has is looked up in Cinemeta by the name and the year. Fribb/anime-lists is under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/), so `data/numbers.json`, `data/imdb.json`, `data/ids.json` and the `ids` and `also` of the other files are under it too.

## What's new at AnimeThemes

A workflow (`weekly.yml`) asks AnimeThemes for its list, renews what the files here say and makes the fingerprints that are missing, the newest anime first. It downloads at most 30 sounds, one after another, and deletes them right away. What is still missing is in `data/missing.json`; Nuvio makes those itself when somebody plays the anime.

## How viewers help

**Please share what your Nuvio finds.** Every time here helps whoever plays the same file next. Nuvio shows what sharing means before it sends anything, and *Settings → Playback → Chapters & Skip → Themeprint* turns it on and off. There are two ways:

- **With a GitHub account, the better one.** Nuvio opens an issue here for an episode or a film it found something out about, and closes it right away. A few minutes later it's in the database. Issues are public, under the name of your GitHub account: everybody can see which episodes and films you sent.
- **Without an account.** Nuvio sends it to an inbox at Cloudflare, which a workflow here empties several times a day. Nobody's name is with it.

Each finding has only what the database lacks:

- the show's numbers and name, the season and the episode,
- the file's size and length, the languages of its sound and subtitle tracks, and its name as a hash (SHA-256): the name can't be read from it, but whoever has a file with the same name can tell it's that one,
- where the opening, the ending and the recap are, and what told it,
- where the closing credits of a film or an episode are, or that it has none,
- a time you set by hand, or that you took it back,
- that an episode or a season has no opening, if you said so,
- the fingerprint of an opening or a recap nobody had yet,
- a time you said doesn't fit: the wrong start and end, what told it, where in the video you were and the player's engine. With closing credits also the text Nuvio read in the pictures of the end, so that the mistake can be looked into without the video.

Never links, readable file names, add-ons or anything else about you.

For those without an account the inbox keeps a hash of a random number their Nuvio made, and a hash of their network address for about 90 days, so that everything one sender made up can be taken back. Neither is published. Here is only a voice, another one for each episode, so nobody can tell that two of them came from the same Nuvio.

Every account has one voice for each file, and so has every Nuvio without one. The two kinds never change each other's times. When two disagree about the times, nobody's count until a third one decides. Saying that a time doesn't fit is a voice too. What was wrong is listed on [the website](https://david325345.github.io/nuvio-openings) under *Doesn't fit*, without who said it. A time somebody set by hand goes before what Nuvio measured, for they saw what is there; when it doesn't fit, saying so is a voice against it. They are all under *Marked by hand* there. That a season has no opening takes two of them; Nuvio stops asking for one there then, and takes one that turns up all the same. A dub with a song of its own has its openings next to the original's.

Closing credits are found by a rule that gets better with new versions of Nuvio, so those found by the newest one count.
