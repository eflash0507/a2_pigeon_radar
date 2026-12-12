"""Independent fake Npcap reader + unchanged Controller; no real capture."""
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

workspace = os.environ.get('A2_RADAR_TEST_WORKSPACE')
if not workspace:
    raise unittest.SkipTest('Optional distance fixtures require A2_RADAR_TEST_WORKSPACE')
ROOT = Path(workspace)
sys.path.insert(0, str(ROOT))
STAGING = Path(__file__).resolve().parents[1]
CODE = Path(os.environ.get('A2_DISTANCE_CODE',
    str(STAGING/'prototypes/contact_distance') if (STAGING/'prototypes/contact_distance').exists()
    else str(ROOT/'prototypes/contact_distance')))
SERVICE = Path(os.environ.get('A2_RADAR_TEST_SERVICE',
    str(STAGING/'backend/radar_service.py') if (STAGING/'backend/radar_service.py').exists()
    else str(STAGING/'radar_service.py')))

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    return value

from prototypes.contact_distance.tests import test_runtime as runtime_fixtures
from prototypes.contact_distance.tests.test_runtime import FLOW, DEVICE, own_state
from prototypes.contact_distance import bindings
# Exercise the service under test, including the isolated installer copy.
bindings.BACKEND = SERVICE.resolve().parent
bindings.load()
acq_module = module('prototypes.contact_distance.autonomous_acquisition',
                   CODE/'autonomous_acquisition.py')
shared = module('prototypes.contact_distance.shared_service',
                CODE/'shared_service.py')
service_module = module('_autonomous_distance_service', SERVICE)
view_module = module('_autonomous_distance_view', CODE/'shared_view.py')


