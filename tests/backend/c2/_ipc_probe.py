"""Lightweight, spawn-importable diagnostic target for IPC tests only.

Keep this module independent of pytest, backend application composition, OCR
libraries and test fixtures so Windows child startup need not import them.
"""

import time


def malformed_message_then_stall(conn):
    """Send one complete pipe message containing invalid JSON, then stay alive."""
    conn.send_bytes(b"{")
    while True:
        time.sleep(3600)
