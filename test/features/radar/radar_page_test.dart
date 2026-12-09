import 'dart:convert';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:a2_ef_radar/app/app.dart';
import 'package:a2_ef_radar/shared/ui/molecules/player_row.dart';
import 'package:a2_ef_radar/features/radar/data/radar_repository.dart';
import 'package:a2_ef_radar/features/radar/presentation/controllers/radar_controller.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'radar_repository_test.dart' show TestRadarSource, testPlayer;

void main() {
  group('RadarPage', () {
    for (final locale in ['fr', 'en']) {
      for (final ownFaction in [1, 2]) {
        testWidgets(
          'should control faction sounds independently in $locale with own faction $ownFaction',
          (tester) async {
            tester.view.physicalSize = const Size(390, 600);
            tester.view.devicePixelRatio = 1;
            addTearDown(tester.view.resetPhysicalSize);
            addTearDown(tester.view.resetDevicePixelRatio);
            final semantics = tester.ensureSemantics();
            try {
              final source = TestRadarSource();
              final repository = RadarRepository(source);
              await tester.pumpWidget(
                ProviderScope(
                  overrides: [
                    radarRepositoryProvider.overrideWithValue(repository),
                    declaredOwnFactionProvider.overrideWithValue(ownFaction),
                  ],
                  child: RadarApp(locale: Locale(locale)),
                ),
              );
              await tester.pumpAndSettle();
              final ely = find.byKey(const ValueKey('faction-sound-1'));
              final asmo = find.byKey(const ValueKey('faction-sound-2'));
              for (final code in [1, 2]) {
                final button = find.byKey(ValueKey('faction-sound-$code'));
                final group = code == ownFaction ? 'own' : 'opposing';
                final count = find.byKey(ValueKey('faction-count-$group'));
                final marker = find.byKey(ValueKey('faction-title-$group'));
                expect(tester.getSize(button), const Size.square(28));
                expect(tester.getSize(marker), const Size.square(28));
                expect(
                  tester.getTopLeft(button).dy,
                  tester.getTopLeft(marker).dy,
                );
                expect(
                  tester.getTopRight(button).dx,
                  tester.getTopLeft(count).dx,
                );
                final icon = tester.widget<Icon>(
                  find.descendant(of: button, matching: find.byType(Icon)),
                );
                expect(icon.icon, Icons.volume_up);
                expect(icon.size, 20);
              }
              final elySemantics = find.byKey(
                const ValueKey('faction-sound-semantics-1'),
              );
              expect(
                tester.getSemantics(elySemantics),
                matchesSemantics(
                  label: locale == 'fr' ? 'Son Ely' : 'Ely sound',
                  value: locale == 'fr' ? 'Activé' : 'Enabled',
                  isButton: true,
                  hasEnabledState: true,
                  isEnabled: true,
                  hasToggledState: true,
                  isToggled: true,
                  hasTapAction: true,
                ),
              );
              expect(
                find.byTooltip(
                  locale == 'fr' ? 'Couper le son Ely' : 'Mute Ely sound',
                ),
                findsOneWidget,
              );
              await tester.tap(ely);
              await tester.pumpAndSettle();
              expect(repository.current.elySoundEnabled, isFalse);
              expect(repository.current.asmoSoundEnabled, isTrue);
              expect(source.commands.last, {
                'command': 'sound_settings',
                'elyEnabled': false,
                'asmoEnabled': true,
              });
              expect(
                find.byTooltip(
                  locale == 'fr' ? 'Activer le son Ely' : 'Enable Ely sound',
                ),
                findsOneWidget,
              );
              expect(
                tester.getSemantics(elySemantics).value,
                locale == 'fr' ? 'Désactivé' : 'Disabled',
              );
              expect(
                tester
                    .widget<Icon>(
                      find.descendant(of: ely, matching: find.byType(Icon)),
                    )
                    .icon,
                Icons.volume_off,
              );
              await tester.tap(asmo);
              await tester.pumpAndSettle();
              expect(repository.current.elySoundEnabled, isFalse);
              expect(repository.current.asmoSoundEnabled, isFalse);
              await tester.tap(ely);
              await tester.pumpAndSettle();
              expect(repository.current.elySoundEnabled, isTrue);
              expect(repository.current.asmoSoundEnabled, isFalse);
              expect(tester.takeException(), isNull);
              await tester.pumpWidget(const SizedBox.shrink());
              await tester.runAsync(repository.shutdown);
            } finally {
              semantics.dispose();
            }
          },
        );
      }
    }

    testWidgets(
      'should wait for sound acknowledgement without changing contacts',
      (tester) async {
        final source = TestRadarSource()..acknowledgeSoundSettings = false;
        final repository = RadarRepository(source);
        await tester.pumpWidget(
          ProviderScope(
            overrides: [radarRepositoryProvider.overrideWithValue(repository)],
            child: const RadarApp(locale: Locale('fr')),
          ),
        );
        await tester.pumpAndSettle();
        for (final code in [1, 2]) {
          expect(
            tester
                .widget<IconButton>(find.byKey(ValueKey('faction-sound-$code')))
                .onPressed,
            isNull,
          );
        }
        source.emit({
          'type': 'sound_settings',
          'elyEnabled': true,
          'asmoEnabled': true,
        });
        await tester.pumpAndSettle();
        source.acknowledgeSoundSettings = true;
        await repository.start();
        source.snapshot(1, [testPlayer()]);
        await tester.pumpAndSettle();
        source.acknowledgeSoundSettings = false;
        final ely = find.byKey(const ValueKey('faction-sound-1'));
        final asmo = find.byKey(const ValueKey('faction-sound-2'));
        final commandsBefore = source.commands.length;
        await tester.tap(ely);
        await tester.pump();
        expect(repository.current.soundSettingsPending, isTrue);
        expect(repository.current.elySoundEnabled, isTrue);
        expect(tester.widget<IconButton>(ely).onPressed, isNull);
        expect(tester.widget<IconButton>(asmo).onPressed, isNull);
        expect(find.byTooltip('Couper le son Ely'), findsOneWidget);
        await tester.tap(asmo);
        await tester.pump();
        expect(source.commands.length, commandsBefore + 1);
        expect(find.text('Петоводка'), findsOneWidget);
        source.emit({
          'type': 'sound_settings',
          'elyEnabled': false,
          'asmoEnabled': true,
        });
        await tester.pumpAndSettle();
        expect(repository.current.soundSettingsPending, isFalse);
        expect(repository.current.elySoundEnabled, isFalse);
        expect(tester.widget<IconButton>(ely).onPressed, isNotNull);
        expect(tester.widget<IconButton>(asmo).onPressed, isNotNull);
        expect(find.text('Петоводка'), findsOneWidget);
        expect(find.text('1 joueur affiché'), findsOneWidget);
        await tester.pumpWidget(const SizedBox.shrink());
        await tester.runAsync(repository.shutdown);
      },
    );

    for (final locale in ['fr', 'en']) {
      testWidgets(
        'should show two localized groups and twenty ordered rows in $locale',
        (tester) async {
          tester.view.physicalSize = const Size(680, 2400);
          tester.view.devicePixelRatio = 1;
          addTearDown(tester.view.resetPhysicalSize);
          addTearDown(tester.view.resetDevicePixelRatio);
          final source = TestRadarSource();
          final repository = RadarRepository(source);
          await tester.pumpWidget(
            ProviderScope(
              overrides: [
                radarRepositoryProvider.overrideWithValue(repository),
              ],
              child: RadarApp(locale: Locale(locale)),
            ),
          );
          await tester.pumpAndSettle();
          expect(find.text('A2 pigeon radar'), findsOneWidget);
          expect(
            find.image(const AssetImage('assets/branding/logo.png')),
            findsOneWidget,
          );
          expect(find.byTooltip('Ely'), findsOneWidget);
          expect(find.byTooltip('Asmo'), findsOneWidget);
          expect(find.text('0/10'), findsNWidgets(2));
          await tester.tap(find.byKey(const ValueKey('capture-toggle')));
          await tester.pumpAndSettle();
          source.snapshot(1, [
            for (var i = 1; i <= 12; i++)
              testPlayer(
                key: 'elyos:$i',
                name: 'Ély $i',
                faction: 1,
                lastAppearanceSequence: i,
              ),
            for (var i = 1; i <= 12; i++)
              testPlayer(
                key: 'asmodian:$i',
                name: 'Асмо $i',
                faction: 2,
                lastAppearanceSequence: 100 + i,
              ),
            testPlayer(
              key: 'unknown',
              name: 'Unclassified',
              faction: null,
              lastAppearanceSequence: 999,
            ),
          ]);
          await tester.pumpAndSettle();
          expect(
            find.text(
              locale == 'fr' ? '20 joueurs affichés' : '20 players displayed',
            ),
            findsOneWidget,
          );
          expect(find.text('10/10'), findsNWidgets(2));
          expect(find.byType(PlayerRow), findsNWidgets(20));
          expect(find.text('Ély 1'), findsNothing);
          expect(find.text('Асмо 2'), findsNothing);
          expect(find.text('Unclassified'), findsNothing);
          final rows =
              tester.widgetList<PlayerRow>(find.byType(PlayerRow)).toList();
          expect(rows.map((row) => row.contact.key), [
            for (var i = 12; i >= 3; i--) 'elyos:$i',
            for (var i = 12; i >= 3; i--) 'asmodian:$i',
          ]);
          expect(tester.takeException(), isNull);
          await tester.pumpWidget(const SizedBox.shrink());
          await tester.runAsync(repository.shutdown);
        },
      );
    }

    testWidgets(
      'should preserve scroll and stable row elements when a contact moves to the front',
      (tester) async {
        final source = TestRadarSource();
        final repository = RadarRepository(source);
        await tester.pumpWidget(
          ProviderScope(
            overrides: [radarRepositoryProvider.overrideWithValue(repository)],
            child: const RadarApp(locale: Locale('fr')),
          ),
        );
        await tester.pumpAndSettle();
        await tester.tap(find.byKey(const ValueKey('capture-toggle')));
        await tester.pumpAndSettle();
        final players = [
          for (var i = 1; i <= 12; i++)
            testPlayer(
              key: 'elyos:$i',
              name: 'Ély $i',
              lastAppearanceSequence: i,
            ),
          for (var i = 1; i <= 12; i++)
            testPlayer(
              key: 'asmodian:$i',
              name: 'Asmo $i',
              faction: 2,
              lastAppearanceSequence: 100 + i,
            ),
        ];
        source.snapshot(1, players);
        await tester.pumpAndSettle();
        await tester.drag(find.byType(CustomScrollView), const Offset(0, -120));
        await tester.pumpAndSettle();
        final scrollable = tester.state<ScrollableState>(
          find.byType(Scrollable),
        );
        final offset = scrollable.position.pixels;
        expect(offset, greaterThan(0));
        final stableRow = find.byKey(const ValueKey('elyos:8'));
        expect(stableRow, findsOneWidget);
        final element = tester.element(stableRow);
        source.snapshot(2, [
          for (final player in players)
            if (player['key'] == 'elyos:1')
              {...player, 'lastAppearanceSequence': 200}
            else
              player,
        ]);
        await tester.pumpAndSettle();
        expect(scrollable.position.pixels, offset);
        expect(tester.element(stableRow), same(element));
        await tester.drag(find.byType(CustomScrollView), const Offset(0, 1000));
        await tester.pumpAndSettle();
        expect(find.byKey(const ValueKey('elyos:1')), findsOneWidget);
        expect(find.byKey(const ValueKey('elyos:3')), findsNothing);
        expect(tester.takeException(), isNull);
        await tester.pumpWidget(const SizedBox.shrink());
        await tester.runAsync(repository.shutdown);
      },
    );

    testWidgets('should show zero, receive UTF8 players and clear on stop', (
      tester,
    ) async {
      final source = TestRadarSource();
      final repository = RadarRepository(source);
      await tester.pumpWidget(
        ProviderScope(
          overrides: [radarRepositoryProvider.overrideWithValue(repository)],
          child: const RadarApp(locale: Locale('fr')),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('0 joueur affiché'), findsOneWidget);
      expect(find.text('Aucun joueur affiché'), findsNWidgets(2));
      await tester.tap(find.byKey(const ValueKey('capture-toggle')));
      await tester.pumpAndSettle();
      source.snapshot(1, [testPlayer()]);
      await tester.pump();
      expect(find.text('Петоводка'), findsOneWidget);
      expect(find.text('Spiritualiste'), findsNothing);
      expect(find.byTooltip('Петоводка — Spiritualiste'), findsOneWidget);
      expect(
        find.image(const AssetImage('assets/icons/classes/elementalist.png')),
        findsOneWidget,
      );
      expect(find.text('1 joueur affiché'), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('capture-toggle')));
      await tester.pumpAndSettle();
      expect(find.text('Петоводка'), findsNothing);
      expect(find.text('Arrêté'), findsOneWidget);
      await tester.pumpWidget(const SizedBox.shrink());
      await tester.runAsync(repository.shutdown);
    });

    testWidgets(
      'should localize errors and retry without restoring old contacts',
      (tester) async {
        final source = TestRadarSource();
        final repository = RadarRepository(source);
        await tester.pumpWidget(
          ProviderScope(
            overrides: [radarRepositoryProvider.overrideWithValue(repository)],
            child: const RadarApp(locale: Locale('en')),
          ),
        );
        await tester.pumpAndSettle();
        await tester.tap(find.byKey(const ValueKey('capture-toggle')));
        await tester.pumpAndSettle();
        source.snapshot(1, [testPlayer()]);
        source.emit({
          'type': 'status',
          'status': 'error',
          'code': 'vendor_integrity_error',
        });
        await tester.pump();
        expect(
          find.text('The decoder files do not match this version.'),
          findsOneWidget,
        );
        expect(find.text('Петоводка'), findsNothing);
        for (final code in [1, 2]) {
          expect(
            tester
                .widget<IconButton>(find.byKey(ValueKey('faction-sound-$code')))
                .onPressed,
            isNull,
          );
        }
        await tester.tap(find.byKey(const ValueKey('retry')));
        await tester.pumpAndSettle();
        expect(find.text('Ready'), findsOneWidget);
        expect(find.text('0 players displayed'), findsOneWidget);
        await tester.pumpWidget(const SizedBox.shrink());
        await tester.runAsync(repository.shutdown);
      },
    );

    testWidgets('should remain scrollable at minimum size with large text', (
      tester,
    ) async {
      tester.view.physicalSize = const Size(320, 340);
      tester.view.devicePixelRatio = 1;
      tester.platformDispatcher.textScaleFactorTestValue = 2;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
      final source = TestRadarSource();
      final repository = RadarRepository(source);
      await tester.pumpWidget(
        ProviderScope(
          overrides: [radarRepositoryProvider.overrideWithValue(repository)],
          child: const RadarApp(locale: Locale('fr')),
        ),
      );
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(find.byType(CustomScrollView), findsOneWidget);
      await tester.scrollUntilVisible(
        find.byKey(const ValueKey('capture-toggle')),
        150,
        scrollable: find.byType(Scrollable),
      );
      await tester.pumpAndSettle();
      final notice = find.byKey(const ValueKey('observation-notice'));
      final toggle = find.byKey(const ValueKey('capture-toggle'));
      expect(
        tester.getBottomLeft(notice).dy,
        lessThan(tester.getTopLeft(toggle).dy),
      );
      await tester.tap(toggle);
      await tester.pumpAndSettle();
      source.snapshot(1, [
        for (var i = 1; i <= 20; i++)
          testPlayer(
            key: 'large:$i',
            faction: i <= 10 ? 1 : 2,
            lastAppearanceSequence: i,
          ),
      ]);
      await tester.pumpAndSettle();
      await tester.scrollUntilVisible(
        toggle,
        150,
        scrollable: find.byType(Scrollable),
      );
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(toggle.hitTestable(), findsOneWidget);
      await tester.tap(toggle);
      await tester.pumpAndSettle();
      expect(repository.current.players, isEmpty);

      await tester.pumpWidget(const SizedBox.shrink());
      await tester.runAsync(repository.shutdown);
    });

    testWidgets('should render the six capture fixtures with compact rows', (
      tester,
    ) async {
      if (const bool.fromEnvironment('RADAR_WRITE_PREVIEW')) {
        final loader = FontLoader('Roboto');
        loader.addFont(
          Future.value(
            ByteData.sublistView(
              File(r'C:\Windows\Fonts\segoeui.ttf').readAsBytesSync(),
            ),
          ),
        );
        await tester.runAsync(loader.load);
        final icons = FontLoader('MaterialIcons');
        icons.addFont(rootBundle.load('fonts/MaterialIcons-Regular.otf'));
        await tester.runAsync(icons.load);
        tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
          const MethodChannel('window_manager'),
          (call) async => false,
        );
        addTearDown(
          () => tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
            const MethodChannel('window_manager'),
            null,
          ),
        );
      }

      tester.view.physicalSize = const Size(
        390,
        bool.fromEnvironment('RADAR_WRITE_PREVIEW') ? 600 : 560,
      );
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final source = TestRadarSource();
      final repository = RadarRepository(source);
      final previewKey = GlobalKey();
      await tester.pumpWidget(
        RepaintBoundary(
          key: previewKey,
          child: ProviderScope(
            overrides: [radarRepositoryProvider.overrideWithValue(repository)],
            child: const RadarApp(
              locale: Locale('fr'),
              manageWindow: bool.fromEnvironment('RADAR_WRITE_PREVIEW'),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      if (const bool.fromEnvironment('RADAR_WRITE_PREVIEW')) {
        final assets =
            jsonDecode(File('assets/icons/manifest.json').readAsStringSync())
                as Map;
        final context = tester.element(find.byType(Scaffold));
        await tester.runAsync(() async {
          for (final entry in assets['assets'] as List) {
            await precacheImage(AssetImage(entry['file'] as String), context);
          }
          await precacheImage(
            const AssetImage('assets/branding/logo.png'),
            context,
          );
        });
        await tester.pumpAndSettle();
      }
      final toggle = find.byKey(const ValueKey('capture-toggle'));
      final notice = find.byKey(const ValueKey('observation-notice'));
      expect(
        tester.getBottomLeft(notice).dy,
        lessThan(tester.getTopLeft(toggle).dy),
      );
      expect(toggle.hitTestable(), findsOneWidget);
      await tester.tap(toggle);
      await tester.pumpAndSettle();
      final report =
          jsonDecode(
                File(
                  'test/fixtures/capture_roster_snapshots.json',
                ).readAsStringSync(),
              )
              as Map;
      final cases = report['cases'] as List;
      expect(cases, hasLength(6));
      const expectedCounts = [0, 0, 1, 9, 0, 0];
      for (var index = 0; index < cases.length; index++) {
        final contacts = <Map<String, Object?>>[];
        for (final stream in (cases[index]['actual'] as Map).entries) {
          for (final value in stream.value['final_contacts'] as List) {
            final fields = Map<String, Object?>.from(value as Map);
            contacts.add({
              ...fields,
              'key': '${stream.key}:${fields['entityId']}',
            });
          }
        }
        source.snapshot(index + 1, contacts);
        await tester.pumpAndSettle();
        expect(find.byType(PlayerRow), findsNWidgets(expectedCounts[index]));
        for (final row in tester.widgetList<PlayerRow>(
          find.byType(PlayerRow),
        )) {
          expect(
            tester.getSize(find.byKey(ValueKey(row.contact.key))).height,
            28,
          );
        }
        if (index == 3 && const bool.fromEnvironment('RADAR_WRITE_PREVIEW')) {
          final boundary =
              previewKey.currentContext!.findRenderObject()!
                  as RenderRepaintBoundary;
          await tester.runAsync(() async {
            final image = await boundary.toImage();
            final bytes = await image.toByteData(
              format: ui.ImageByteFormat.png,
            );
            final preview = File('build/previews/sound_controls_populated.png');
            await preview.parent.create(recursive: true);
            await preview.writeAsBytes(bytes!.buffer.asUint8List());
            image.dispose();
          });
          await tester.tap(find.byKey(const ValueKey('faction-sound-1')));
          await tester.pumpAndSettle();
          expect(repository.current.elySoundEnabled, isFalse);
          expect(repository.current.asmoSoundEnabled, isTrue);
          await tester.runAsync(() async {
            final image = await boundary.toImage();
            final bytes = await image.toByteData(
              format: ui.ImageByteFormat.png,
            );
            final preview = File('build/previews/sound_controls_ely_muted.png');
            await preview.writeAsBytes(bytes!.buffer.asUint8List());
            image.dispose();
          });
        }
        expect(tester.takeException(), isNull);
      }
      await tester.pumpWidget(const SizedBox.shrink());
      await tester.runAsync(repository.shutdown);
    });
  });
}
