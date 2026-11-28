import base64
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask
from werkzeug.exceptions import BadRequest, Conflict, ServiceUnavailable

from app.chainmaker import ChainMaker, ChainPending, parse_response


def response(content, contract_code=0):
    return json.dumps({"contract_result": {
        "code": contract_code,
        "result": base64.b64encode(content.encode("utf-8")).decode("ascii"),
    }})


class ChainMakerTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        root = Path(self.directory.name)
        executable = root / "cmc"
        config = root / "sdk.yml"
        executable.touch()
        config.touch()
        self.app = Flask(__name__)
        self.app.config.update(CMC_PATH=str(executable), CMC_WORKDIR=str(root),
                               SDK_CONFIG_PATH=str(config), CONTRACT_NAME="cc71", CHAIN_ID="chain1")
        self.context = self.app.app_context()
        self.context.push()
        self.addCleanup(self.context.pop)
        self.adapter = ChainMaker()

    def test_noisy_stdout_and_single_certificate_becomes_array(self):
        certificate = {"cert_id": "cert_TEST_001_abcd1234", "school_name": "测试高校"}
        output = 'startup {not json}\n' + response(json.dumps(certificate, ensure_ascii=False)) + '\nlog end'
        completed = subprocess.CompletedProcess([], 0, stdout=output, stderr="")
        with patch("app.chainmaker.subprocess.run", return_value=completed) as process:
            self.assertEqual(self.adapter.query(cert_id=certificate["cert_id"]), [certificate])
        command = process.call_args.args[0]
        self.assertIn("get", command)
        self.assertIn("--contract-name=cc71", command)
        self.assertNotIn("--sync-result=true", command)
        self.assertEqual(process.call_args.kwargs["cwd"], Path(self.directory.name))

    def test_omitted_zero_codes_from_actual_cmc_format(self):
        self.assertEqual(parse_response('{"contract_result":{"message":"Success","result":"W10="}}')["contract_result"]["result"], "W10=")

    def test_contract_error_despite_process_exit_zero(self):
        completed = subprocess.CompletedProcess([], 0, stdout=response("证书已撤销", 1), stderr="")
        with patch("app.chainmaker.subprocess.run", return_value=completed):
            with self.assertRaises(Conflict):
                self.adapter.revoke("cert_TEST_001_abcd1234", "TEST", "operator")

    def test_write_timeout_keeps_generated_transaction_id(self):
        with patch("app.chainmaker.subprocess.run", side_effect=subprocess.TimeoutExpired("cmc", 75)) as process:
            with self.assertRaises(ChainPending) as raised:
                self.adapter.call("issueCertificate", {}, write=True)
        self.assertRegex(raised.exception.tx_id, r"^[a-f0-9]{32}$")
        self.assertIn("--tx-id=" + raised.exception.tx_id, process.call_args.args[0])
        self.assertEqual(process.call_count, 1)

    def test_invalid_read_response_does_not_use_mock(self):
        completed = subprocess.CompletedProcess([], 1, stdout="", stderr="network error")
        with patch("app.chainmaker.subprocess.run", return_value=completed):
            with self.assertRaises(ServiceUnavailable):
                self.adapter.list_all()

    def test_successful_write_followed_by_failed_read_is_pending(self):
        with patch.object(self.adapter, "call", return_value=("证书颁发成功，证书ID:cert_TEST_001_abcd1234", "test_tx")) as invoke:
            with patch.object(self.adapter, "query", side_effect=ServiceUnavailable()):
                with self.assertRaises(ChainPending) as raised:
                    self.adapter.issue({"student_id": "TEST_001", "name": "TestStudent"}, "school")
        self.assertEqual(raised.exception.cert_id, "cert_TEST_001_abcd1234")
        self.assertEqual(raised.exception.tx_id, "test_tx")
        self.assertEqual(invoke.call_count, 1)

    def test_invalid_name_rejected_before_submission(self):
        with patch("app.chainmaker.subprocess.run") as process:
            with self.assertRaises(BadRequest):
                self.adapter.issue({"student_id": "TEST_001", "name": "测试"}, "school")
        process.assert_not_called()


if __name__ == "__main__":
    unittest.main()
