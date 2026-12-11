"""Regression tests for page readiness and the native DRC result consumed by --freeze."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import eda_cli
import v2_refreeze as freeze


class FreezeGateTests(unittest.TestCase):
    def test_freeze_writes_only_for_explicitly_accepted_native_drc(self):
        geom = {'badPin': [], 'badSym': [], 'namedCount': 0, 'parts': 1, 'wires': 2}
        text = 'PROTEL NETLIST 2.0\n[\nDESIGNATOR\nR1\nSupplier Part\nC123\nValue\n10k\n]\n'
        for result, passed in (([], True), ([{'type': 'warn'}], True),
                               ([{'type': 'warn'}] * 300 + [{'type': 'error'}], False),
                               ([{'type': 'fatalError'}], False), ([{}], False), (None, False),
                               (False, False), ({'ok': True}, False)):
            with tempfile.TemporaryDirectory() as folder:
                cfg = {'pages': [['example', 'page-test']], 'netlist_dir': folder,
                       'freeze_glob': 'FREEZE*', 'freeze_format': 'FREEZE-{tag}.enet.txt'}
                with mock.patch.object(freeze, 'load_project', return_value=cfg), \
                     mock.patch.object(freeze.eda_cli, 'remember_doc'), \
                     mock.patch.object(freeze.v2_rows, 'ex', side_effect=[geom, {'s':text}, result]), \
                     mock.patch.object(sys, 'argv', ['freeze', '--freeze']), \
                     contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as exit_code:
                    freeze.main()
                self.assertEqual(exit_code.exception.code, 0 if passed else 1)
                self.assertEqual(len(list(Path(folder).glob('*'))), 2 if passed else 0)

    @unittest.skipUnless(shutil.which('node'), 'Node unavailable: skip JS execution')
    def test_delayed_or_changed_active_page_never_reaches_the_payload(self):
        js = eda_cli.open_page_js(json.dumps('expected')) + "return 'payload';"
        harness = """
        const fn=new (Object.getPrototypeOf(async function(){}).constructor)('eda', process.argv[1]);
        (async()=>{
          for(const [tab,ready,uuid,type,ok] of [
            [null,true,'expected',1,false],['t',false,'expected',1,false],
            ['t',true,'other',1,false],['t',true,'expected',3,false],['t',true,'expected',1,true]]) {
            const eda={dmt_EditorControl:{openDocument:async()=>tab,waitForDocumentReady:async()=>ready},
              dmt_SelectControl:{getCurrentDocumentInfo:async()=>({uuid,documentType:type})}};
            let reached=false;
            try { reached=await fn(eda)==='payload'; } catch {}
            if(reached!==ok)process.exit(1);
          }
        })();
        """
        subprocess.run([shutil.which('node'), '-e', harness, js], check=True, capture_output=True)

    def test_save_false_is_a_failure_and_targets_the_expected_page(self):
        with mock.patch.object(eda_cli, 'ex', return_value=False) as invoke:
            with self.assertRaises(eda_cli.CliError):
                eda_cli.save_page('sample-page')
        self.assertIn('sample-page', invoke.call_args.args[0])
