import argparse
import os

from dotenv import load_dotenv

from retrieval.service import Library


def main():
    load_dotenv(".env")
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command", choices=["data-download", "data-validate", "index-products", "index-status"]
    )
    parser.add_argument("--limit", type=int, default=os.getenv("RETRIEVAL_LIMIT", "10000"))
    parser.add_argument("--batch", type=int, default=os.getenv("RETRIEVAL_BATCH", "256"))
    parser.add_argument(
        "--encode-batch", type=int, default=os.getenv("RETRIEVAL_ENCODE_BATCH", "32")
    )
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--dataset", choices=["lite", "full"], default="lite")
    args = parser.parse_args()
    library = Library()
    action = {
        "data-download": "download",
        "data-validate": "validate",
        "index-status": "status",
        "index-products": "rebuild" if args.rebuild else "build",
    }[args.command]
    with library.lock():
        result = library.run(
            args.dataset,
            action,
            args.limit,
            args.batch,
            args.encode_batch,
            lambda done, total: print(f"{done}/{total}", flush=True),
        )
        print(result or "Downloaded")


if __name__ == "__main__":
    main()
