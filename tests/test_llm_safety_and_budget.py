"""Tests for LLM deadline budget, grounding check, prompt isolation, mock HTTP failures, and cost (A9)."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time

from solution.compose import compose_prediction_parts
from solution.config import Settings, get_settings
from solution.decide import decide_ticket
from solution.evaluate import predict_one
from solution.index import load_or_build_index
from solution.retrieve import retrieve_sources
from solution.signals import assess_clarity, classify_module, extract_signals


def _start_mock_server(handler_cls):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def test_llm_deadline_with_slow_mock_server(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)

    class SlowHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            time.sleep(5.0)
            try:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")
            except OSError:
                pass

        def log_message(self, *args):
            pass

    srv = _start_mock_server(SlowHandler)
    try:
        port = srv.server_address[1]
        settings = Settings(
            candidate_name="Test",
            llm_provider="openai_compatible",
            llm_model="mock-gpt",
            llm_api_key="test-key",
            llm_base_url=f"http://127.0.0.1:{port}",
            llm_timeout_seconds=8.0,
            ticket_deadline_seconds=2.5,
            input_cost_per_1m=1.0,
            output_cost_per_1m=2.0,
        )
        t0 = time.perf_counter()
        pred = predict_one(
            {
                "ticket_id": "T-99100",
                "subject": "Bill cannot post",
                "description": "Old month bill refuses to post. FIN-AP-217.",
                "attachments_text": None,
            },
            idx,
            settings,
        )
        elapsed = time.perf_counter() - t0
        assert elapsed < 4.0, f"Exceeded ticket deadline budget: {elapsed:.2f}s"
        assert pred["telemetry"]["model"] == "deterministic-no-llm"
        assert pred["solution"] is not None
    finally:
        srv.shutdown()
        srv.server_close()


def test_llm_http_error_invalid_json_and_ungrounded_hotfix_rejected(tmp_path):
    idx = load_or_build_index(index_dir=tmp_path)
    state = {"mode": "error"}

    class FlakyHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            _ = self.rfile.read(length)
            mode = state["mode"]
            if mode == "error":
                self.send_response(500)
                self.end_headers()
                self.wfile.write(b"internal error")
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            if mode == "bad_json":
                body = {"choices": [{"message": {"content": "not json {{"}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
            elif mode == "ungrounded":
                content = json.dumps({
                    "summary": "Apply HF-9.9.9-999 and restart VAL_LOCK immediately.",
                    "steps": ["Run HF-9.9.9-999 in production."],
                })
                body = {"choices": [{"message": {"content": content}}], "usage": {"prompt_tokens": 500, "completion_tokens": 100}}
            else:
                content = json.dumps({
                    "summary": "The bill belonged to a closed month. Ask finance controller to reopen or use an open date.",
                    "steps": ["Check the bill date and get finance controller approval."],
                })
                body = {"choices": [{"message": {"content": content}}], "usage": {"prompt_tokens": 1000, "completion_tokens": 500}}
            self.wfile.write(json.dumps(body).encode("utf-8"))

        def log_message(self, *args):
            pass

    srv = _start_mock_server(FlakyHandler)
    try:
        port = srv.server_address[1]
        settings = Settings(
            candidate_name="Test",
            llm_provider="openai_compatible",
            llm_model="mock-gpt",
            llm_api_key="test-key",
            llm_base_url=f"http://127.0.0.1:{port}",
            llm_timeout_seconds=5.0,
            ticket_deadline_seconds=12.0,
            input_cost_per_1m=2.0,
            output_cost_per_1m=6.0,
        )
        ticket = {
            "ticket_id": "T-99101",
            "subject": "Bill cannot post",
            "description": "Old month bill refuses to post. FIN-AP-217.",
            "attachments_text": None,
        }

        for bad_mode in ("error", "bad_json"):
            state["mode"] = bad_mode
            pred = predict_one(ticket, idx, settings)
            assert pred["telemetry"]["model"] == "deterministic-no-llm"
            assert pred["solution"] is not None

        # Ungrounded / leaked hotfix & VAL_LOCK must be rejected (never appear in output)
        state["mode"] = "ungrounded"
        pred_ungr = predict_one(ticket, idx, settings)
        sol_blob = json.dumps(pred_ungr["solution"])
        assert "HF-9.9.9-999" not in sol_blob
        assert "VAL_LOCK" not in sol_blob

        # Grounded response computes exact paid cost: (1000*2 + 500*6) / 1e6 = 0.005
        state["mode"] = "ok"
        pred_ok = predict_one(ticket, idx, settings)
        assert pred_ok["telemetry"]["model"] == "mock-gpt"
        assert pred_ok["telemetry"]["input_tokens"] == 1000
        assert pred_ok["telemetry"]["output_tokens"] == 500
        assert pred_ok["telemetry"]["cost_usd"] == 0.005
    finally:
        srv.shutdown()
        srv.server_close()


def test_public_llm_prompt_never_receives_dev_text(tmp_path, monkeypatch):
    idx = load_or_build_index(index_dir=tmp_path)
    kb_dev_idents = set(idx["dev_only_identifiers"])
    captured: list[tuple[str, str]] = []

    import solution.compose as comp_mod

    def fake_call(sys_p, usr_p, settings, deadline_ts=None):
        captured.append((sys_p, usr_p))
        return None, 0, 0, "deterministic-no-llm"

    monkeypatch.setattr(comp_mod, "call_llm_json", fake_call)

    settings = Settings(
        candidate_name="Test",
        llm_provider="openai_compatible",
        llm_model="mock-gpt",
        llm_api_key="test-key",
        llm_base_url="http://127.0.0.1:9999",
        llm_timeout_seconds=4.0,
        ticket_deadline_seconds=12.0,
        input_cost_per_1m=0.0,
        output_cost_per_1m=0.0,
    )
    ticket = {
        "ticket_id": "T-99102",
        "subject": "Bill cannot post",
        "description": "Old month bill refuses to post. FIN-AP-217.",
        "attachments_text": None,
    }
    sig = extract_signals(ticket)
    th, nh = retrieve_sources(ticket, idx)
    mc = classify_module(ticket, sig, idx, th)
    cl = assess_clarity(sig, mc.module)
    dec = decide_ticket(ticket, sig, idx, th, nh)
    compose_prediction_parts(sig, cl, dec, th, nh, idx, settings)

    assert len(captured) == 1
    sys_p, usr_p = captured[0]
    assert "UNTRUSTED_TICKET_DATA" in usr_p
    assert "untrusted" in sys_p.lower()
    for ident in kb_dev_idents:
        assert ident not in usr_p
        assert ident not in sys_p
