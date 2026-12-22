"""Command line: python -m mrisk [download | report | serve]"""
import argparse

from . import data, limits, pipeline, report
from .config import RESULTS_DIR


def main():
    parser = argparse.ArgumentParser(prog="mrisk", description="Market risk engine")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("download", help="download the latest market data")
    sub.add_parser("report", help="calculate everything and write the daily report")
    serve = sub.add_parser("serve", help="start the API and dashboard")
    serve.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    if args.command == "download":
        data.download(force=True)
    elif args.command == "report":
        data.download()  # only fetches files that are missing
        result = pipeline.run()
        pipeline.export(result)
        limits.append_log(RESULTS_DIR / "limit_log.csv", result["as_of"], result["limits"]["checks"])
        print(f"As of {result['as_of']}")
        for v in result["var"].values():
            print(f"  {v['label']:<32} VaR {v['var']:>10,.0f}   ES {v['es']:>10,.0f}")
        for c in result["limits"]["checks"]:
            print(f"  {c['label']:<32} {c['utilisation']:>6.0%} of limit   {c['status']}")
        print(f"Report: {report.write(result)}")
    else:
        import uvicorn
        uvicorn.run("mrisk.api:app", host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
