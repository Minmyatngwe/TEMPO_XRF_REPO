#!/usr/bin/env python3
"""Submit, monitor, validate, and combine a configurable Geant4 cluster run."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
import uuid
from typing import Sequence
from datetime import datetime
from zoneinfo import ZoneInfo

finland_zone = ZoneInfo("Europe/Helsinki")


REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from cluster_jobs.cluster_config import (  # noqa: E402
    build_sbatch_command,
    calculate_queue_shape,
    choose_nodes,
    parse_node_list,
    seed_pairs,
    split_events,
    validate_chunks_per_node,
    validate_workers,
)


EVENT = re.compile(r"Event\s+(\d+)")


def _write_json(path: Path, value: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tail(path: Path, size: int = 4_000) -> str:
    if not path.is_file():
        return f"missing log: {path}"
    with path.open("rb") as stream:
        stream.seek(max(0, path.stat().st_size - size))
        return stream.read().decode(errors="replace")


def _new_run_root(config_dir: Path, label: str | None) -> Path:
    suffix = ""
    if label:
        safe_label = re.sub(r"[^A-Za-z0-9_.-]+", "-", label).strip("-.")
        if safe_label:
            suffix = f"_{safe_label}"
    identifier = time.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:8]
    return config_dir / "cluster_runs" / f"{identifier}{suffix}"

FINLAND_TZ = ZoneInfo("Europe/Helsinki")

def finland_now():
    return datetime.now(FINLAND_TZ).isoformat(timespec="seconds")


def _expected_shard_status(shard_id, counts, workers, seeds):
    """Fields that must match a shard's success.json."""
    return {
        "id": shard_id,
        "events": counts[shard_id],
        "workers": workers,
        "seeds": list(seeds[shard_id]),
        "exit_code": 0,
    }


def _update_shard_progress(
    run_root, shard_id, counts, workers, seeds,
    selected_nodes, completed, finished_chunks,
):
    """Read one shard's progress and mark it finished if it has valid output."""
    folder = run_root / f"shard-{shard_id}"

    # Progress from the running simulation.
    try:
        data = json.loads((folder / "progress.json").read_text(encoding="utf-8"))
        value = data.get("completed")

        if type(value) is int and 0 <= value <= counts[shard_id]:
            completed[shard_id] = max(completed[shard_id], value)
    except (OSError, ValueError, AttributeError):
        pass

    # Completed simulations may have a success marker instead.
    try:
        status = json.loads((folder / "success.json").read_text(encoding="utf-8"))
        expected = _expected_shard_status(shard_id, counts, workers, seeds)
        valid = (
            all(status.get(key) == value for key, value in expected.items())
            and status.get("node") in selected_nodes
            and (folder / "simulation.root").is_file()
        )

        if valid:
            completed[shard_id] = counts[shard_id]
            finished_chunks.add(shard_id)
    except (OSError, ValueError, AttributeError):
        pass


def _monitor_slurm_job(job_id, run_root, counts, workers, seeds, selected_nodes):
    """Print event progress until the entire Slurm job leaves squeue."""
    shard_count = len(counts)
    completed = [0] * shard_count
    finished_chunks = set()
    last_progress = -1

    while True:
        for shard_id in range(shard_count):
            if shard_id in finished_chunks:
                continue

            _update_shard_progress(
                run_root, shard_id, counts, workers, seeds,
                selected_nodes, completed, finished_chunks,
            )

            # Keep progress reporting inside this loop, as in the original.
            progress = sum(completed)
            if progress > last_progress:
                print(f"Event {progress}", flush=True)
                last_progress = progress

        try:
            queue = subprocess.run(
                ["squeue", "-h", "-j", job_id, "-o", "%i"],
                capture_output=True,
                text=True,
                timeout=10,
            )
        except subprocess.TimeoutExpired:
            print("Status query timed out; retrying.", flush=True)
            time.sleep(1)
            continue

        if queue.returncode != 0 and "Invalid job id" not in queue.stderr:
            raise RuntimeError(f"squeue failed: {queue.stderr.strip()}")

        if not queue.stdout.strip():
            break

        time.sleep(1)


def _wait_for_shard_markers(run_root, shard_count):
    """Allow up to 30 seconds for NFS to show the shard result files."""
    marker_deadline = time.monotonic() + 30
    while time.monotonic() < marker_deadline:
        if all(
            (run_root / f"shard-{shard_id}" / "success.json").is_file()
            or (run_root / f"shard-{shard_id}" / "failure.json").is_file()
            for shard_id in range(shard_count)
        ):
            break
        time.sleep(0.2)


