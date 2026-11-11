"""Update helper for the native service; Python 3.8, standard library only.

The existing export interpreter is used solely for ZIP handling. Code updates
are opt-in so legacy installations do not receive incompatible Python sources.
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
import zipfile
import subprocess


def blocked(relative, manifest, client):
    policy = manifest.get('update_policy') or {}
    if not isinstance(policy, dict):
        policy = {}
    rules = [policy.get('default', {}), policy.get('*', {})]
    clients = policy.get('clients') or policy.get('points') or {}
    if isinstance(clients, dict):
        rules.append(clients.get(client, {}))
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        for key in ('blocked_modules', 'modules'):
            values = rule.get(key) or []
            if isinstance(values, str):
                values = values.replace(';', ',').split(',')
            for module in values:
                if relative.lower().startswith('modules/' + str(module).strip('/').lower() + '/'):
                    return True
        for key in ('blocked_paths', 'paths'):
            values = rule.get(key) or []
            if isinstance(values, str):
                values = values.replace(';', ',').split(',')
            for path in values:
                path = str(path).replace('\\', '/').strip('/')
                if relative == path or relative.startswith(path + '/'):
                    return True
    if relative.startswith('modules/hyperion2/'):
        allowed = (policy.get('module_clients') or {}).get('hyperion2', [])
        return client not in [str(value) for value in allowed]
    return False


def apply(root, manifest_path, archive_path, client, update_code):
    root = os.path.realpath(root)
    with open(manifest_path, 'r', encoding='utf-8-sig') as handle:
        manifest = json.load(handle)
    digest = hashlib.sha256()
    with open(archive_path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    expected = str(manifest.get('sha256') or '').lower()
    if not expected or digest.hexdigest() != expected:
        raise ValueError('Package SHA256 mismatch or missing checksum')
    # Reuse the declared release allowlist without importing its runtime code.
    import ast
    builder = os.path.join(root, 'tools', 'build_update_package.py')
    code_files = set()
    if update_code:
        if not os.path.isfile(builder):
            raise ValueError('Code updates require tools/build_update_package.py allowlist')
        with open(builder, encoding='utf-8-sig') as handle:
            tree = ast.parse(handle.read())
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'SERVICE_UPDATE_FILES' for t in node.targets):
                code_files = set(ast.literal_eval(node.value))
    backup = os.path.join(root, 'backup', 'native_updates', time.strftime('%Y%m%d_%H%M%S'))
    copied = []
    with zipfile.ZipFile(archive_path) as archive:
        selected = []
        for member in archive.infolist():
            name = member.filename.replace('\\', '/')
            parts = name.split('/')
            if name.startswith('/') or ':' in name or '..' in parts:
                raise ValueError('Unsafe archive member: ' + name)
            if member.is_dir():
                continue
            if member.file_size > 100 * 1024 * 1024:
                raise ValueError('Archive member too large')
            if name == 'service/export_schedule.txt' or name.endswith('.ini'):
                continue
            # The native runtime uses only its own source/config-independent files.
            allowed = name.startswith('service/native/') or name in ('StandartExportService.exe', 'StandartExportService.exe.config') or (update_code and (name in code_files or name.startswith('service/')))
            if not allowed or blocked(name, manifest, client):
                continue
            target = os.path.realpath(os.path.join(root, *parts))
            if os.path.commonpath([root, target]) != root:
                raise ValueError('Target escapes project')
            if name == 'StandartExportService.exe':
                target += '.pending'
            selected.append((member, target))
        # Verify all compressed data before changing any application file.
        with tempfile.TemporaryDirectory(prefix='native_stage_', dir=os.path.dirname(archive_path)) as staging:
            for index, (member, target) in enumerate(selected):
                staged = os.path.join(staging, str(index))
                with archive.open(member) as source, open(staged, 'wb') as dest:
                    shutil.copyfileobj(source, dest)
            try:
                for index, (member, target) in enumerate(selected):
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    old = os.path.join(backup, member.filename.replace('/', os.sep))
                    if os.path.exists(target):
                        os.makedirs(os.path.dirname(old), exist_ok=True)
                        shutil.copy2(target, old)
                    copied.append((target, old))
                    shutil.copy2(os.path.join(staging, str(index)), target)
            except Exception:
                for target, old in reversed(copied):
                    if os.path.isfile(old):
                        shutil.copy2(old, target)
                    elif os.path.exists(target):
                        os.remove(target)
                raise
    # Track native updater separately; retain the Python application's VERSION
    # unless its sources were explicitly selected for update.
    version_path = os.path.join(root, 'VERSION' if update_code else 'log/native_package_version')
    with open(version_path, 'w', encoding='utf-8') as handle:
        handle.write(str(manifest['version']) + '\n')
    print('Update applied: {0} file(s), backup={1}'.format(len(copied), backup))


def finish(root):
    name = 'StandartExportScript'
    pending = os.path.join(root, 'StandartExportService.exe.pending')
    target = os.path.join(root, 'StandartExportService.exe')
    subprocess.call(['sc.exe', 'stop', name])
    for attempt in range(60):
        result = subprocess.check_output(['sc.exe', 'query', name])
        if b'STOPPED' in result:
            break
        time.sleep(1)
    else:
        raise RuntimeError('Service did not stop; pending EXE retained')
    for attempt in range(30):
        try:
            shutil.copy2(target, target + '.previous')
            os.replace(pending, target)
            break
        except PermissionError:
            time.sleep(1)
    else:
        subprocess.call(['sc.exe', 'start', name])
        raise RuntimeError('EXE still in use; pending update retained')
    if subprocess.call(['sc.exe', 'start', name]):
        shutil.copy2(target + '.previous', target)
        subprocess.call(['sc.exe', 'start', name])
        raise RuntimeError('New service failed to start; previous EXE restored')


if __name__ == '__main__':
    if sys.argv[1] == '--finish':
        finish(os.path.realpath(sys.argv[2]))
    else:
        apply(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5] == '1')
