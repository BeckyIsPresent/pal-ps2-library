# PAL PS2 library

A Steam-style browser for PAL PlayStation 2 games with English support. Search, filter by genre, year,
players and publisher, look at screenshots, and mark games you want, own or have played.
Quick sort shows one undecided game at a time, so you can get through the list quickly.

## Use it

Download the repo (Code > Download ZIP), unzip it and open `index.html`. There is nothing to install.
You need to be online, because covers and screenshots load from the web.

Your lists are saved in your own browser. They are not shared with anyone else who uses the site.

## Update the data

Needs Python 3, no extra packages:

    python crawl.py

It fetches about 860 pages, one at a time with a pause between them, and writes `data/games.js`.
Pages are kept in `cache/`, so you can stop and restart it. `python crawl.py --build` rebuilds without
using the network.

After changing `app.js` or `style.css`, run `python crawl.py --build` before pushing. It updates the version
tags in `index.html`, so visitors don't get a mix of old and new files.

## Good to know

- Only some games have a details page on the source site. The rest show a title, languages, serial and cover.
- Prices are links to live shop searches, not stored figures.
- "No US release found" compares titles, so a game renamed for the US can be flagged by mistake.

- A few games are marked "Not confirmed, probably English", because the source site gives no language for them.
- Two games missing from the source site were added by hand. They are in `EXTRA` in `crawl.py`, with sources.

## Credits

- Game facts, short description excerpts and screenshots: [PlayStation DataCenter](https://psxdatacenter.com/psx2/pal_list2.html)
- Extra gameplay images, US versions first so they are in English: [libretro-thumbnails](https://github.com/libretro-thumbnails/Sony_-_PlayStation_2), matched by title
- Metacritic scores (PS2 version only): [Wikipedia](https://en.wikipedia.org/wiki/Category:PlayStation_2_games) review tables, matched by title
- Covers: [xlenore/ps2-covers](https://github.com/xlenore/ps2-covers)

This is an unofficial fan project. Artwork and game names belong to their publishers.