def _validate_shard_results(run_root, job_id, counts, workers, seeds, selected_nodes):
    """Return successful shard IDs, failures, and valid success markers."""
    successful_ids = []
    failures = []
    statuses = []

    for shard_id in range(len(counts)):
        folder = run_root / f"shard-{shard_id}"
        marker = folder / "success.json"
        log = run_root / "logs" / f"slurm-{job_id}_{shard_id}.log"

        try:
            status = json.loads(marker.read_text(encoding="utf-8"))
            expected = _expected_shard_status(shard_id, counts, workers, seeds)
            mismatches = {
                key: (expected_value, status.get(key))
                for key, expected_value in expected.items()
                if status.get(key) != expected_value
            }

            if mismatches:
                raise ValueError(f"success-marker mismatch: {mismatches}")
            if status.get("node") not in selected_nodes:
                raise ValueError(f"unexpected node: {status.get('node')}")
            if not (folder / "simulation.root").is_file():
                raise FileNotFoundError("simulation.root is missing")

            successful_ids.append(shard_id)
            statuses.append(status)
        except Exception as exc:
            failures.append({
                "id": shard_id,
                "reason": str(exc),
                "log_tail": _tail(log),
            })

    return successful_ids, failures, statuses


def _summarize_nodes(statuses):
    """Calculate per-node chunk counts, event counts, and elapsed nanoseconds."""
    actual_nodes = [status["node"] for status in statuses]
    node_summary = {}

    for status in statuses:
        summary = node_summary.setdefault(
            status["node"],
            {"chunks": 0, "events": 0, "elapsed_ns": 0},
        )
        summary["chunks"] += 1
        summary["events"] += int(status["events"])
        summary["elapsed_ns"] += int(status.get("elapsed_ns", 0))

    return actual_nodes, node_summary


