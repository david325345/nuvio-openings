"""The day each title came out, for the page's order "Newest": data/released.json, by MyAnimeList number or IMDb id.
AnimeThemes knows only the season, so for anime of this year and the last one the day comes from AniList (50 in one
question, a question every 2 seconds). Shows and films viewers added get theirs with their name; those Cinemeta had
no day for are asked about again. A day that is still ahead or just passed is asked for once more: it may move.
Without an answer everything stays as it is and the page goes by the season or the year."""
import datetime, json, os, time, urllib.request
from anime_file import DATA, INDEX, cinemeta, load, write

RELEASED = os.path.join(DATA, 'released.json'); ANILIST = os.environ.get('ANILIST_API', 'https://graphql.anilist.co')
QUESTION = 'query($ids:[Int]){Page(perPage:50){media(type:ANIME,id_in:$ids){id startDate{year month day}}}}'

def anilist(ids):
    question = urllib.request.Request(ANILIST, json.dumps({'query': QUESTION, 'variables': {'ids': ids}}).encode(), {'Content-Type': 'application/json', 'Accept': 'application/json', 'User-Agent': 'nuvio-openings/2'})
    with urllib.request.urlopen(question, timeout=30) as r: found = json.load(r)['data']['Page']['media']
    # Some have no day yet, only the month.
    return {m['id']: f"{d['year']:04}-{d['month']:02}-{d['day'] or 1:02}" for m in found if (d := m['startDate'])['year'] and d['month']}

def main(today=None, pause=2.2):
    today = today or datetime.datetime.now(datetime.timezone.utc).date(); lately = (today - datetime.timedelta(days=14)).isoformat()
    days = load(RELEASED, {}); old = dict(days); open_yet = lambda key: days.get(key, '9') >= lately
    anime = {a['anilist']: str(a['mal']) for a in load(INDEX, []) if a.get('anilist') and (a['year'] or 0) >= today.year - 1 and open_yet(str(a['mal']))}
    ids = sorted(anime)
    try:
        for n in range(0, len(ids), 50):
            if n: time.sleep(pause)
            for i, day in anilist(ids[n:n + 50]).items():
                if i in anime: days[anime[i]] = day
    except (OSError, ValueError, KeyError, TypeError) as e: print('AniList does not answer:', type(e).__name__, e)
    for show, t in load(os.path.join(DATA, 'titles.json'), {}).items():
        key = show.removeprefix('mal-')
        if t.get('released') or not t.get('imdb') or not open_yet(key): continue
        try: day = (cinemeta(t['imdb']) or {}).get('released')
        except (OSError, ValueError, AttributeError) as e: print('no day for', show, type(e).__name__); continue
        if day: days[key] = day
    if days != old: write(RELEASED, days)
    print(f'{len(ids)} anime asked about, {len(days)} days known')

if __name__ == '__main__': main()
