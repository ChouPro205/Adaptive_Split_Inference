#!/bin/bash
# Run on KV260. Keep each split's logs in a separate directory.
(
    if [ "$#" -lt 4 ]; then
        printf 'Usage: bash %s SPLIT PREPARED LOCK RUNS [S0C_STREAM S0C_SHA256]\n' "$0" >&2
        exit 2
    fi
    split=$1
    prepared=$2
    lock=$3
    runs=$4
    case "$split:$#" in
        [0-9]:4) selection=(--splits "$split") ;;
        s0c:6) selection=(--part s0c --s0c-stream "$5" --s0c-sha256 "$6") ;;
        *) printf 'SPLIT must be 0 to 9, or s0c with stream and SHA-256\n' >&2; exit 2 ;;
    esac
    mkdir -p "$runs" &&
    slot="$runs/$split" &&
    mkdir "$slot" &&
    {
        source_dir="$(cd "$(dirname "$0")" && pwd)" &&
        worker_dir="$(cat /home/root/asi_week10_phien_dang_dung.txt)" &&
        python=/home/root/asi_week8/venv_ble/bin/python &&
        cpu_ops="$("$python" -c 'import json,sys; print(json.load(open(sys.argv[1]))["cpu_ops"])' "$worker_dir/d2_environment.json")" &&
        "$python" -B "$source_dir/run_ds2_dpu.py" "${selection[@]}" \
            --prepared "$prepared" \
            --deploy /home/root/asi_week12_h7/asi_h7_runtime/deploy \
            --runner "$worker_dir/build/asi-cache-worker" \
            --cpu-op-dir "$cpu_ops" --lock "$lock" --output "$slot/results"
        status=$?
        printf '%s\n' "$status" > "$slot/exit_code.txt"
        test "$status" -eq 0
    } > "$slot/console.log" 2>&1
)