def run_cluster(
    *,
    config_dir: Path,
    total_events: int,
    workers: int,
    nodes: Sequence[str],
    seed_base: int | None = None,
    chunks_per_node: int = 1,
    partition: str | None = None,
    publish: bool = True,
    label: str | None = None,
    time_limit: str | None = None,
) -> dict:
    """Submit, monitor, validate, merge, and optionally publish a cluster run."""
    controller_started = time.monotonic()

    # 1. Validate inputs and decide how many chunks to run.
    config_dir = config_dir.resolve()
    total_events = int(total_events)
    workers = validate_workers(workers)
    chunks_per_node = validate_chunks_per_node(chunks_per_node)
    selected_nodes = parse_node_list(nodes)
    if total_events < 1:
        raise ValueError("Total events must be at least 1.")

    shard_count, max_concurrent = calculate_queue_shape(
        total_events, len(selected_nodes), chunks_per_node,
    )
    counts = split_events(total_events, shard_count)
    if seed_base is None:
        seed_base = secrets.randbelow(1_000_000_000) + 1
    seeds = seed_pairs(seed_base, shard_count)

    # 2. Make an isolated directory for this run.
    for name in ("config.json", "run.mac"):
        if not (config_dir / name).is_file():
            raise FileNotFoundError(f"Compiled run input is missing: {config_dir / name}")

    run_root = _new_run_root(config_dir, label)
    (run_root / "logs").mkdir(parents=True)
    for name in ("config.json", "run.mac"):
        shutil.copy2(config_dir / name, run_root / name)

    # 3. Prepare Slurm submission and save the initial manifest.
    command = build_sbatch_command(
        repo=REPO,
        run_root=run_root,
        total_events=total_events,
        workers=workers,
        nodes=selected_nodes,
        seed_base=seed_base,
        chunks_per_node=chunks_per_node,
        partition=partition,
        time_limit=time_limit,
    )

    manifest = {
        "version": 4,
        "status": "submitting",
        "created_at": finland_now(),
        "config_dir": str(config_dir),
        "run_root": str(run_root),
        "requested_events": total_events,
        "workers_per_node": workers,
        "selected_nodes": list(selected_nodes),
        "chunks_per_node": chunks_per_node,
        "chunk_count": shard_count,
        "max_concurrent_chunks": max_concurrent,
        # Retained for compatibility with the existing validated merger.
        "shard_count": shard_count,
        "event_counts": list(counts),
        "seed_base": seed_base,
        "seed_pairs": [list(pair) for pair in seeds],
        "publish_requested": publish,
        "config_sha256": _sha256(run_root / "config.json"),
        "sbatch_command": command,
    }
    _write_json(run_root / "run_manifest.json", manifest)

    # 4. Cancel the Slurm array if the Python controller receives SIGTERM.
    job_id = None
    previous_sigterm = signal.getsignal(signal.SIGTERM)

    def cancel(_signum, _frame):
        if job_id:
            subprocess.run(["scancel", job_id], check=False)
        raise SystemExit(143)

    signal.signal(signal.SIGTERM, cancel)
    try:
        # 5. Submit the Slurm array and record its job ID.
        submission = subprocess.run(command, check=True, capture_output=True, text=True)
        job_id = submission.stdout.strip().split(";")[0]
        if not job_id.isdecimal():
            raise RuntimeError(f"Unexpected sbatch response: {submission.stdout!r}")
        print(f"JOB_ID {job_id}", flush=True)
        manifest["job_id"] = job_id
        manifest["status"] = "running"
        manifest["submitted_at"] = finland_now()
        _write_json(run_root / "run_manifest.json", manifest)
        slurm_wait_started = time.monotonic()

        print(f"Submitted Slurm job {job_id}", flush=True)
        print(f"Selected nodes: {','.join(selected_nodes)}", flush=True)
        print(
            f"Queued chunks: {shard_count}; maximum concurrent: {max_concurrent}",
            flush=True,
        )
        print(f"Chunk results: {run_root}", flush=True)

        # 6. Track events until no array task remains in the Slurm queue.
        _monitor_slurm_job(job_id, run_root, counts, workers, seeds, selected_nodes)
        manifest["slurm_queue_and_execution_seconds"] = (
            time.monotonic() - slurm_wait_started
        )

        # 7. Allow NFS time to show all shard markers, then validate them.
        _wait_for_shard_markers(run_root, shard_count)
        successful_ids, failures, statuses = _validate_shard_results(
            run_root, job_id, counts, workers, seeds, selected_nodes,
        )
        actual_nodes, node_summary = _summarize_nodes(statuses)

        # 8. Combine all successfully validated chunks.
        merge_started = time.monotonic()
        if successful_ids:
            subprocess.run(
                [
                    sys.executable,
                    str(REPO / "cluster_jobs" / "combine_shards.py"),
                    str(run_root),
                    "--shards",
                    ",".join(map(str, successful_ids)),
                ],
                check=True,
            )
        manifest["merge_seconds"] = time.monotonic() - merge_started

        manifest["successful_shards"] = successful_ids
        manifest["failed_shards"] = failures
        manifest["actual_nodes"] = actual_nodes
        manifest["node_summary"] = node_summary
        manifest["status"] = "failed" if failures else "shards_complete"
        _write_json(run_root / "run_manifest.json", manifest)

        if failures:
            details = "\n\n".join(
                f"Shard {failure['id']}: {failure['reason']}\n{failure['log_tail']}"
                for failure in failures
            )
            raise RuntimeError(
                f"{len(failures)} shard validation failure(s). "
                f"Validated successful shards were merged only as a non-published "
                f"artifact in {run_root}.\n"
                f"{details}"
            )

        # 9. Publish the combined ROOT file if requested.
        source = run_root / "combined_response.root"
        destination = config_dir / "simulation.root"
        if publish:
            if destination.exists():
                raise FileExistsError(f"Result appeared during run: {destination}")
            try:
                os.link(source, destination)
            except OSError:
                shutil.copy2(source, destination)
            manifest["published_result"] = str(destination)

        # 10. Mark the run complete and return its manifest.
        manifest["status"] = "complete"
        manifest["completed_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        manifest["controller_elapsed_seconds"] = time.monotonic() - controller_started
        _write_json(run_root / "run_manifest.json", manifest)

        print(f"Event {total_events}", flush=True)
        print(f"Combined result: {source}", flush=True)
        if publish:
            print(f"Published result: {destination}", flush=True)
        return manifest

    except BaseException as exc:
        # Preserve the existing failure/cancellation bookkeeping.
        if manifest.get("status") != "complete":
            manifest["status"] = (
                "cancelled"
                if isinstance(exc, SystemExit) and exc.code == 143
                else "failed"
            )
            manifest["error"] = str(exc)
            manifest["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
            manifest["controller_elapsed_seconds"] = (
                time.monotonic() - controller_started
            )
            _write_json(run_root / "run_manifest.json", manifest)
        if job_id:
            subprocess.run(
                ["scancel", job_id],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        raise
    finally:
        signal.signal(signal.SIGTERM, previous_sigterm)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config_dir", type=Path)
    parser.add_argument("total_events", type=int)
    parser.add_argument("workers", type=int)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--nodes", help="Comma-separated expanded node names.")
    selection.add_argument("--node-count", type=int, default=None)
    parser.add_argument("--partition")
    parser.add_argument("--seed-base", type=int)
    parser.add_argument("--chunks-per-node", type=int, default=1)
    parser.add_argument("--label")
    parser.add_argument("--no-publish", action="store_true")
    parser.add_argument("--time",type=str,default=None)
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    nodes = choose_nodes(
        explicit=args.nodes,
        count=args.node_count,
        partition=args.partition,
    )
    run_cluster(
        config_dir=args.config_dir,
        total_events=args.total_events,
        workers=args.workers,
        nodes=nodes,
        seed_base=args.seed_base,
        chunks_per_node=args.chunks_per_node,
        partition=args.partition,
        publish=not args.no_publish,
        label=args.label,
        time_limit=args.time
    )


if __name__ == "__main__":
    main()
