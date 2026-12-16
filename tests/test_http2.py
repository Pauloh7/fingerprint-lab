import h2.config
import h2.connection
import h2.settings

from fplab.http2 import parse_client_frames


def client_bytes(settings: dict[int, int], window_increment: int | None) -> bytes:
    """Frames a real HTTP/2 client (the h2 library) sends for one GET."""
    conn = h2.connection.H2Connection(config=h2.config.H2Configuration(client_side=True))
    conn.local_settings = h2.settings.Settings(client=True, initial_values=settings)
    conn.initiate_connection()
    if window_increment:
        conn.increment_flow_control_window(window_increment)
    conn.send_headers(
        1,
        [(":method", "GET"), (":authority", "localhost"), (":scheme", "https"), (":path", "/"),
         ("user-agent", "test"), ("accept", "*/*")],
        end_stream=True,
    )
    return conn.data_to_send()


def test_akamai_fingerprint_from_real_frames():
    data = client_bytes({1: 65536, 2: 0, 4: 6291456, 6: 262144}, window_increment=15663105)
    fp = parse_client_frames(data)
    assert fp is not None
    settings, window, priority, pseudo = fp.akamai().split("|")
    assert set(settings.split(";")) >= {"1:65536", "2:0", "4:6291456", "6:262144"}
    assert window == "15663105"
    assert priority == "0"
    assert pseudo == "m,a,s,p"
    assert fp.to_dict()["header_order"][-2:] == ["user-agent", "accept"]


def test_missing_window_update_is_00():
    fp = parse_client_frames(client_bytes({4: 65535}, window_increment=None))
    assert fp is not None and fp.akamai().split("|")[1] == "00"


def test_incomplete_input_returns_none():
    data = client_bytes({4: 65535}, window_increment=None)
    assert parse_client_frames(data[:-5]) is None
    assert parse_client_frames(b"GET / HTTP/1.1\r\n\r\n") is None
