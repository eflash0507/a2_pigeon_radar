import 'package:a2_ef_radar/features/radar/data/radar_repository.dart';
import 'package:a2_ef_radar/features/radar/domain/models/radar_state.dart';
import 'package:a2_ef_radar/features/radar/presentation/controllers/radar_controller.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'radar_repository_test.dart' show TestRadarSource, testPlayer;

void main() {
  group('RadarController', () {
    for (final ownFaction in [1, 2]) {
      test(
        'should project a declared faction $ownFaction without changing identities',
        () async {
          final source = TestRadarSource();
          final repository = RadarRepository(source);
          final container = ProviderContainer(
            overrides: [
              radarRepositoryProvider.overrideWithValue(repository),
              declaredOwnFactionProvider.overrideWithValue(ownFaction),
            ],
          );
          addTearDown(() async {
            container.dispose();
            await repository.shutdown();
          });
          final controller = container.read(radarControllerProvider.notifier);
          expect(container.read(radarGroupedListProvider).displayedCount, 0);
          await controller.initialize();
          await controller.start();
          source.snapshot(1, [
            testPlayer(key: 'elyos', faction: 1, lastAppearanceSequence: 4),
            testPlayer(key: 'asmodian', faction: 2, lastAppearanceSequence: 7),
            testPlayer(
              key: 'unknown',
              faction: null,
              lastAppearanceSequence: 10,
            ),
          ]);
          final groups = container.read(radarGroupedListProvider);
          expect(groups.ownFactionCode, ownFaction);
          expect(groups.ownPlayers.single.factionCode, ownFaction);
          expect(
            groups.opposingPlayers.single.factionCode,
            ownFaction == 1 ? 2 : 1,
          );
          expect(groups.displayedCount, 2);
          expect(container.read(radarControllerProvider).count, 3);
          expect(
            container.read(radarControllerProvider).players.last.factionCode,
            isNull,
          );
          await controller.setFactionSound(1, false);
          expect(
            container.read(radarControllerProvider).elySoundEnabled,
            isFalse,
          );
          expect(
            container.read(radarControllerProvider).asmoSoundEnabled,
            isTrue,
          );
          expect(source.commands.last, {
            'command': 'sound_settings',
            'elyEnabled': false,
            'asmoEnabled': true,
          });
          await controller.setFactionSound(2, false);
          expect(
            container.read(radarControllerProvider).asmoSoundEnabled,
            isFalse,
          );
          await controller.setFactionSound(1, true);
          expect(
            container.read(radarControllerProvider).elySoundEnabled,
            isTrue,
          );
          expect(
            container.read(radarControllerProvider).asmoSoundEnabled,
            isFalse,
          );
          expect(container.read(radarGroupedListProvider).displayedCount, 2);
          expect(container.read(radarControllerProvider).count, 3);
          source.emit({'type': 'status', 'status': 'syncing'});
          // Only the backend snapshot removes contacts of the invalidated flow.
          expect(container.read(radarGroupedListProvider).displayedCount, 2);
          source.snapshot(2, [testPlayer()]);
          expect(container.read(radarGroupedListProvider).displayedCount, 1);
          await controller.stop();
          expect(container.read(radarGroupedListProvider).displayedCount, 0);
        },
      );
    }

    test(
      'should project the repository snapshot and delegate stop and shutdown',
      () async {
        final source = TestRadarSource();
        final repository = RadarRepository(source);
        final container = ProviderContainer(
          overrides: [radarRepositoryProvider.overrideWithValue(repository)],
        );
        addTearDown(() async {
          container.dispose();
          await repository.shutdown();
        });
        final controller = container.read(radarControllerProvider.notifier);
        expect(container.read(radarControllerProvider).count, 0);
        await controller.initialize();
        await controller.start();
        source.snapshot(1, [testPlayer()]);
        expect(container.read(radarControllerProvider).count, 1);
        await controller.stop();
        expect(
          container.read(radarControllerProvider).status,
          RadarStatus.stopped,
        );
        expect(container.read(radarControllerProvider).count, 0);
        await controller.shutdown();
        expect(source.disposeCount, 1);
      },
    );
  });
}
