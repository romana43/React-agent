"""Actual localhost conversion and live-clock API, using urllib/http.server."""
import json
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from tools import ToolError, conversion_factor, TIMEZONES
from datetime import datetime, timezone as dt_timezone, timedelta


def clock_snapshot(timezone):
    """Capture actual system clock in a supported fixed-offset timezone."""
    if not isinstance(timezone, str) or timezone not in TIMEZONES:
        raise ToolError("INVALID_TIMEZONE", f"API requires a canonical timezone; got {timezone!r}. Supported: Asia/Karachi, UTC.")
    now = datetime.now(dt_timezone.utc).astimezone(dt_timezone(timedelta(hours=TIMEZONES[timezone])))
    return {"timezone": timezone, "captured_at": now.isoformat(timespec="seconds"),
            "hour": now.hour, "minute": now.minute, "second": now.second,
            "source": "Live system clock (local HTTP API)"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        if self.path not in ("/conversion-factor", "/current-time"):
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 1024:
                raise ValueError("Invalid request length.")
            payload = json.loads(self.rfile.read(length))
            if self.path == "/current-time":
                result = clock_snapshot(payload["timezone"])
            else:
                result = conversion_factor(payload["from_unit"], payload["to_unit"])
            status = 200
        except ToolError as error:
            status, result = 400, {"code": error.code, "message": str(error)}
        except (ValueError, KeyError, TypeError, IndexError):
            status, result = 400, {"code": "INVALID_REQUEST", "message": "Supply the required endpoint arguments."}
        body = json.dumps(result).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def start_api():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    worker.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/conversion-factor"
    finally:
        server.shutdown()
        server.server_close()
        worker.join()


def _post(url, payload):
    request = Request(url, data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=5) as response:
            result = json.load(response)
    except HTTPError as exc:
        try:
            response = json.loads(exc.read())
            code = response.get("code", "API_ERROR")
            message = response.get("message", "Invalid API response")
        except (ValueError, TypeError, AttributeError):
            code, message = "API_ERROR", str(exc)
        finally:
            exc.close()
        raise ToolError(code, f"HTTP {exc.code}: {message}") from exc
    except (URLError, TimeoutError, ValueError, OSError) as exc:
        raise ToolError("API_ERROR", f"Local HTTP API unavailable: {exc}") from exc
    return result


def get_conversion_factor(url, from_unit, to_unit):
    result = _post(url, {"from_unit": from_unit, "to_unit": to_unit})
    if not isinstance(result, dict) or not all(k in result for k in ("factor", "from_unit", "to_unit")):
        raise ToolError("API_ERROR", "API returned invalid data.")
    return {**result, "http_status": 200, "request": "POST /conversion-factor"}


def get_current_time(url, timezone):
    endpoint = url.rsplit("/", 1)[0] + "/current-time"
    result = _post(endpoint, {"timezone": timezone})
    if not isinstance(result, dict) or not all(k in result for k in ("timezone","captured_at","hour","minute","second","source")):
        raise ToolError("API_ERROR", "Clock API returned invalid data.")
    try:
        stamp = datetime.fromisoformat(result["captured_at"])
        if stamp.utcoffset() != timedelta(hours=TIMEZONES[timezone]) or result["timezone"] != timezone:
            raise ValueError("Timezone mismatch")
        if (stamp.hour, stamp.minute, stamp.second) != (result["hour"],result["minute"],result["second"]):
            raise ValueError("Time fields mismatch")
    except (ValueError, TypeError, KeyError) as exc:
        raise ToolError("API_ERROR", "Clock API returned inconsistent time data.") from exc
    return {**result, "http_status": 200, "request": "POST /current-time"}
