"""Export verified Week 12 KV260 summaries without copying raw captures."""
import argparse
import csv
from hashlib import sha256
import json
from statistics import median
from pathlib import Path

MEASUREMENTS = {
    'h5_phien_0_lan_1': 'excluded_base',
    'h5_thu_phy': 'usb_phy_diagnostic',
    'h5_phien_0_lan_2': 'accepted_by_sv1',
    'h5_phien_1': 'excluded_by_sv1',
    'h5_phien_1_lan_2': 'selected_by_sv1',
}


def hash_file(file):
    with file.open('rb') as stream:
        digest = sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def verify(folder, manifest='SHA256SUMS'):
    inventory = folder / manifest
    seen = set()
    for line in inventory.read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        rel = Path(name.removeprefix('*'))
        if rel.is_absolute() or '..' in rel.parts or rel in seen:
            raise ValueError(f'Invalid manifest path {rel}')
        file = folder / rel
        if not file.resolve().is_relative_to(folder.resolve()) or hash_file(file) != digest:
            raise ValueError(f'Invalid hash: {file}')
        seen.add(rel)
    if not seen:
        raise ValueError(f'Empty manifest: {inventory}')
    return hash_file(inventory)


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def read_rows(path):
    with path.open(newline='') as stream:
        return list(csv.DictReader(stream))


def save_json(output, name, data):
    (output / name).write_text(json.dumps(data, indent=2, allow_nan=False)+'\n', encoding='utf-8', newline='\n')


