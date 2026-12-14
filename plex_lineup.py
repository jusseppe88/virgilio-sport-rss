"""Private publisher helper. Only return matching channel numbers and clean artwork."""
import base64
from concurrent.futures import ThreadPoolExecutor
import io
import json
import os
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


def get(path, limit=2000000):
    class LocalOnly(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None
    req = urllib.request.Request('http://127.0.0.1:32400' + path,
                                 headers={'X-Plex-Token': os.environ['PLEX_TOKEN']})
    with urllib.request.build_opener(urllib.request.ProxyHandler({}), LocalOnly()).open(req, timeout=6) as response:
        return response.read(limit)


def matching(channels, dvrs, lineup):
    enabled = {(m.get('deviceIdentifier'), m.get('lineupIdentifier'))
               for m in dvrs.findall(".//Dvr[@key='39']/Device[@key='10']//ChannelMapping")
               if m.get('enabled') == '1'}
    current = {f"{number:g}": name for number, name in channels}
    return {c.get('vcn'): c.get('thumb') for c in lineup.iter('Channel')
            if (c.get('vcn'), c.get('id')) in enabled
            and c.get('vcn') in current and current[c.get('vcn')] == c.get('title')}


def artwork(thumb):
    from PIL import Image
    from pathlib import Path
    if thumb and thumb.endswith(".svg"):
        fallback = json.loads(Path(__file__).with_name("svg_fallbacks.json").read_text()).get(thumb)
        if fallback:
            return fallback
    if not thumb:
        return None
    try:
        query = urllib.parse.urlencode(dict(url=thumb, width=192, height=96, upscale=0))
        raw = get('/photo/:/transcode?' + query, 512000)
        with Image.open(io.BytesIO(raw)) as source:
            if max(source.size) > 1024:
                return None
            image = source.convert('RGBA')
        image.thumbnail((192, 96), Image.Resampling.LANCZOS)
        image.info.clear()
        buf = io.BytesIO()
        image.save(buf, 'PNG')
        return base64.b64encode(buf.getvalue()).decode('ascii')
    except (OSError, ValueError):
        return None


if __name__ == '__main__':
    matches = matching(json.load(sys.stdin), ET.fromstring(get('/livetv/dvrs')),
                       ET.fromstring(get('/tv.plex.providers.epg.xmltv:39/lineups/dvr/channels')))
    if not matches:
        raise ValueError('No matching enabled Plex channels')
    with ThreadPoolExecutor(max_workers=6) as pool:
        print(json.dumps(dict(zip(matches, pool.map(artwork, matches.values())))))
