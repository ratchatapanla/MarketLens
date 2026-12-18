"""Build from the bundled snapshot. Publish only after validation."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import duckdb
from src import data_profiling
from src.etl import run_etl, transform
from src.warehouse import build_warehouse as wh, phase_3_6_dimension_mart as mart

ROOT = Path(__file__).resolve().parent


def stage(db, work):
    sources = json.loads(Path('data/staging/extraction_manifest.json').read_text('utf8'))['sources']
    counts = {}
    for record in sources:
        path = Path(record['source_path'])
        name = 'stg_' + path.stem.removeprefix('olist_').removesuffix('_dataset')
        if not name.isidentifier():
            raise ValueError(name)
        target = work / path.name
        if path.suffix == '.csv':
            db.execute(f"""CREATE TABLE {name} AS SELECT 'Olist' AS source_system, *
                FROM read_csv(?, all_varchar=true, parallel=false, sample_size=-1)""", [str(path)])
            db.table(name).project('* EXCLUDE(source_system)').write_csv(str(target), header=True)
        else:
            ibge = 'ibge' in name
            source = 'IBGE' if ibge else 'Nager.Date'
            rows = json.loads(path.read_bytes())
            db.execute(f"""CREATE TABLE {name} AS SELECT ? AS source_system, *
                FROM read_json_auto(?, format='array')""", [source, str(path)])
            if ibge:
                db.execute(f"DELETE FROM {name} WHERE D1C NOT SIMILAR TO '[0-9]+'")
            payload = db.execute(f"SELECT to_json(t) FROM (SELECT * EXCLUDE(source_system) FROM {name}) t").fetchall()
            target.write_text(json.dumps((rows[:1] if ibge else []) + [json.loads(x[0]) for x in payload]), 'utf8')
        counts[name] = db.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
        if counts[name] != (record['row_count'] if path.suffix == '.csv' else len(rows)-int(ibge)):
            raise ValueError(f'Stage count mismatch: {name}')
    return counts


def main():
    os.chdir(ROOT)
    if data_profiling.main():
        raise RuntimeError('Profiling failed')
    with TemporaryDirectory(dir=ROOT) as tmp:
        work = Path(tmp)
        with duckdb.connect(str(work/'stage.db')) as db:
            counts = stage(db, work)
        transform.STAGED = work
        staging = Path('data/staging')
        before = set(staging.glob('phase_3_3_*'))
        if run_etl.main():
            raise RuntimeError('Transformation failed')
        folder, = set(staging.glob('phase_3_3_*')) - before
        wh.RUN_ID = folder.name.removeprefix('phase_3_3_')
        wh.RUN_DIR = ROOT/'data/processed'/folder.name
        wh.MANIFEST = folder/'transformation_manifest.json'
        paths = [wh.DB_PATH, wh.VALIDATION_PATH, wh.REPORT_PATH]
        wh.DB_PATH, wh.VALIDATION_PATH, wh.REPORT_PATH = [work/p.name for p in paths]
        if not wh.build()['passed']:
            raise RuntimeError('Warehouse validation failed')
        with duckdb.connect(str(wh.DB_PATH)) as db:
            db.execute(f"ATTACH '{work.name}/stage.db' AS raw_stage (READ_ONLY)")
            for table in counts:
                db.execute(f'CREATE TABLE {table} AS FROM raw_stage.{table}')
            stats = mart.apply(db)
            from src.finish import publish
            publish(db, counts, stats)
        for p in paths:
            (work/p.name).replace(p)
    print('MarketLens PASS')


if __name__ == '__main__':
    main()

