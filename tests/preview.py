import argparse
import datetime as dt
from functools import partial
from http import server
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
AREAS = {
    'HSR Layout': [12.91, 77.64],
    'Koramangala': [12.94, 77.62],
    'Whitefield': [12.97, 77.75],
    'Bellandur': [12.93, 77.67],
    'Indiranagar': [12.98, 77.64],
    'Sarjapur Road': [12.91, 77.69],
}
ROOM = 'Room in shared flat'
FLAT = 'Whole flat for rent'


def sample_rows(now):
    for number in range(108):
        area, location = tuple(AREAS.items())[number % len(AREAS)]
        sample_id = f'f{number:05d}'
        yield {
            'id': sample_id,
            'kind': ROOM if number < 72 else FLAT,
            'city': 'Bangalore',
            'loc': area,
            'lat': location[0],
            'lng': location[1],
            'posted': (now - dt.timedelta(days=1)).isoformat(),
            'rent': 10000 + number * 731,
            'depositAmt': 30000,
            'maint': 800,
            'for': ('Female', 'Male', 'Any')[(number // 3) % 3],
            'bhk': ('1BHK', '2BHK', '3BHK')[number % 3],
            'furn': ('Fully furnished', 'Semi furnished')[number % 2],
            'bath': ('Attached', 'Common')[number % 2],
            'costs': {'setup_cost': 6000, 'cook': 1500, 'maid': 600},
            'tags': ['Veg only' if number % 2 else 'Non-veg OK'],
            'poster': sample_id,
            'photos': [],
            'summary': 'Synthetic listing for the local preview.',
        }


def build_preview(checkout):
    archive = checkout / 'product.tar'
    with archive.open('wb') as target:
        subprocess.run(['git', 'archive', '--format=tar', 'HEAD'], cwd=ROOT, stdout=target, check=True)
    with tarfile.open(archive) as tree:
        tree.extractall(checkout, filter='data')
    archive.unlink()

    site = checkout / 'hfsite'
    (site / 'server').mkdir()
    now = dt.datetime.now(ZoneInfo('Asia/Kolkata')).replace(tzinfo=None, microsecond=0)
    data = {'rows': list(sample_rows(now)), 'gifs': {}, 'places': {},
            'metro': [], 'built': now.isoformat()}
    (site / 'data.json').write_text(json.dumps(data))
    (checkout / 'geo' / 'geo.json').write_text(json.dumps({'loc': AREAS}))
    env = dict(os.environ, HF_NOW=now.isoformat(), HF_APP_FAST='0', HF_NO_STATE='1',
               HF_BROKER_FEED=str(checkout / 'sample-broker-catalog.json'),
               HF_BROKER_OUT=str(site / 'brokers'))
    for script in ('build_pages.py', 'build_site.py', 'build_brokers.py'):
        subprocess.run([sys.executable, script], cwd=site, env=env, check=True)
    if (checkout / 'tests' / 'public-privacy.test.py').exists():
        subprocess.run([sys.executable, checkout / 'tests' / 'public-privacy.test.py'], check=True)
    return site


class PreviewHandler(server.SimpleHTTPRequestHandler):
    def list_directory(self, path):
        self.send_error(404)
        return None

    def end_headers(self):
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                         "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                         "connect-src 'self'; frame-src 'none'; form-action 'self'")
        super().end_headers()

    def send_json(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == '/api/me':
            self.send_json(200, {'user': None, 'saved': [], 'closed': []})
        elif path == '/api/stats':
            self.send_json(200, {})
        elif path.startswith('/api/listing/'):
            self.send_json(200, {'need': 'login', 'phone': False})
        elif path.startswith('/api/'):
            self.send_json(503, {'detail': 'This service is unavailable in the local preview.'})
        else:
            super().do_GET()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--build-only', action='store_true')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='hiflatmate-preview-') as folder:
        site = build_preview(Path(folder))
        if not args.build_only:
            handler = partial(PreviewHandler, directory=str(site))
            with server.ThreadingHTTPServer(('127.0.0.1', args.port), handler) as httpd:
                print(f'http://127.0.0.1:{args.port}/', flush=True)
                httpd.serve_forever()


if __name__ == '__main__':
    main()
