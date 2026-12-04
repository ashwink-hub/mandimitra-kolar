import argparse, sys
from . import prices
def main():
    p = argparse.ArgumentParser(prog="mandimitra")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("seed-demo", help="load SYNTHETIC demo prices (never in production)")
    i = sub.add_parser("ingest", help="load an Agmarknet/data.gov.in CSV"); i.add_argument("csv")
    pg = sub.add_parser("purge", help="delete data older than N days"); pg.add_argument("--days", type=int, default=None)
    bk = sub.add_parser("backup", help="consistent copy of the database"); bk.add_argument("out")
    sub.add_parser("retry-partners", help="resend failed partner webhooks (run from cron)")
    s = sub.add_parser("serve"); s.add_argument("--port", type=int, default=8000)
    a = p.parse_args()
    if a.cmd == "seed-demo": prices.seed_demo(); print("demo data loaded")
    elif a.cmd == "ingest": print(prices.ingest_agmarknet_csv(a.csv), "rows loaded")
    elif a.cmd == "purge":
        from . import bookings, config; print(bookings.purge_older_than(a.days or config.RETENTION_DAYS), "advice records purged")
    elif a.cmd == "backup":
        import os, sqlite3; from . import config
        if os.path.exists(a.out): sys.exit("refusing to overwrite " + a.out)
        src, dst = sqlite3.connect(config.DB_PATH), sqlite3.connect(a.out); src.backup(dst); dst.close(); src.close()
        print("backup written to", a.out, "(contains personal data: store encrypted)")
    elif a.cmd == "retry-partners":
        from . import bookings; print(bookings.retry_failed(), "retried")
    else:
        import uvicorn; uvicorn.run("mandimitra.api:app", host="0.0.0.0", port=a.port)
if __name__ == "__main__": sys.exit(main())
