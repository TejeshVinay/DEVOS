from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from multiprocessing.connection import Client
import os
import subprocess
import sys
import time
import sqlite3
from contextlib import closing, contextmanager
from unittest.mock import patch
import unittest

from devos.controller import ControllerAPI, ControllerError
from devos.ipc import ControllerService, LocalClient, IPCError


class IPCTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.db = self.root/'project.db'
        self.state = self.root/'controller'
        ControllerAPI(self.db).open_project(self.root,'IPC fixture')
        self.services = []
        self.addCleanup(self.stop_services)

    def start_service(self):
        service = ControllerService(self.state,{str(self.db.resolve()):self.db},self.root/'owner.db')
        failures = []
        def run():
            try:
                service.run()
            except Exception as exc:
                failures.append(exc)
                service.ready.set()
        thread = Thread(target=run,daemon=True)
        thread.start()
        self.assertTrue(service.ready.wait(8),'service did not become ready')
        if failures:
            raise failures[0]
        self.services.append((service,thread))
        return service

    def client(self):
        return LocalClient(self.state,str(self.db.resolve()))

    def stop_services(self):
        for service,thread in reversed(self.services):
            if thread.is_alive():
                LocalClient(self.state,str(self.db.resolve())).call('shutdown')
                thread.join(5)
                self.assertFalse(thread.is_alive(),'service did not stop')

    def test_reconnect_and_durable_command_receipts_across_restart(self):
        _, first_thread = (self.start_service(), self.services[-1][1])
        first = self.client().call('plan_run',['Create an issue tracker'],command_id='request-1')
        second = self.client().call('plan_run',['Create an issue tracker'],command_id='request-1')
        self.assertEqual(first,second)
        self.client().call('shutdown'); first_thread.join(5)
        self.start_service()
        self.assertEqual(self.client().call('plan_run',['Create an issue tracker'],command_id='request-1'),first)
        self.assertEqual(len(self.client().call('run_history')),1)
        self.assertEqual(self.client().call('snapshot')['project']['description'],'IPC fixture')

    def test_authentication_rejects_invalid_key_without_killing_service(self):
        self.start_service()
        bad = self.client(); bad.key = bytes(32)
        with self.assertRaises(IPCError):
            bad.call('snapshot')
        self.assertEqual(self.client().call('snapshot')['usage'],'UNKNOWN')

    def test_conflicting_command_and_unexposed_method_fail_closed(self):
        self.start_service()
        self.client().call('add_developer',['D4'],command_id='add-1')
        with self.assertRaisesRegex(IPCError,'COMMAND_CONFLICT'):
            self.client().call('add_developer',['D5'],command_id='add-1')
        with self.assertRaisesRegex(IPCError,'METHOD_NOT_ALLOWED'):
            self.client().call('_launch',['arbitrary-command'])
        peer = LocalClient(self.state,'different-project')
        with self.assertRaisesRegex(IPCError,'UNKNOWN_PROJECT'):
            peer.call('snapshot')
        self.assertEqual(len(self.client().call('roster_state')),4)

    def test_unknown_project_preserves_code_and_explains_database_mismatch(self):
        self.start_service()
        unknown=self.root/'unregistered.db'
        api=ControllerAPI.connect(unknown,self.state)
        with self.assertRaises(ControllerError) as caught:
            api.open_project(self.root,'Must not be created')
        self.assertEqual(caught.exception.code,'UNKNOWN_PROJECT')
        self.assertIn(str(unknown),str(caught.exception))
        self.assertIn(str(self.db),str(caught.exception))
        self.assertIn('--db',str(caught.exception))
        self.assertFalse(unknown.exists())
        self.assertEqual(self.client().call('snapshot')['project']['description'],'IPC fixture')

    @unittest.skipUnless(os.name=='nt','Windows path identity')
    def test_ambiguous_project_alias_is_rejected(self):
        with self.assertRaisesRegex(IPCError,'PROJECT_ALIAS_CONFLICT'):
            ControllerService(self.state,{'Alias':self.db,'ALIAS':self.root/'other.db'},self.root/'owner.db')

    @unittest.skipUnless(os.name=='nt','Windows path identity')
    def test_windows_case_and_separator_variants_use_explicitly_registered_project(self):
        self.start_service()
        # Change the registration spelling too: both allowlist and request must
        # normalize, without changing the durable mutation payload/receipt ID.
        service=self.services[-1][0]
        registered={str(self.db.resolve()).upper():self.db}
        # Start from the public constructor rather than changing its allowlist.
        self.client().call('shutdown'); self.services[-1][1].join(5)
        service=ControllerService(self.state,registered,self.root/'owner.db')
        thread=Thread(target=service.run,daemon=True); thread.start()
        self.assertTrue(service.ready.wait(5))
        self.services.append((service,thread))
        peer=LocalClient(self.state,str(self.db.resolve()).lower().replace('\\','/'))
        try:
            first=peer.call('add_developer',['D4'],command_id='case-request')
            self.assertEqual(peer.call('add_developer',['D4'],command_id='case-request'),first)
            self.assertEqual(self.client().call('roster_state')[-1]['name'],'D4')
            with self.assertRaisesRegex(IPCError,'UNKNOWN_PROJECT'):
                LocalClient(self.state,str(self.root/'different.db')).call('open_project',[str(self.root),'Denied'])
            self.assertFalse((self.root/'different.db').exists())
        finally:
            LocalClient(self.state,next(iter(registered))).call('shutdown')
            thread.join(5)

    def test_second_controller_cannot_own_same_state_directory(self):
        self.start_service()
        duplicate = ControllerService(self.state,{str(self.db.resolve()):self.db},self.root/'owner.db')
        with self.assertRaisesRegex(IPCError,'OWNER_BUSY'):
            duplicate.run()

    def test_same_owner_database_cannot_be_served_from_two_endpoints(self):
        self.start_service()
        duplicate = ControllerService(self.root/'another-endpoint',{str(self.db.resolve()):self.db},self.root/'owner.db')
        errors=[]
        def run():
            try:
                duplicate.run()
            except Exception as exc:
                errors.append(exc); duplicate.ready.set()
        thread=Thread(target=run,daemon=True); thread.start()
        self.assertTrue(duplicate.ready.wait(5))
        if not errors:
            LocalClient(duplicate.state_dir,str(self.db.resolve())).call('shutdown')
        thread.join(5)
        self.assertEqual([str(error) for error in errors],['OWNER_BUSY'])

    def test_disconnected_untrusted_peer_does_not_stop_service(self):
        self.start_service()
        client = self.client()
        connection = Client(client.address,family='AF_PIPE' if os.name=='nt' else 'AF_UNIX',authkey=None)
        connection.close()
        self.assertEqual(self.client().call('snapshot')['usage'],'UNKNOWN')

    def test_deeply_nested_untrusted_packet_does_not_stop_service(self):
        self.start_service()
        client=self.client()
        with Client(client.address,family='AF_PIPE' if os.name=='nt' else 'AF_UNIX',authkey=None) as peer:
            peer.send_bytes(b'['*3000+b']'*3000)
            if peer.poll(3):
                try:
                    peer.recv_bytes(4096)
                except (EOFError,OSError):
                    pass
        self.assertEqual(self.client().call('snapshot')['usage'],'UNKNOWN')

    def test_descriptor_does_not_contain_plaintext_authentication_key(self):
        self.start_service()
        key = self.client().key
        descriptor = (self.state/'endpoint.json').read_bytes()
        self.assertNotIn(key.hex().encode(),descriptor)
        self.assertNotIn(key,descriptor)

    @unittest.skipUnless(os.name=='nt','Windows ACL probe')
    def test_controller_refuses_world_readable_state_directory(self):
        self.state.mkdir()
        subprocess.run(['icacls',str(self.state),'/grant','*S-1-1-0:(OI)(CI)R'],capture_output=True,check=True)
        with self.assertRaises(PermissionError):
            self.start_service()

    def test_controller_proxy_reconstructs_snapshots_and_events(self):
        self.start_service()
        api = ControllerAPI.connect(self.db,self.state)
        self.assertEqual(api.snapshot().usage,'UNKNOWN')
        self.assertEqual(api.stream(0)[0].type,'PROJECT_OPENED')
        api.add_developer('D4')
        self.assertEqual(api.roster_state()[-1]['name'],'D4')
        with self.assertRaisesRegex(Exception,'native'):
            api.advance_meeting('pending')

    def test_unfinished_command_is_not_replayed_after_service_restart(self):
        from devos.ipc import CommandReceipts
        path=self.root/'receipts.db'; store=CommandReceipts(path); effects=[]
        def operation():
            effects.append('one effect')
            raise RuntimeError('simulated crash after effect')
        with self.assertRaises(RuntimeError):
            store.execute('id',['intent'],operation)
        recovered=CommandReceipts(path)
        with self.assertRaisesRegex(IPCError,'COMMAND_UNCONFIRMED'):
            recovered.execute('id',['intent'],operation)
        self.assertEqual(effects,['one effect'])

    def test_unserializable_mutation_result_is_uncertain_not_a_retriable_rejection(self):
        from devos.ipc import CommandReceipts
        store=CommandReceipts(self.root/'receipts.db'); effects=[]
        def operation():
            effects.append('one effect')
            return object()
        with self.assertRaisesRegex(IPCError,'COMMAND_UNCONFIRMED'):
            store.execute('id',['intent'],operation)
        with self.assertRaisesRegex(IPCError,'COMMAND_UNCONFIRMED'):
            store.execute('id',['intent'],operation)
        self.assertEqual(effects,['one effect'])

    def test_receipt_write_failure_after_mutation_retains_uncertain_identity(self):
        from devos.ipc import CommandReceipts
        store=CommandReceipts(self.root/'receipts.db'); effects=[]; original=store._db; calls=0
        @contextmanager
        def faulty_db():
            nonlocal calls
            calls+=1
            if calls==2:
                raise sqlite3.OperationalError('simulated disk failure after effect')
            with original() as db:
                yield db
        with patch.object(store,'_db',faulty_db):
            with self.assertRaisesRegex(IPCError,'COMMAND_UNCONFIRMED'):
                store.execute('id',['intent'],lambda: effects.append('one effect'))
        with self.assertRaisesRegex(IPCError,'COMMAND_UNCONFIRMED'):
            store.execute('id',['intent'],lambda: effects.append('duplicate effect'))
        self.assertEqual(effects,['one effect'])

    def test_delayed_reply_cannot_remove_newer_matching_pending_intent(self):
        self.start_service(); api=ControllerAPI.connect(self.db,self.state)
        original=LocalClient.call
        def interleaved(client,method,args=(),kwargs=None,*,command_id=None):
            result=original(client,method,args,kwargs,command_id=command_id)
            with closing(sqlite3.connect(api.intent_path)) as db, db:
                db.execute("UPDATE pending_intent SET id='newer-command' WHERE id=?",(command_id,))
            return result
        with patch.object(LocalClient,'call',interleaved):
            api.plan_run('An intentional repeated request')
        with closing(sqlite3.connect(api.intent_path)) as db:
            self.assertEqual(db.execute('SELECT id FROM pending_intent').fetchall(),[('newer-command',)])

    @unittest.skipUnless(os.name=='nt','Windows ACL probe')
    def test_controller_refuses_world_readable_owner_database(self):
        path=self.root/'owner.db'; path.touch()
        subprocess.run(['icacls',str(path),'/grant','*S-1-1-0:R'],capture_output=True,check=True)
        with self.assertRaises(PermissionError):
            self.start_service()

    def test_confirmed_rejection_can_be_retried_after_preconditions_change(self):
        self.start_service()
        api=ControllerAPI.connect(self.db,self.state)
        with self.assertRaises(Exception):
            api.set_developer_available('D4',True)
        api.add_developer('D4')
        self.assertEqual(api.set_developer_available('D4',True)['state'],'active')

    def test_cli_service_outlives_client_and_stops_explicitly(self):
        process=subprocess.Popen([sys.executable,'-B','-m','devos','--db',str(self.db),'serve',
            '--controller-state',str(self.state),'--owner-db',str(self.root/'owner.db')],
            stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True)
        try:
            deadline=time.monotonic()+8
            while not (self.state/'endpoint.json').exists() and process.poll() is None and time.monotonic()<deadline:
                time.sleep(0.02)
            self.assertTrue((self.state/'endpoint.json').exists(),'CLI controller did not start')
            self.assertEqual(self.client().call('snapshot')['usage'],'UNKNOWN')
            self.assertIsNone(process.poll())
            self.client().call('shutdown')
            _,error=process.communicate(timeout=5)
            self.assertEqual(process.returncode,0,error)
        finally:
            if process.poll() is None:
                process.terminate(); process.wait(timeout=5)
            process.stderr.close()
