from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import quote

from mz.config import Settings
from mz.ingest import download_media


def test_yt_dlp_downloads_real_local_fixture_to_managed_media(video_samples, tmp_path):
    source = video_samples["cut"]
    original = source.read_bytes()
    settings = Settings(tmp_path / "library")
    settings.prepare()
    handler = partial(SimpleHTTPRequestHandler, directory=str(source.parent))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/{quote(source.name)}"
            managed, name = download_media(url, settings)
        finally:
            server.shutdown()
            worker.join(timeout=5)
    assert name.endswith(".mp4")
    assert managed.parent == settings.data_dir / "media"
    assert managed.read_bytes() == original == source.read_bytes()
    assert list((settings.data_dir / "tmp").iterdir()) == []

