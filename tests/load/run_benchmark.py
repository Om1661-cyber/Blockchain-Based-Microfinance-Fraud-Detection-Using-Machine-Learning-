"""
JanSeva Microfinance Performance & Concurrency Benchmark Runner
==============================================================
Runs concurrent requests against the FastAPI backend using HTTPX, measuring:
- Request throughput (RPS)
- Latency percentiles (P50, P90, P95, P99)
- Endpoint breakdown: Auth, Loans Query, ML Scoring, Blockchain Audit, Metrics Scrape

Usage:
    py tests/load/run_benchmark.py --concurrency 10 --iterations 50
"""

import argparse
import asyncio
import time
import statistics
import sys
import httpx


async def benchmark_endpoint(client: httpx.AsyncClient, method: str, url: str, headers: dict = None, json_data: dict = None, form_data: dict = None):
    start = time.perf_counter()
    try:
        if method == "POST":
            if form_data:
                res = await client.post(url, data=form_data, headers=headers, timeout=10.0)
            else:
                res = await client.post(url, json=json_data, headers=headers, timeout=10.0)
        else:
            res = await client.get(url, headers=headers, timeout=10.0)
        elapsed = (time.perf_counter() - start) * 1000.0  # ms
        return res.status_code, elapsed
    except Exception as e:
        elapsed = (time.perf_counter() - start) * 1000.0
        return 0, elapsed


async def main():
    parser = argparse.ArgumentParser(description="JanSeva Benchmark Runner")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="Base URL of backend")
    parser.add_argument("--concurrency", type=int, default=10, help="Concurrent workers")
    parser.add_argument("--iterations", type=int, default=30, help="Iterations per worker")
    args = parser.parse_args()

    print("================================================================")
    print(" JanSeva Microfinance Performance & Concurrency Benchmark")
    print(f" Target: {args.base_url} | Concurrency: {args.concurrency} | Iterations: {args.iterations}")
    print("================================================================")

    async with httpx.AsyncClient(base_url=args.base_url) as client:
        # 1. Warmup & Health check
        try:
            h = await client.get("/health")
            if h.status_code != 200:
                print(f"[!] Target backend not healthy: {h.status_code}")
                return
        except Exception as e:
            print(f"[!] Could not connect to {args.base_url}: {e}")
            print("    Please ensure FastAPI backend is running.")
            return

        # 2. Authenticate
        auth_res = await client.post("/api/auth/login", data={"username": "officer@janseva.org", "password": "OfficerPass123!"})
        if auth_res.status_code != 200:
            print(f"[!] Authentication failed: {auth_res.text}")
            return
        token = auth_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Benchmark scenarios
        scenarios = [
            ("Health Probe", "GET", "/health", None, None),
            ("Prometheus Metrics Scrape", "GET", "/metrics", headers, None),
            ("Reviewer Queue Query", "GET", "/api/loans?status=MANUAL_REVIEW", headers, None),
            ("Cross-Institution Borrower Check", "GET", "/api/blockchain/borrower-check/1", headers, None),
        ]

        for name, method, path, h_dict, body in scenarios:
            latencies = []
            status_codes = []
            bench_start = time.perf_counter()

            async def worker():
                for _ in range(args.iterations):
                    sc, el = await benchmark_endpoint(client, method, path, headers=h_dict, json_data=body)
                    latencies.append(el)
                    status_codes.append(sc)

            tasks = [asyncio.create_task(worker()) for _ in range(args.concurrency)]
            await asyncio.gather(*tasks)
            total_duration = time.perf_counter() - bench_start

            total_requests = len(latencies)
            success_count = sum(1 for c in status_codes if 200 <= c < 400)
            rps = total_requests / total_duration if total_duration > 0 else 0

            latencies.sort()
            p50 = statistics.median(latencies) if latencies else 0
            p90 = latencies[int(len(latencies) * 0.90)] if latencies else 0
            p95 = latencies[int(len(latencies) * 0.95)] if latencies else 0
            p99 = latencies[int(len(latencies) * 0.99)] if latencies else 0

            print(f"\nScenario: {name} [{method} {path}]")
            print(f"  Requests:    {total_requests} (Success: {success_count}/{total_requests})")
            print(f"  Duration:    {total_duration:.2f}s | Throughput: {rps:.1f} RPS")
            print(f"  P50 Latency: {p50:.2f} ms")
            print(f"  P90 Latency: {p90:.2f} ms")
            print(f"  P95 Latency: {p95:.2f} ms")
            print(f"  P99 Latency: {p99:.2f} ms")

    print("\n================================================================")
    print("[+] Benchmark Run Complete!")
    print("================================================================")


if __name__ == "__main__":
    asyncio.run(main())
