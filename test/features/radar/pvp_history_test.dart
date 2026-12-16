import 'package:a2_ef_radar/app/app.dart';
import 'package:a2_ef_radar/app/position_test_launcher.dart';
import 'package:a2_ef_radar/app/window_layout.dart';
import 'package:a2_ef_radar/features/radar/data/radar_repository.dart';
import 'package:a2_ef_radar/features/radar/domain/models/radar_contact.dart';
import 'package:a2_ef_radar/features/radar/domain/models/radar_state.dart';
import 'package:a2_ef_radar/features/radar/presentation/controllers/radar_controller.dart';
import 'package:a2_ef_radar/shared/ui/molecules/player_row.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'radar_repository_test.dart' show TestRadarSource, testPlayer;

Map<String, Object?> _entry(
  String id, {
  String outcome = 'ongoing',
  bool incoming = true,
}) => {
  'id': id,
  'startedAt': 1700000000.5,
  'incoming': incoming,
  'ownName': 'Hero',
  'ownClass': 'ranger',
  'ownLevel': 45,
  'opponent': {
    ...testPlayer(name: 'Opponent'),
    'distance': {
      'approximateMeters': 12.2,
      'ownAgeSeconds': 0.1,
      'contactAgeSeconds': 0.2,
      'state': 'recent',
      'observedAt': 1700000000,
      'altitude': {'direction': 'up', 'expiresAt': 1700000001},
      'ownSource': null,
      'contactSource': null,
    },
  },
  'outcome': outcome,
};

