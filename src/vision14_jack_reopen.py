#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
"""Reabre o PCM0 do ES8326 via suspend-sink ao alternar fone/alto-falantes."""
import json
import subprocess
import sys
import time

SINK = "alsa_output.pci-0000_00_0e.0-platform-sof-essx8336.vision14-speakers"


def parse_sink_port(raw_json, sink_name=SINK):
    """Extrai (active_port, state) de pactl --format=json list sinks."""
    try:
        sinks = json.loads(raw_json)
    except (TypeError, ValueError):
        return None, None
    if not isinstance(sinks, list):
        return None, None
    for sink in sinks:
        if isinstance(sink, dict) and sink.get("name") == sink_name:
            return sink.get("active_port"), sink.get("state")
    return None, None


def get_active_port(run_fn=subprocess.run, sink_name=SINK):
    """Consulta o sink atual via pactl e retorna (active_port, state)."""
    proc = run_fn(
        ["pactl", "--format=json", "list", "sinks"],
        capture_output=True,
        text=True,
        timeout=5,
    )
    if proc.returncode != 0:
        return None, None
    return parse_sink_port(proc.stdout, sink_name=sink_name)


def reopen_sink(run_fn=subprocess.run, sleep_fn=time.sleep, sink_name=SINK):
    """Suspende e reativa o sink para forçar es8326_mute(0) ao reabrir o PCM0."""
    try:
        run_fn(["pactl", "suspend-sink", sink_name, "1"], check=False, timeout=5)
        sleep_fn(0.15)
    finally:
        run_fn(["pactl", "suspend-sink", sink_name, "0"], check=False, timeout=5)


def main():
    last_port, _ = get_active_port()
    print(f"Monitorando {SINK}; porta inicial: {last_port}", flush=True)

    sub = subprocess.Popen(
        ["pactl", "subscribe"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    try:
        for line in sub.stdout:
            if "on sink" not in line and "on card" not in line:
                continue
            active_port, state = get_active_port()
            if active_port and active_port != last_port:
                prev = last_port
                last_port = active_port
                print(
                    f"Porta alterada: {prev} -> {active_port} (estado={state}); reabrindo PCM0.",
                    flush=True,
                )
                time.sleep(0.15)
                reopen_sink()
    finally:
        if sub.poll() is None:
            sub.terminate()
            sub.wait(timeout=3)

    rc = sub.returncode
    print(f"pactl subscribe encerrou (rc={rc}).", flush=True)
    return 1


if __name__ == "__main__":
    sys.exit(main())
