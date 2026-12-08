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

  @override
  Stream<Map<String, Object?>> get messages => controller.stream;
  @override
  Future<void> open() async {
    openCount++;
  }

  @override
  Future<void> send(Map<String, Object?> command) async {
    commands.add(command);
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
        expect(repository.current.selectedAdapterId, 'nic-a');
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
        expect(repository.current.selectedAdapterId, 'nic-a');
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
        expect(repository.current.errorCode, 'protocol_error');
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
      expect(repository.current.errorCode, 'protocol_error');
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
      'should invalidate syncing and stopped rosters without an inactivity timer',
      () async {
        await repository.initialize();
        await repository.start();
        source.snapshot(1, [testPlayer()]);
        source.emit({'type': 'status', 'status': 'syncing'});
        expect(repository.current.count, 0);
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
