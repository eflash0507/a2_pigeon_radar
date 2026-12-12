import 'dart:async';

import 'package:a2_ef_radar/features/radar/data/radar_process_source.dart';
import 'package:a2_ef_radar/features/radar/data/radar_repository.dart';
import 'package:a2_ef_radar/features/radar/domain/models/radar_contact.dart';
import 'package:a2_ef_radar/features/radar/domain/models/radar_state.dart';
import 'package:flutter_test/flutter_test.dart';

class TestRadarSource implements RadarSource {
  final controller = StreamController<Map<String, Object?>>.broadcast(
    sync: true,
  );
  final commands = <Map<String, Object?>>[];
  int openCount = 0;
  int closeCount = 0;
  int disposeCount = 0;
  bool noAdapters = false;
  bool acknowledgeStop = true;
  bool acknowledgeSoundSettings = true;
  bool emitStartupIdle = false;

  @override
  Stream<Map<String, Object?>> get messages => controller.stream;
  @override
  Future<void> open() async {
    openCount++;
    if (emitStartupIdle) {
      snapshot(0, []);
      emit({'type': 'status', 'status': 'idle'});
    }
  }

  @override
  Future<void> send(Map<String, Object?> command) async {
    commands.add(command);
    if (command['command'] == 'sound_settings' && acknowledgeSoundSettings) {
      emit({
        'type': 'sound_settings',
        'elyEnabled': command['elyEnabled'],
        'asmoEnabled': command['asmoEnabled'],
      });
    }
    if (command['command'] == 'stop' && acknowledgeStop) {
      emit({'type': 'status', 'status': 'stopped'});
    }
    if (command['command'] == 'interfaces') {
      emit({
        'type': 'interfaces',
        'adapters':
            noAdapters
                ? []
                : [
                  {'id': 'nic-a', 'name': 'Ethernet'},
                  {'id': 'nic-b', 'name': 'VPN'},
                ],
      });
    }
  }

  void emit(Map<String, Object?> message) =>
      controller.add({'schemaVersion': 1, ...message});
  void snapshot(int revision, List<Map<String, Object?>> players) =>
      emit({'type': 'snapshot', 'revision': revision, 'players': players});
  @override
  Future<void> close() async {
    closeCount++;
  }

  @override
  Future<void> dispose() async {
    disposeCount++;
    await close();
    await controller.close();
  }
}

Map<String, Object?> testPlayer({
  String key = 'flow:0:1',
  String name = 'Петоводка',
  int? faction = 1,
  String classKey = 'elementalist',
  int lastAppearanceSequence = 1,
}) => {
  'key': key,
  'entityId': 10479,
  'name': name,
  'factionCode': faction,
  'classCode': 22,
  'classKey': classKey,
  'lastAppearanceSequence': lastAppearanceSequence,
};

