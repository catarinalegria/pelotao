# pelotao

    python build.py      # builds dist/index.html, which opens straight in a browser

- `src/page.html`: the site
- `data/*.json`: all the data
- `data/announced.json`, `data/bios.json`: announced 2027 riders and rider profiles (Wikidata, UCI ranking), a snapshot of 2 January 2027 that the daily update does not refresh
- `update.py`: daily data update; new results, announced routes and Grand Tour startlists from Wikipedia, headlines from Cyclingnews (`--backtest 2026` compares results without writing)
- `test_update.py`: offline tests for it
- `photos/`: rider photos (see `photos/README.md`)
- `.github/workflows/daily.yml`: runs daily at 00:17 Lisbon time and on every push

## Putting it online
1. Create a new public repository on GitHub and upload these files, keeping the `.github` folder.
2. In the repository: Settings > Pages > Source: **GitHub Actions**.
3. Actions tab > "Update and deploy" > Run workflow.

## Before publishing
Check reuse rights. Route profiles come partly from cyclingstage.com files and graphics,
which have no stated reuse licence.
