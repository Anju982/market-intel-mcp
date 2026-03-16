import sys
import os
import json
import argparse
import asyncio
from typing import List, Dict, Any

# Ensure we can import app
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.ticker_cache import TickerCache

def main():
    parser = argparse.ArgumentParser(description="Ticker Cache Admin CLI")
    subparsers = parser.add_subparsers(dest="command", help="Commands")

    # Stats
    subparsers.add_parser("stats", help="Show cache stats")

    # Search
    search_parser = subparsers.add_parser("search", help="Search the cache")
    search_parser.add_argument("query", help="Query string")
    search_parser.add_argument("--threshold", type=float, default=0.82, help="Similarity threshold")

    # Invalidate
    inv_parser = subparsers.add_parser("invalidate", help="Invalidate a key")
    inv_parser.add_argument("key", help="Canonical key to remove")

    # Export
    exp_parser = subparsers.add_parser("export", help="Export cache to JSON")
    exp_parser.add_argument("output", help="Output file path")

    # Import
    imp_parser = subparsers.add_parser("import", help="Import cache from JSON")
    imp_parser.add_argument("input", help="Input file path")

    args = parser.parse_args()
    
    cache = TickerCache()

    if args.command == "stats":
        print(json.dumps(cache.stats(), indent=2))

    elif args.command == "search":
        result = cache.search(args.query, threshold=args.threshold)
        if result:
            print(json.dumps(result, indent=2))
        else:
            print("No match found.")

    elif args.command == "invalidate":
        count = cache.invalidate(args.key)
        print(f"Invalidated {count} entries.")

    elif args.command == "export":
        if not cache.collection:
            print("Cache not initialized.")
            return
            
        results = cache.collection.get()
        export_data = []
        for i in range(len(results["ids"])):
            export_data.append({
                "id": results["ids"][i],
                "document": results["documents"][i],
                "metadata": results["metadatas"][i]
            })
            
        with open(args.output, "w") as f:
            json.dump(export_data, f, indent=2)
        print(f"Exported {len(export_data)} entries to {args.output}")

    elif args.command == "import":
        if not cache.collection:
            print("Cache not initialized.")
            return
            
        with open(args.input, "r") as f:
            import_data = json.load(f)
            
        ids = [item["id"] for item in import_data]
        docs = [item["document"] for item in import_data]
        metas = [item["metadata"] for item in import_data]
        
        cache.collection.upsert(ids=ids, documents=docs, metadatas=metas)
        print(f"Imported {len(import_data)} entries from {args.input}")

    else:
        parser.print_help()

if __name__ == "__main__":
    main()
