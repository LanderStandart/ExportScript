"""Short-lived compatibility actions using the existing Python 3.8 runtime."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from remote_control import (
    apply_config_updates, build_headers, read_client_id, read_config,
    send_config_snapshot,
)


def main():
    root = Path(sys.argv[1]).resolve()
    action = sys.argv[2]
    if action == 'identity':
        config = read_config(root)
        print(json.dumps({'client': read_client_id(config, root),
                          'api_key': build_headers(config, root).get('X-API-Key', '')}))
    elif action == 'configs':
        print(json.dumps({'applied': len(apply_config_updates(root))}))
    elif action == 'snapshot':
        print(json.dumps({'sent': send_config_snapshot(root)}))
    elif action == 'fetch_export_logs':
        from log_files import fetch_export_logs
        with open(sys.argv[3], encoding='utf-8-sig') as handle:
            payload = json.load(handle)
        print(fetch_export_logs(root, str(payload.get('id') or payload.get('command_id')), payload))
    else:
        from native_actions import Actions
        with open(sys.argv[3], encoding='utf-8-sig') as handle:
            payload = json.load(handle)
        if action in ('fetch_export_files', 'fetch_files'):
            print(Actions()._fetch_export_files_command(root, str(payload.get('id') or payload.get('command_id')), payload))
        elif action in ('run_sql_script', 'execute_sql_script'):
            print(Actions()._run_sql_script_command(root, payload))
        else:
            raise ValueError('Unknown action: ' + action)


if __name__ == '__main__':
    main()
