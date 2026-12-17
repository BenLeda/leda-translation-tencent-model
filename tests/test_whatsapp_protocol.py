from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "extension" / "whatsapp_protocol.js"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_whatsapp_message_id_compatibility_and_underscore_round_trip():
    script = """
const p = require(%s);
const cases = [
  p.parseMessageId('false_5511999999999@c.us_AAA'),
  p.parseMessageId('true_123456@g.us_AAA_111@lid', {allowGroups: true}),
  p.parseMessageId('true_12345@c.us_AAA__part__abc'),
  p.parseMessageId('false_123456@g.us_AAA')
];
process.stdout.write(JSON.stringify(cases));
""" % json.dumps(str(PROTOCOL))
    output = subprocess.check_output(["node", "-e", script], text=True)
    first, group, underscored, rejected = json.loads(output)

    assert first["fromMe"] is False
    assert first["chatId"] == "5511999999999@c.us"
    assert group["id"] == "AAA"
    assert group["participant"] == "111@lid"
    assert underscored["id"] == "AAA__part__abc"
    assert underscored["canonicalKey"] == "true_12345@c.us_AAA__part__abc"
    assert rejected is None