void main() {
  group('RadarRepository', () {
    late TestRadarSource source;
    late RadarRepository repository;
    setUp(() {
      source = TestRadarSource();
      repository = RadarRepository(source);
    });
    tearDown(() async {
      await repository.shutdown();
    });

    test(
      'auto is explicit and manual selection is preserved until Auto',
      () async {
        await repository.initialize();
        expect(repository.current.selectedAdapterId, isNull);
        await repository.start();
        expect(source.commands.last, {'command': 'start', 'auto': true});
        await repository.stop();
        repository.selectAdapter('nic-b');
        await repository.start();
        expect(source.commands.last, {'command': 'start', 'device': 'nic-b'});
        await repository.stop();
        repository.selectAdapter(null);
        await repository.start();
        expect(source.commands.last, {'command': 'start', 'auto': true});
      },
    );

    testWidgets('reconnect uses 1/3/10 seconds and does not reset at ready', (
      tester,
    ) async {
      final source = TestRadarSource();
      final repository = RadarRepository(source);
      source.emitStartupIdle = true;
      await repository.initialize();
      await repository.start();
      for (final (index, seconds) in [1, 3, 10].indexed) {
        source.controller.addError(
          const RadarSourceException('service_exited'),
        );
        expect(repository.current.status, RadarStatus.reconnecting);
        expect(repository.current.captureRequested, isTrue);
        await tester.pump(Duration(milliseconds: seconds * 1000 - 1));
        expect(source.openCount, index + 1);
        await tester.pump(const Duration(milliseconds: 1));
        expect(source.openCount, index + 2);
        expect(source.commands.last, {'command': 'start', 'auto': true});
        source.emit({'type': 'status', 'status': 'capturing'});
        await tester.pump(const Duration(seconds: 15));
      }
      source.controller.addError(const RadarSourceException('service_exited'));
      expect(repository.current.status, RadarStatus.error);
      expect(repository.current.captureRequested, isFalse);
      await tester.pump(const Duration(seconds: 60));
      expect(source.openCount, 4);
      // One explicit click starts a fresh incident and capture, not just initialization.
      await repository.start();
      expect(source.openCount, 5);
      expect(source.commands.last['command'], 'start');
      source.controller.addError(const RadarSourceException('service_exited'));
      await tester.pump(const Duration(seconds: 1));
      expect(source.openCount, 6);
      await tester.runAsync(repository.shutdown);
    });

    testWidgets(
      'stable valid capture resets incident budget after 30 seconds',
      (tester) async {
        final source = TestRadarSource();
        final repository = RadarRepository(source);
        await repository.initialize();
        await repository.start();
        source.controller.addError(
          const RadarSourceException('capture_failed'),
        );
        await tester.pump(const Duration(seconds: 1));
        source.emit({'type': 'status', 'status': 'capturing'});
        await tester.pump(const Duration(seconds: 30));
        source.controller.addError(
          const RadarSourceException('capture_failed'),
        );
        await tester.pump(const Duration(seconds: 1));
        expect(source.openCount, 3);
        await tester.runAsync(repository.shutdown);
      },
    );

    testWidgets('silence does not restart and stop cancels pending recovery', (
      tester,
    ) async {
      final source = TestRadarSource();
      final repository = RadarRepository(source);
      await repository.initialize();
      await repository.start();
      await tester.pump(const Duration(minutes: 2));
      expect(source.openCount, 1);
      source.controller.addError(const RadarSourceException('capture_failed'));
      await repository.stop();
      await tester.pump(const Duration(minutes: 2));
      expect(source.openCount, 1);
      expect(repository.current.captureRequested, isFalse);
      expect(repository.current.status, RadarStatus.stopped);
      await tester.runAsync(repository.shutdown);
    });

    testWidgets(
      'recovery restores acknowledged audio before capture and cancels during open',
      (tester) async {
        final source = TestRadarSource();
        final repository = RadarRepository(source);
        await repository.initialize();
        await repository.setFactionSound(2, false);
        await repository.start();
        source.acknowledgeSoundSettings = false;
        source.controller.addError(
          const RadarSourceException('service_exited'),
        );
        await tester.pump(const Duration(seconds: 1));
        expect(source.commands.last, {
          'command': 'sound_settings',
          'elyEnabled': true,
          'asmoEnabled': false,
        });
        expect(source.commands.where((c) => c['command'] == 'start').length, 1);
        await repository.stop();
        source.emit({
          'type': 'sound_settings',
          'elyEnabled': true,
          'asmoEnabled': false,
        });
        await tester.pump(const Duration(seconds: 60));
        expect(source.commands.where((c) => c['command'] == 'start').length, 1);
        expect(repository.current.captureRequested, isFalse);
        await tester.runAsync(repository.shutdown);
      },
    );

    testWidgets('auto fallback and permanent faults never restart themselves', (
      tester,
    ) async {
      final source = TestRadarSource();
      final repository = RadarRepository(source);
      await repository.initialize();
      await repository.start();
      source.emit({
        'type': 'status',
        'status': 'stopped',
        'code': 'auto_ambiguous',
      });
      expect(repository.current.errorCode, 'auto_ambiguous');
      expect(repository.current.canStart, isTrue);
      await tester.pump(const Duration(seconds: 60));
      expect(source.openCount, 1);
      await repository.start();
      source.emit({
        'type': 'status',
        'status': 'error',
        'code': 'capture_permission',
      });
      await tester.pump(const Duration(seconds: 60));
      expect(source.openCount, 1);
      expect(repository.current.status, RadarStatus.error);
      await tester.runAsync(repository.shutdown);
    });

    test(
      'should replace appearance without inheriting unavailable attributes',
      () async {
        await repository.initialize();
        await repository.start();
        final empty = <String, Object?>{
          'hp': null,
          'hpMax': null,
          'hpPercent': null,
          'cp': null,
          'gs': null,
          'pvpRankCode': null,
          'buffCount': null,
          'level': null,
          'conquerorLevel': null,
          'guildName': null,
          'position': null,
        };
        source.snapshot(1, [
          {
            ...testPlayer(),
            'appearance': {...empty, 'cp': 235422, 'buffCount': 0},
          },
        ]);
        expect(repository.current.players.single.appearance!.cp, 235422);
        expect(repository.current.players.single.appearance!.buffCount, 0);
        source.snapshot(2, [
          {...testPlayer(), 'appearance': empty},
        ]);
        expect(repository.current.players.single.appearance!.cp, isNull);
        expect(repository.current.players.single.appearance!.buffCount, isNull);
        expect(repository.current.count, 1);
        source.snapshot(3, [testPlayer()]);
        expect(repository.current.players.single.appearance, isNull);
        expect(repository.current.errorCode, isNull);
        expect(repository.current.players.single.lastAppearanceSequence, 1);
      },
    );

    test(
      'should synchronize enabled defaults before allowing capture',
      () async {
        source.acknowledgeSoundSettings = false;
        final initializing = repository.initialize();
        await Future<void>.delayed(Duration.zero);
        expect(repository.current.soundSettingsPending, isTrue);
        expect(repository.current.canChangeSound, isFalse);
        expect(repository.current.canStart, isFalse);
        expect(source.commands, [
          {
            'command': 'sound_settings',
            'elyEnabled': true,
            'asmoEnabled': true,
          },
        ]);
        await repository.start();
        source.emit({
          'type': 'sound_settings',
          'elyEnabled': true,
          'asmoEnabled': true,
        });
        await initializing;
        expect(repository.current.canStart, isTrue);
        expect(repository.current.canChangeSound, isTrue);
        expect(source.commands.last['command'], 'interfaces');
      },
    );

    test(
      'should change factions independently without changing contacts',
      () async {
        await repository.initialize();
        await repository.start();
        source.snapshot(1, [testPlayer()]);
        await repository.setFactionSound(1, false);
        expect(repository.current.elySoundEnabled, isFalse);
        expect(repository.current.asmoSoundEnabled, isTrue);
        expect(repository.current.count, 1);
        await repository.setFactionSound(2, false);
        expect(repository.current.elySoundEnabled, isFalse);
        expect(repository.current.asmoSoundEnabled, isFalse);
        await repository.setFactionSound(1, true);
        expect(repository.current.elySoundEnabled, isTrue);
        expect(repository.current.asmoSoundEnabled, isFalse);
        final count = source.commands.length;
        await repository.setFactionSound(1, true);
        await repository.setFactionSound(7, false);
        expect(source.commands.length, count);
        expect(repository.current.players.single.name, 'Петоводка');
        await repository.stop();
        await repository.start();
        expect(repository.current.asmoSoundEnabled, isFalse);
      },
    );

    test(
      'should wait for acknowledgement and ignore duplicate clicks',
      () async {
        await repository.initialize();
        source.acknowledgeSoundSettings = false;
        final changing = repository.setFactionSound(1, false);
        expect(repository.current.elySoundEnabled, isTrue);
        expect(repository.current.soundSettingsPending, isTrue);
        expect(repository.current.canChangeSound, isFalse);
        expect(repository.current.canStart, isFalse);
        final count = source.commands.length;
        await repository.setFactionSound(2, false);
        await repository.start();
        expect(source.commands.length, count);
        source.emit({
          'type': 'sound_settings',
          'elyEnabled': false,
          'asmoEnabled': true,
        });
        await changing;
        expect(repository.current.soundSettingsPending, isFalse);
        expect(repository.current.elySoundEnabled, isFalse);
        expect(repository.current.asmoSoundEnabled, isTrue);
        expect(repository.current.canStart, isTrue);
      },
    );

    test(
      'should restore confirmed choices before restarting capture after retry',
      () async {
        await repository.initialize();
        await repository.setFactionSound(2, false);
        await repository.start();
        source.controller.addError(
          const RadarSourceException('service_exited'),
        );
        source.acknowledgeSoundSettings = false;
        final retrying = repository.retry();
        await Future<void>.delayed(Duration.zero);
        expect(source.commands.last, {
          'command': 'sound_settings',
          'elyEnabled': true,
          'asmoEnabled': false,
        });
        expect(repository.current.canStart, isFalse);
        await repository.start();
        expect(source.commands.where((c) => c['command'] == 'start').length, 1);
        source.emit({
          'type': 'sound_settings',
          'elyEnabled': true,
          'asmoEnabled': false,
        });
        await retrying;
        expect(repository.current.asmoSoundEnabled, isFalse);
        expect(repository.current.canStart, isTrue);
        await repository.start();
        expect(source.commands.where((c) => c['command'] == 'start').length, 2);
      },
    );

    for (final invalid in <Map<String, Object?>>[
      {'elyEnabled': 0, 'asmoEnabled': true},
      {'elyEnabled': false, 'asmoEnabled': 'true'},
      {'elyEnabled': false},
      {'elyEnabled': true, 'asmoEnabled': true},
    ]) {
      test(
        'should reject invalid or mismatched sound acknowledgement $invalid',
        () async {
          await repository.initialize();
          source.acknowledgeSoundSettings = false;
          final changing = repository.setFactionSound(1, false);
          source.emit({'type': 'sound_settings', ...invalid});
          await changing;
          expect(repository.current.errorCode, 'ipc_protocol_error');
          expect(repository.current.soundSettingsPending, isFalse);
          expect(repository.current.elySoundEnabled, isTrue);
          expect(repository.current.canStart, isFalse);
        },
      );
    }

    test(
      'should time out a missing sound acknowledgement and ignore late data',
      () async {
        await repository.initialize();
        source.acknowledgeSoundSettings = false;
        await repository.setFactionSound(1, false);
        expect(repository.current.errorCode, 'service_timeout');
        expect(repository.current.elySoundEnabled, isTrue);
        expect(repository.current.soundSettingsPending, isFalse);
        source.emit({
          'type': 'sound_settings',
          'elyEnabled': false,
          'asmoEnabled': true,
        });
        expect(repository.current.elySoundEnabled, isTrue);
        expect(repository.current.canStart, isFalse);
      },
    );

    test(
      'should settle an audio wait on service error and keep confirmed choices',
      () async {
        await repository.initialize();
        await repository.setFactionSound(2, false);
        source.acknowledgeSoundSettings = false;
        final changing = repository.setFactionSound(1, false);
        source.controller.addError(
          const RadarSourceException('service_exited'),
        );
        await changing;
        expect(repository.current.soundSettingsPending, isFalse);
        expect(repository.current.elySoundEnabled, isTrue);
        expect(repository.current.asmoSoundEnabled, isFalse);
      },
    );

    test(
      'should settle pending audio on shutdown without confirming it',
      () async {
        await repository.initialize();
        source.acknowledgeSoundSettings = false;
        final changing = repository.setFactionSound(1, false);
        await repository.shutdown();
        await changing;
        expect(repository.current.soundSettingsPending, isFalse);
        expect(repository.current.elySoundEnabled, isTrue);
        expect(source.disposeCount, 1);
      },
    );

    test('should allow stop while awaiting sound settings', () async {
      await repository.initialize();
      await repository.start();
      source.acknowledgeSoundSettings = false;
      final changing = repository.setFactionSound(1, false);
      await repository.stop();
      expect(repository.current.status, RadarStatus.stopped);
      expect(repository.current.canStart, isFalse);
      source.emit({
        'type': 'sound_settings',
        'elyEnabled': false,
        'asmoEnabled': true,
      });
      await changing;
      expect(repository.current.canStart, isTrue);
      expect(repository.current.elySoundEnabled, isFalse);
    });

    test(
      'should keep stop locked when a late interfaces response arrives',
      () async {
        await repository.initialize();
        await repository.start();
        source.acknowledgeStop = false;
        final stopping = repository.stop();
        await Future<void>.delayed(Duration.zero);
        source.emit({
          'type': 'interfaces',
          'adapters': [
            {'id': 'nic-a', 'name': 'Ethernet'},
            {'id': 'nic-b', 'name': 'VPN'},
          ],
        });
        expect(repository.current.busy, isTrue);
        expect(repository.current.status, RadarStatus.stopped);
        expect(repository.current.canStart, isFalse);
        source.emit({'type': 'status', 'status': 'idle'});
        expect(repository.current.busy, isTrue);
        expect(repository.current.status, RadarStatus.stopped);
        repository.selectAdapter('nic-b');
        expect(repository.current.selectedAdapterId, isNull);
        await repository.start();
        expect(source.commands.where((c) => c['command'] == 'start').length, 1);
        source.emit({'type': 'status', 'status': 'stopped'});
        await stopping;
        expect(repository.current.canStart, isTrue);
      },
    );

    test(
      'should wait for stopped acknowledgement before permitting restart',
      () async {
        await repository.initialize();
        await repository.start();
        source.snapshot(1, [testPlayer()]);
        source.acknowledgeStop = false;
        final stopping = repository.stop();
        await Future<void>.delayed(Duration.zero);
        expect(repository.current.busy, isTrue);
        expect(repository.current.canStart, isFalse);
        await repository.start();
        expect(source.commands.where((c) => c['command'] == 'start').length, 1);
        source.snapshot(2, [testPlayer()]);
        expect(repository.current.count, 0);
        source.snapshot(3, []);
        source.emit({'type': 'status', 'status': 'stopped'});
        await stopping;
        expect(repository.current.canStart, isTrue);
        await repository.start();
        source.snapshot(4, [testPlayer(name: 'New epoch')]);
        expect(repository.current.players.single.name, 'New epoch');
      },
    );

    test(
      'should finish a pending stop when the service reports an error',
      () async {
        await repository.initialize();
        await repository.start();
        source.acknowledgeStop = false;
        final stopping = repository.stop();
        source.emit({
          'type': 'status',
          'status': 'error',
          'code': 'capture_error',
        });
        await stopping;
        expect(repository.current.status, RadarStatus.error);
        expect(repository.current.canStart, isFalse);
      },
    );

    test(
      'should start empty and display only a requested capture snapshot',
      () async {
        expect(repository.current.count, 0);
        await repository.initialize();
        expect(repository.current.selectedAdapterId, isNull);
        source.snapshot(0, [testPlayer()]);
        expect(repository.current.count, 0);
        repository.selectAdapter('nic-b');
        await repository.start();
        expect(source.commands.last, {'command': 'start', 'device': 'nic-b'});
        source.snapshot(1, [
          testPlayer(),
          testPlayer(key: 'flow:1:1', name: 'Ély'),
        ]);
        expect(repository.current.count, 2);
        expect(repository.current.players.first.name, 'Петоводка');
        expect(
          () => repository.current.players.clear(),
          throwsUnsupportedError,
        );
        source.snapshot(1, []);
        source.snapshot(0, []);
        expect(repository.current.count, 2);
        source.snapshot(2, [testPlayer()]);
        expect(repository.current.count, 1);
      },
    );

    test(
      'should preserve unknown faction and class without guessing',
      () async {
        await repository.initialize();
        await repository.start();
        source.snapshot(1, [testPlayer(faction: 7, classKey: 'future_class')]);
        expect(repository.current.players.single.factionCode, 7);
        expect(
          repository.current.players.single.characterClass,
          RadarClass.unknown,
        );
      },
    );

    test(
      'should clear and fail closed for duplicate keys and ignore late data',
      () async {
        await repository.initialize();
        await repository.start();
        source.snapshot(1, [testPlayer()]);
        source.snapshot(2, [testPlayer(), testPlayer()]);
        expect(repository.current.status, RadarStatus.error);
        expect(repository.current.errorCode, 'ipc_protocol_error');
        expect(repository.current.count, 0);
        source.snapshot(3, [testPlayer()]);
        expect(repository.current.count, 0);
      },
    );

    test('should reject missing or invalid appearance sequence', () async {
      await repository.initialize();
      await repository.start();
      final missing = testPlayer()..remove('lastAppearanceSequence');
      source.snapshot(1, [missing]);
      expect(repository.current.errorCode, 'ipc_protocol_error');
      expect(repository.current.count, 0);
      for (final value in <Object?>[null, 0, -1, 1.5, '2', true]) {
        expect(
          () => RadarContact.fromJson({
            ...testPlayer(),
            'lastAppearanceSequence': value,
          }),
          throwsFormatException,
        );
      }
    });

    test('should reject wrong schema and malformed identities', () async {
      await repository.initialize();
      await repository.start();
      source.emit({
        'schemaVersion': 2,
        'type': 'snapshot',
        'revision': 1,
        'players': [],
      });
      expect(repository.current.status, RadarStatus.error);
      await repository.retry();
      await repository.start();
      source.snapshot(1, [
        {...testPlayer(), 'entityId': '10479'},
      ]);
      expect(repository.current.status, RadarStatus.error);
    });

    test(
      'should preserve healthy contacts during syncing and clear on stop',
      () async {
        await repository.initialize();
        await repository.start();
        source.snapshot(1, [testPlayer()]);
        source.emit({'type': 'status', 'status': 'syncing'});
        expect(repository.current.count, 1);
        source.snapshot(2, [testPlayer()]);
        await repository.stop();
        expect(repository.current.status, RadarStatus.stopped);
        expect(repository.current.count, 0);
        source.snapshot(3, [testPlayer()]);
        expect(repository.current.count, 0);
      },
    );

    test(
      'should recover with a new revision epoch after process failure',
      () async {
        await repository.initialize();
        await repository.start();
        source.snapshot(10, [testPlayer()]);
        source.controller.addError(
          const RadarSourceException('service_exited'),
        );
        expect(repository.current.count, 0);
        await repository.retry();
        await repository.start();
        source.snapshot(0, [testPlayer()]);
        expect(repository.current.count, 1);
        expect(source.openCount, 2);
      },
    );

    test('should disable start without interfaces and dispose once', () async {
      source.noAdapters = true;
      await repository.initialize();
      expect(repository.current.canStart, isFalse);
      await repository.shutdown();
      await repository.shutdown();
      expect(source.disposeCount, 1);
    });
  });

  group('RadarMessageFramer', () {
    test('should retain partial lines and emit ordered UTF8 names', () {
      final framer = RadarMessageFramer();
      expect(framer.add('{"name":"Пето'), isEmpty);
      final values = framer.add('водка"}\n{"revision":2}\n');
      expect(values, [
        {'name': 'Петоводка'},
        {'revision': 2},
      ]);
    });
    test('should reject malformed messages and bound incomplete output', () {
      expect(() => RadarMessageFramer().add('[]\n'), throwsFormatException);
      expect(() => RadarMessageFramer().add('{oops}\n'), throwsFormatException);
      expect(
        () => RadarMessageFramer().add(
          'x' * (RadarMessageFramer.maxLineCharacters + 1),
        ),
        throwsFormatException,
      );
    });
  });
}