def save_rows(output, name, rows):
    with (output / name).open('x', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def link_summary(folder, state):
    raw = [json.loads(line) for line in (folder/'service/kv260_echo.jsonl').read_text().splitlines()]
    link = [json.loads(line) for line in (folder/'service/kv260_link_events.jsonl').read_text().splitlines()]
    echo = [row for row in raw if row['ev']=='echo']
    ids = [row['request_id'] for row in echo]
    keys = ('t_rx_ms','t_result_ms','t_tx_start_ms','t_tx_done_ms')
    ordered = sum(all(key in row for key in keys) and
                  [row[key] for key in keys] == sorted(row[key] for key in keys) for row in echo)
    connections = sum(row['ev']=='connected' for row in raw)
    mtus = [row['mtu'] for row in raw if row['ev']=='mtu']
    ccc = sum(row['ev']=='ccc_enabled' for row in raw)
    gaps = sum(b != (a+1) % 2**32 for a,b in zip(ids,ids[1:]))
    if state in ('accepted_by_sv1','selected_by_sv1'):
        if len(echo)!=1260 or ordered!=1260 or connections!=9 or mtus!=[247]*9 or ccc!=9 or gaps:
            raise ValueError(f'Unexpected selected capture: {folder}')
    return dict(disposition=state, echoes=len(echo), ack=sum(r['mode']=='ack' for r in echo),
                full=sum(r['mode']=='full' for r in echo), echo_timestamps_ordered=ordered,
                request_id_gaps=gaps, connections=connections, ccc_enabled=ccc, mtus=mtus,
                connection_updates=sum(r['ev']=='conn_update' for r in link),
                phy_updates=sum(r['ev']=='phy_update' for r in link),
                length_updates=sum(r['ev']=='data_len' for r in link))


def block_coverage(root, plan_dir):
    # Compare exact ECHO ordering against the sealed Device plan.
    digests = ('2f6aa8f4cd211ed6967ee3a72ecf7d45d2630a61c37fc05319abc715aa60145f',
               'c442a9faa71d8506afd1684cf60b90f2672dab2756e274d013ed56a68541dda7')
    blocks, reconnects = [], []
    for phase, digest in enumerate(digests):
        name = f'h5_phien_{phase}_lan_2'
        path = plan_dir/f'link_plan_s{phase}.csv'
        if hash_file(path) != digest:
            raise ValueError(f'Wrong Device plan: {path}')
        plan = [r for r in read_rows(path) if r['op'] == 'ECHO']
        folder = root/'h5_gui_chau'/name/'service'
        events = [json.loads(line) for line in (folder/'kv260_echo.jsonl').read_text().splitlines()]
        echo = [row for row in events if row['ev']=='echo']
        if len(plan) != len(echo):
            raise ValueError(f'{name}: unexpected ECHO count')
        grouped = {}
        for expected, actual in zip(plan,echo):
            if (actual['length'],actual['mode']) != (int(expected['a']),('ack' if int(expected['b']) & 1 else 'full')):
                raise ValueError(f'{name}: ECHO differs at plan row {expected["index"]}')
            grouped.setdefault((expected['block'],expected['state_name']),[]).append(actual)
        for (block,state), cases in grouped.items():
            blocks.append(dict(phase=phase,block=block,state=state,echoes=len(cases),
                               ack=sum(r['mode']=='ack' for r in cases),
                               full=sum(r['mode']=='full' for r in cases),
                               echo_ms_p50=median(r['t_tx_done_ms']-r['t_rx_ms'] for r in cases)))
        by_type = {ev:{row['connection']:row['t_ms'] for row in events if row['ev']==ev}
                   for ev in ('disconnected','connected','ccc_enabled')}
        for n in range(2,10):
            start = by_type['disconnected'][n-1]
            reconnects.append(dict(phase=phase,connection=n,
                disconnect_to_connected_ms=by_type['connected'][n]-start,
                disconnect_to_ccc_ms=by_type['ccc_enabled'][n]-start))
    return blocks,reconnects


def export(root, output, plan_dir):
    h6, h7 = root/'h6', root/'h7'
    inventory = {f'h6_{name}':verify(h6/name)
                 for name in ('timing','labels','report','reference_lan_2','diagnostic')}
    for name in ('t6','t7'):
        inventory[f'h7_{name}'] = verify(h7/'runtime_received'/name,'sha256sum_results.txt')
    inventory['h7_models'] = verify(h7,'khoa/xmodel.sha256')
    inventory['h4_archive'] = verify(root/'h4_1612/ho_so_cuoi','H4_RAW_SHA256SUMS')
    links = {}
    for name, state in MEASUREMENTS.items():
        folder = root/'h5_gui_chau'/name
        inventory[name] = verify(folder)
        links[name] = link_summary(folder,state)

    preflight = read_json(h7/'build/provenance/fp32_preflight.json')
    build = read_rows(h7/'build/summary.csv')
    models = [{key:row[key] for key in ('split','status','classification','model_sha256')} for row in build]
    locked = (h7/'khoa/xmodel.sha256').read_text().splitlines()
    if ([int(x['split']) for x in models]!=list(range(10)) or len(locked)!=10 or
        any(row['model_sha256']!=line.split()[0] or row['status']!='PASS_HOST_ONLY'
            or row['classification']!='HAS_DPU_AND_CPU' for row,line in zip(models,locked))):
        raise ValueError('Model audit and locked inventory disagree')
    statuses = {name:read_json(h7/'runtime_received'/name/'status.json') for name in ('t6','t7')}
    if any(record['status']!='PASS' for record in statuses.values()):
        raise ValueError('Package A board check failed')
    h6_summary = read_json(h6/'report/summary.json')
    h6_summary['raw_manifests'] = {k:inventory[f'h6_{v}'] for k,v in
                                   [('timing','timing'),('labels','labels'),('reference','reference_lan_2')]}
    output.mkdir(parents=True)
    save_json(output,'h5_summary.json', links)
    blocks,reconnects = block_coverage(root,plan_dir)
    save_rows(output,'h5_echo_by_block.csv',blocks)
    save_rows(output,'h5_reconnect.csv',reconnects)
    save_json(output,'h6_summary.json',h6_summary)
    save_rows(output,'h6_label_check.csv',[
        {key:row[key] for key in ('path','dataset','sample_id','label_python','label_board','match','decoder_bytes_match')}
        for row in read_rows(h6/'report/label_parity.csv')])
    save_json(output,'h7_summary.json',dict(checkpoint_sha256=preflight['checkpoint_sha256'],
        manifest_sha256=preflight['manifest_sha256'],fp32_pairs=sum(len(s['samples']) for s in preflight['splits']),
        fp32_failed_samples=preflight['failed_samples'],
        calibration_split=preflight['calibration_split'],calibration_samples_per_split=1000,
        model_audit=models,**statuses))
    save_rows(output,'h7_t6_comparison.csv',read_rows(h7/'runtime_received/t6/comparison.csv'))
    save_json(output,'provenance.json',dict(schema_version=1, source_inventory_sha256=inventory,
        h5_service_commit='9cf29e76391a30fa865d1ca231d69d991eb64e9d',
        h5_handoff_zip_sha256=hash_file(root/'H5_KV260_gui_Chau.zip'),
        exporter_sha256=hash_file(Path(__file__))))
    files = sorted(output.iterdir())
    (output/'sha256sum_export.txt').write_text(
        ''.join(f'{hash_file(path)}  {path.name}\n' for path in files), newline='\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--plan',type=Path,default=Path('results/week11/device/plan'))
    args = parser.parse_args()
    export(args.input,args.output,args.plan)
