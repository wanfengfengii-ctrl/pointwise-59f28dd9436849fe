from common import Problem, data_of, number
from handoff.storage import load_manifest


def read_close(db, manifest_id):
    manifest_id = number(manifest_id)
    manifest = load_manifest(db, manifest_id)
    if manifest is None:
        raise Problem('unknown_manifest', 404)
    result = {
        'manifest_id': manifest_id,
        'session_id': manifest.session_id,
        'lines': [data_of(line) for line in manifest.lines],
    }
    if manifest.capture_enabled:
        result['capture'] = [data_of(item) for item in manifest.capture]
    return result
