"""Offline, local Flask and Socket.IO regression checks."""
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

class SmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = Path.cwd()
        cls.temp = tempfile.TemporaryDirectory()
        os.chdir(cls.temp.name)
        from app import app, socketio, ADMIN_PASSWORD
        cls.app, cls.socketio, cls.password = app, socketio, ADMIN_PASSWORD

    @classmethod
    def tearDownClass(cls):
        os.chdir(cls.before)
        cls.temp.cleanup()

    def test_public_and_protected_routes(self):
        client = self.app.test_client()
        for path in ('/', '/manifest.json', '/sw.js', '/static/studio.css',
                     '/static/icons/icon-192.png', '/static/icons/icon-512.png',
                     '/health', '/stats'):
            with self.subTest(path=path):
                with client.get(path) as response:
                    self.assertEqual(response.status_code, 200)
        for path in ('/admin', '/api/admin/stats'):
            self.assertEqual(client.get(path).status_code, 403)
            self.assertEqual(client.get(path, query_string={'pw': self.password}).status_code, 200)

    def test_match_cancel_signal_and_leave(self):
        a, b = [self.socketio.test_client(self.app) for _ in range(2)]
        try:
            a.emit('find_partner', {'tag': 'music'})
            self.assertTrue(any(x['name'] == 'waiting' for x in a.get_received()))
            a.emit('cancel_search')
            self.assertEqual(self.app.test_client().get('/health').json['waiting'], 0)
            b.emit('find_partner', {'tag': 'music'})
            self.assertTrue(any(x['name'] == 'waiting' for x in b.get_received()))
            a.emit('find_partner', {'tag': 'music'})
            ar = next(x for x in a.get_received() if x['name'] == 'matched')
            br = next(x for x in b.get_received() if x['name'] == 'matched')
            room = ar['args'][0]['room']
            self.assertEqual(room, br['args'][0]['room'])
            a.emit('signal', {'room': room, 'signal': {'type': 'offer', 'sdp': 'test'}})
            self.assertTrue(any(x['name'] == 'signal' for x in b.get_received()))
            b.emit('leave_room', {'room': room})
            self.assertTrue(any(x['name'] == 'partner_left' for x in a.get_received()))
        finally:
            a.disconnect()
            b.disconnect()

if __name__ == '__main__':
    unittest.main()