void main() {
  late TestRadarSource source;
  late RadarRepository repository;
  setUp(() {
    source = TestRadarSource();
    repository = RadarRepository(source);
  });
  tearDown(() => repository.shutdown());

  void history(List<Object?> entries) =>
      source.emit({'type': 'pvp_history', 'entries': entries});

  test('frozen profile and first terminal outcome survive repeats', () async {
    await repository.initialize();
    await repository.start();
    history([_entry('a')]);
    final first = repository.current.pvpHistory.single;
    expect(first.ownClass, RadarClass.ranger);
    expect(first.ownLevel, 45);
    expect(first.incoming, isTrue);
    expect(first.startedAt, 1700000000.5);
    expect(repository.current.pvpHistory.clear, throwsUnsupportedError);
    history([
      {
        ..._entry('a', outcome: 'ownZero', incoming: false),
        'ownName': 'Changed',
        'opponent': testPlayer(name: 'Changed'),
      },
    ]);
    for (final status in ['ongoing', 'opponentZero', 'unfinished']) {
      history([_entry('a', outcome: status)]);
    }
    final last = repository.current.pvpHistory.single;
    expect(last.opponent, same(first.opponent));
    expect(last.ownName, first.ownName);
    expect(last.incoming, isTrue);
    expect(last.outcome, PvpOutcome.ownZero);
    expect(first.outcome, PvpOutcome.ongoing);
  });

  test('malformed optional history cannot fail or change the roster', () async {
    await repository.initialize();
    await repository.start();
    source.emit({'type': 'status', 'status': 'capturing'});
    source.snapshot(1, [testPlayer()]);
    history([_entry('a')]);
    final before = repository.current;
    source.emit({'schemaVersion': 2, 'type': 'pvp_history', 'entries': []});
    history([_entry('a'), _entry('a')]);
    history(List.generate(51, (i) => _entry('$i')));
    for (final invalid in [
      null,
      {..._entry('bad'), 'startedAt': double.infinity},
      {..._entry('bad'), 'opponent': testPlayer(faction: 2)},
      {
        ..._entry('bad'),
        'opponent': {...testPlayer(), 'health': {}},
      },
      _entry('bad', outcome: 'victory'),
    ]) {
      history([_entry('a', outcome: 'ownZero'), invalid]);
    }
    expect(repository.current, same(before));
    source.snapshot(2, []);
    expect(repository.current.pvpHistory, same(before.pvpHistory));
    expect(repository.current.revision, 2);
    expect(repository.current.status, RadarStatus.capturing);
  });

  test(
    'stop, restart and service loss retain just 50 latest entries',
    () async {
      await repository.initialize();
      await repository.start();
      history(List.generate(50, (i) => _entry('old-$i')));
      await repository.stop();
      history([_entry('late')]);
      expect(repository.current.pvpHistory.first.id, 'old-0');
      await repository.start();
      history([_entry('new'), _entry('old-0')]);
      final entries = repository.current.pvpHistory;
      expect(entries, hasLength(50));
      expect(entries.first.id, 'new');
      expect(entries[1].outcome, PvpOutcome.unfinished);
      expect(entries.last.id, 'old-48');
      source.controller.addError(StateError('lost service'));
      expect(repository.current.status, RadarStatus.reconnecting);
      expect(
        repository.current.pvpHistory.first.outcome,
        PvpOutcome.unfinished,
      );
      await repository.shutdown();
      expect(repository.current.pvpHistory, isEmpty);
    },
  );

  for (final locale in ['fr', 'en']) {
    for (final withLauncher in [false, true]) {
      testWidgets(
        'PvP popup keeps the first card after despawn in $locale (launcher: $withLauncher)',
        (tester) async {
          final fr = locale == 'fr';
          tester.view.devicePixelRatio = 1;
          tester.view.physicalSize = RadarViewMode.farm.preferredSize;
          addTearDown(tester.view.resetDevicePixelRatio);
          addTearDown(tester.view.resetPhysicalSize);
          await tester.pumpWidget(
            ProviderScope(
              overrides: [
                radarRepositoryProvider.overrideWithValue(repository),
                declaredOwnFactionProvider.overrideWithValue(2),
                positionTestLauncherProvider.overrideWithValue(
                  withLauncher
                      ? const LocalPositionTestLauncher('unused')
                      : null,
                ),
              ],
              child: RadarApp(locale: Locale(locale)),
            ),
          );
          await tester.pumpAndSettle();
          await repository.start();
          await tester.pumpAndSettle();
          final commands = [...source.commands];
          final open = find.byKey(const ValueKey('pvp-history-open'));
          final close = find.byKey(const ValueKey('pvp-history-close'));
          final position = find.byKey(const ValueKey('position-test-open'));
          expect(open, findsOneWidget);
          if (withLauncher) {
            expect(
              tester.getCenter(open).dx,
              greaterThan(tester.getCenter(position).dx),
            );
          } else {
            expect(position, findsNothing);
          }
          await tester.tap(open);
          await tester.pumpAndSettle();
          expect(
            find.text(fr ? 'Historique PvP' : 'PvP history'),
            findsOneWidget,
          );
          expect(
            find.byKey(const ValueKey('pvp-history-empty')),
            findsOneWidget,
          );
          source.snapshot(1, [testPlayer()]);
          history([_entry('a')]);
          await tester.pumpAndSettle();
          expect(find.text(fr ? 'En cours' : 'Ongoing'), findsOneWidget);
          expect(find.text(fr ? 'Entrant' : 'Incoming'), findsOneWidget);
          expect(
            find.text(fr ? 'VS Moi · Hero' : 'VS Me · Hero'),
            findsOneWidget,
          );
          source.snapshot(2, []);
          await tester.pump(const Duration(seconds: 4));
          history([
            _entry('b', incoming: false),
            _entry('a', outcome: 'opponentZero'),
          ]);
          await tester.pumpAndSettle();
          expect(
            find.text(fr ? '☠ Adversaire · 0 PV' : '☠ Opponent · 0 HP'),
            findsOneWidget,
          );
          expect(find.text(fr ? 'Sortant' : 'Outgoing'), findsOneWidget);
          expect(find.text('≈12m'), findsNWidgets(2));
          expect(find.byIcon(Icons.arrow_upward_rounded), findsNWidgets(2));
          expect(
            tester
                .widgetList<PlayerRow>(find.byType(PlayerRow))
                .map((row) => row.frozenAt),
            everyElement(1700000000.5),
          );
          await tester.tap(close);
          await tester.pumpAndSettle();
          for (final mode in [RadarViewMode.raid, RadarViewMode.watch]) {
            await tester.tap(find.byKey(const ValueKey('view-mode-menu')));
            await tester.pumpAndSettle();
            await tester.tap(find.byKey(ValueKey('view-mode-${mode.name}')));
            await tester.pumpAndSettle();
            tester.view.physicalSize = mode.preferredSize;
            await tester.pumpAndSettle();
            await tester.tap(open);
            await tester.pumpAndSettle();
            expect(
              find.byKey(const ValueKey('pvp-history-list')),
              findsOneWidget,
            );
            await tester.tap(close);
            await tester.pumpAndSettle();
          }
          expect(source.commands, commands);
          expect(repository.current.captureRequested, isTrue);
          await tester.pumpWidget(const SizedBox.shrink());
        },
      );
    }
  }
}