class AutonomousDistanceTests(unittest.TestCase):
    def setUp(self):
        runtime_fixtures.RuntimeTests.setUpClass()
        self.fixture = runtime_fixtures.RuntimeTests('test_initialization_and_interface_listing_never_open_capture')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'last.json'
        self.now = 20.0
        self.events, self.sounds = [], []
        self.observer = None
        def observer(roster):
            self.observer = shared.SharedDistanceObserver(roster, self.path,
                dependencies=self.fixture.deps, clock=lambda:self.now,
                monotonic=self.fixture.monotonic)
            return self.observer
        self.service = service_module.RadarService(self.events.append,
            play_sound=lambda *args:self.sounds.append(args), distance_observer_factory=observer)
        self.addCleanup(self.service.close)
        self.patch = patch.object(service_module, 'decode_player_record', self.fixture.deps.decode)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.main_flow = FLOW+'#9'

    def start_poc(self, seed=True):
        if seed:
            self.fixture.capture.items.put((11.0, b'seed'))
        self.observer.start(DEVICE)
        self.assertTrue(self.fixture.capture.read_entered.wait(1))
        if seed:
            self.assertTrue(self.fixture.pipelines[0].seeded.wait(1))
        self.publish()

    def primary(self, body=b'synthetic-contact', at=11.0, flow=None):
        self.service._record(flow or self.main_flow, '45 36', body, at)

    def publish(self):
        self.fixture.monotonic.value += .25
        self.observer.tick()
        self.service.snapshot()

    def distance(self):
        return self.events[-1]['players'][0]['distance']

    def test_start_opens_original_controller_and_primary_messages_do_not_feed_it(self):
        self.primary()
        self.start_poc(seed=False)
        acquisition = self.observer._acquisition
        self.assertIsInstance(acquisition.controller, acq_module.Controller)
        self.assertEqual(acquisition.controller.model.stats['records'], 0)
        self.assertEqual(len(self.fixture.apis), 1)
        self.assertEqual(self.fixture.apis[0].opens, [DEVICE])
        self.assertEqual(self.distance()['state'], 'missing')

    def test_same_receipt_links_different_local_keys_and_publishes_same_values(self):
        self.primary()
        self.start_poc()
        document = json.loads(self.path.read_text(encoding='utf-8'))
        poc = document['contacts'][0]
        self.assertNotEqual(poc['key'], self.events[-1]['players'][0]['key'])
        self.assertEqual(self.distance()['approximateMeters'], .13)
        for field in ('approximateMeters','ownAgeSeconds','contactAgeSeconds','state'):
            self.assertEqual(self.distance()[field], poc[field])
        self.assertEqual(self.distance()['observedAt'], document['observedAt'])
        reader = view_module.SharedViewController(self.path, clock=lambda:self.now)
        self.assertEqual(reader.view()['contacts'][0]['approximateMeters'], self.distance()['approximateMeters'])
        self.assertTrue(reader.close())
        self.assertTrue(self.observer._acquisition.controller.view()['running'])

    def test_poc_first_then_primary_also_links(self):
        self.start_poc()
        self.primary()
        self.publish()
        self.assertEqual(self.distance()['approximateMeters'], .13)

    def test_primary_reset_cannot_erase_autonomous_own_state(self):
        self.primary()
        self.start_poc()
        before = self.observer._acquisition.controller.view()['own']
        self.service._reset(self.main_flow, 'tcp_reset')
        self.assertEqual(self.observer._acquisition.controller.view()['own'], before)
        self.assertEqual(self.service.roster.snapshot(), [])
        self.primary(at=12.0)
        self.publish()
        self.assertEqual(self.distance()['state'], 'missing')

    def test_identity_change_and_own_movement_use_only_original_poc_model(self):
        self.primary()
        self.start_poc()
        controller = self.observer._acquisition.controller
        # A synthetic own absolute observation, with the original tracker/formula.
        moved = own_state(12.0)
        moved['lastPosition']['coordinates']['x'] = 110.0
        with controller._lock:
            with patch.object(controller.model.roster, 'own_snapshot', return_value=[moved]), \
                 patch.object(controller.model.roster, 'observe_own_record', return_value=True):
                controller._record(FLOW, '2A 38', b'fixture-own-motion', 12.0)
        self.publish()
        self.assertGreater(self.distance()['approximateMeters'], .9)
        self.assertEqual(self.distance()['ownAgeSeconds'], 8.0)
        # Source identity disappearance invalidates POC output, not detection.
        with controller._lock:
            with patch.object(controller.model.roster, 'own_snapshot', return_value=[]), \
                 patch.object(controller.model.roster, 'observe_own_record', return_value=True):
                controller._record(FLOW, '2A 38', b'fixture-own-clear', 13.0)
        self.publish()
        self.assertEqual(self.distance()['state'], 'missing')
        self.assertEqual(len(self.service.roster.snapshot()), 1)

    def test_contact_motion_reaches_both_views_without_primary_position_record(self):
        self.primary()
        self.start_poc()
        controller = self.observer._acquisition.controller
        point = {'entityId':202, 'coordinates':{'x':310.0,'y':20.0,'z':30.0},
                 'observationKind':'synthetic_absolute', 'source':{'opcode':'29 37',
                 'receivedAt':12.0,'bodySha256':'f'*64,'direction':'S2C'}}
        with controller._lock, patch.object(controller.model.deps, 'extract', return_value=point):
            controller._record(FLOW, '29 37', b'fixture-contact-motion', 12.0)
        self.publish()
        self.assertEqual(self.distance()['approximateMeters'], 3.0)
        self.assertEqual(json.loads(self.path.read_text())['contacts'][0]['approximateMeters'], 3.0)

    def test_same_name_and_id_without_same_timestamp_never_join(self):
        self.primary(at=12.0)
        self.start_poc()
        self.assertEqual(self.distance()['state'], 'missing')

    def test_different_endpoint_never_joins(self):
        self.primary(flow='other-endpoint#9')
        self.start_poc()
        self.assertEqual(self.distance()['state'], 'missing')

    def test_changed_body_same_identity_never_joins(self):
        self.primary()
        self.start_poc()
        key = next(iter(self.observer._main_receipts.items))
        proof = self.observer._main_receipts.items[key]
        self.observer._main_receipts.items[key] = (*proof[:2], '0'*64)
        self.publish()
        self.assertEqual(self.distance()['state'], 'missing')

    def test_reappearance_is_unknown_until_common_receipt(self):
        self.primary()
        self.start_poc()
        self.primary(at=14.0)
        self.publish()
        self.assertEqual(self.distance()['state'], 'missing')
        # Only the independent reader's own callback can supply the other receipt.
        controller = self.observer._acquisition.controller
        with controller._lock:
            self.fixture.pipelines[0].on_record(FLOW, '45 36', b'synthetic-contact', 14.0)
        self.publish()
        self.assertEqual(self.distance()['approximateMeters'], .13)

    def test_ambiguous_proof_never_joins(self):
        self.primary()
        self.start_poc()
        duplicate = deepcopy(self.observer._document['contacts'][0])
        old_key = acq_module.contact_key(duplicate)
        duplicate['key'] += '-duplicate'
        self.observer._document['contacts'].append(duplicate)
        self.observer._poc_receipts[acq_module.contact_key(duplicate)] = self.observer._poc_receipts[old_key]
        self.service.snapshot()
        self.assertEqual(self.distance()['state'], 'missing')

    def test_poc_reset_purges_distance_without_removing_primary_contacts_or_sounding(self):
        self.primary()
        self.start_poc()
        sounds = list(self.sounds)
        self.fixture.capture.items.put((12.0, b'reset'))
        self.assertTrue(self.fixture.pipelines[0].reset_done.wait(1))
        self.publish()
        self.assertEqual(self.distance()['state'], 'missing')
        self.assertEqual(len(self.service.roster.snapshot()), 1)
        self.assertEqual(self.sounds, sounds)

    def test_ten_minute_expiration_is_not_restarted_and_detection_kept(self):
        self.primary()
        self.start_poc()
        self.fixture.monotonic.value = 600.0
        self.assertTrue(self.fixture.capture.closed.wait(1))
        self.observer._acquisition.controller._worker.join(1)
        self.publish()
        document = json.loads(self.path.read_text())
        self.assertFalse(document['running'])
        self.assertIn('limite', document['status'])
        self.assertEqual(self.distance()['state'], 'missing')
        self.assertEqual(len(self.service.roster.snapshot()), 1)
        self.assertEqual(self.fixture.apis[0].opens, [DEVICE])

    def test_acquisition_failure_does_not_remove_contacts_or_restart(self):
        self.primary()
        self.start_poc()
        self.fixture.capture.items.put(OSError('fixture POC read failed'))
        self.assertTrue(self.fixture.capture.closed.wait(1))
        self.observer._acquisition.controller._worker.join(1)
        self.publish()
        self.assertEqual(self.distance()['state'], 'missing')
        self.assertEqual(len(self.service.roster.snapshot()), 1)
        self.assertEqual(self.fixture.apis[0].opens, [DEVICE])

    def test_stop_releases_handle_and_inspector_data(self):
        self.primary()
        self.start_poc()
        self.service.stop()
        self.assertTrue(self.fixture.capture.closed.is_set())
        self.assertIsNone(self.observer._acquisition)
        document = json.loads(self.path.read_text())
        self.assertFalse(document['running'])
        self.assertEqual(document['own'], [])
        self.assertEqual(document['contacts'], [])

    def test_busy_poc_keeps_real_publication_time_then_expires(self):
        self.primary()
        self.start_poc()
        before = self.path.read_bytes()
        source = self.observer._acquisition
        busy = shared.SharedDistanceObserver._empty('Source momentanément indisponible')
        busy['_busy'] = True
        with patch.object(source, 'view', side_effect=lambda:(dict(busy), {})):
            self.now += .5
            self.publish()
            self.assertEqual(before, self.path.read_bytes())
            self.assertEqual(self.distance()['approximateMeters'], .13)
            self.assertEqual(self.distance()['observedAt'], 20.0)
            self.now += 3
            self.publish()
            reader = view_module.SharedViewController(self.path, clock=lambda:self.now)
            self.assertEqual(reader.view()['contacts'], [])
        self.assertEqual(len(self.service.roster.snapshot()), 1)

    def test_primary_ambiguous_receipt_cannot_reuse_one_poc_measurement(self):
        self.primary()
        self.start_poc()
        original = self.service.roster.snapshot()[0]
        duplicate = deepcopy(original)
        duplicate['key'] += '-duplicate'
        self.observer._main_receipts.items[acq_module.contact_key(duplicate)] = \
            self.observer._main_receipts.items[acq_module.contact_key(original)]
        self.assertTrue(all(row['distance']['state'] == 'missing'
            for row in self.observer.enrich([original, duplicate])))

    def test_file_failure_does_not_change_distance_or_detection(self):
        self.primary()
        self.start_poc()
        with patch.object(shared.os, 'replace', side_effect=OSError('fixture locked file')):
            self.publish()
        self.assertEqual(self.distance()['approximateMeters'], .13)
        self.assertTrue(self.observer._file_error)
        self.publish()
        self.assertIsNone(self.observer._file_error)


if __name__ == '__main__':
    unittest.main()
