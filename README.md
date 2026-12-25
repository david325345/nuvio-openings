# Nuvio openings

Fingerprints of anime openings and endings, and where openings and endings are in episodes. [Nuvio](https://github.com/bobsupra/NuvioTVOS) for Apple TV recognizes them by sound and shows its Skip button at the right place, whatever release you play.

**5,010 anime with 14,608 openings and endings.** This is still a trial: no released Nuvio uses it yet.

No sound or video is here. A fingerprint is a short description of how a song sounds, made with Apple's ShazamKit; the song can't be played back from it.

The openings, endings and everything said about them come from [AnimeThemes.moe](https://animethemes.moe). Thank you!

## What's here

- `data/mal/<MyAnimeList id>.json`: one anime. `anime` is what AnimeThemes says about it: titles, year, season, studio, its numbers at MyAnimeList, AniList and AniDB, its openings and endings with their songs, episodes, versions and videos. `sounds` has the fingerprint of each sound under AnimeThemes' number of the sound.
- `data/index.json`: all of them in one list, without the fingerprints. `index.html` shows it as a page to search in; the posters come straight from [AniList](https://anilist.co), or from [Kitsu](https://kitsu.app) when AniList doesn't answer, and none are kept here.
- `data/ids.json`: the MyAnimeList number for an AniList, Kitsu or AniDB one, as AnimeThemes has them. A number that belongs to more of them (two parts of a season in one entry) isn't there.
- `data/shared/<show>.json`: what viewers found out, by `mal-<number>` for an anime and by the IMDb id for any other show: where the opening and the ending are in a file of a certain size and length, and openings learned from episodes. `ids` are the show's numbers at IMDb, TMDB, TheTVDB, MyAnimeList, AniList, AniDB and Kitsu; for anime Nuvio takes them from [Fribb/anime-lists](https://github.com/Fribb/anime-lists) (ODbL) and [AniBridge](https://github.com/anibridge/anibridge-mappings).
- `data/viewers.json`: how many episodes of each show viewers sent the times of, for the page.
- `data/news.json`: what came last from viewers and from AnimeThemes, with the day, for the page.
- `votes`: which account said what.
- `tools`: how it's all made. Fingerprints need a Mac (`make-fingerprints.swift`), the rest runs anywhere.

## What's new at AnimeThemes

A workflow (`weekly.yml`) asks AnimeThemes for its list, renews what the files here say and makes the fingerprints that are missing, the newest anime first. It downloads at most 30 sounds, one after another, and deletes them right away. What is still missing is in `data/missing.json`; Nuvio makes those itself when somebody plays the anime.

## How viewers help

Only with *Share Found Openings and Endings* turned on in Nuvio, which is off by default and asks to sign in to GitHub. Nuvio then opens an issue here for an episode it found something out about, and closes it right away. A few minutes later it's in the database.

**Issues are public, under the name of your GitHub account.** Everybody can see which episodes you sent. Each has only what the database lacks:

- the show's numbers and name, the season and the episode,
- the file's size and length, the languages of its sound and subtitle tracks, and its name as a hash (SHA-256): the name can't be read from it, but whoever has a file with the same name can tell it's that one,
- where the opening and the ending are, and what told it,
- the fingerprint of an opening nobody had yet.

Never links, readable file names, add-ons or anything else about you.

Every account has one voice for each file. When two disagree about the times, nobody's count until a third one decides. Saying that a time doesn't fit is a voice too. A dub with a song of its own has its openings next to the original's.
