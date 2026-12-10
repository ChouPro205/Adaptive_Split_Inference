#!/bin/bash
(
    bundle="$(cd "$(dirname "$0")" && pwd)" &&
    cd "$bundle" &&
    mkdir logs &&
    {
        sha256sum -c DELIVERY.sha256 &&
        test "$(uname -m)" = aarch64 &&
        export PATH="/usr/sbin:/sbin:$PATH" &&
        xdputil query &&
        w10="$(cat /home/root/asi_week10_phien_dang_dung.txt)" &&
        py=/home/root/asi_week8/venv_ble/bin/python &&
        cpu="$("$py" -c 'import json,sys; print(json.load(open(sys.argv[1]))["cpu_ops"])' "$w10/d2_environment.json")" &&
        "$py" -B "$bundle/source/edge/server/week12/run_ds2_dpu.py" \
            --prepared "$bundle/prepared" \
            --deploy /home/root/asi_week12_h7/asi_h7_runtime/deploy \
            --runner "$w10/build/asi-cache-worker" \
            --cpu-op-dir "$cpu" \
            --lock "$bundle/xmodel_lock_package_a_h7.json" \
            --s0c-stream "$bundle/s0c_stream.csv" \
            --output "$bundle/results"
        rc=$?
        printf '%s\n' "$rc" > "$bundle/logs/exit_code.txt"
        test "$rc" -eq 0
    } > "$bundle/logs/console.log" 2>&1
)
