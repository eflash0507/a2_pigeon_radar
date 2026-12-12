import 'dart:convert';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:a2_ef_radar/app/app.dart';
import 'package:a2_ef_radar/app/window_layout.dart';
import 'package:a2_ef_radar/app/window_opacity.dart';
import 'package:a2_ef_radar/features/radar/data/radar_repository.dart';
import 'package:a2_ef_radar/features/radar/domain/models/radar_state.dart';
import 'package:a2_ef_radar/features/radar/presentation/controllers/radar_controller.dart';
import 'package:a2_ef_radar/shared/ui/molecules/player_row.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'radar_contact_test.dart' show appearanceFields;
import 'radar_repository_test.dart' show TestRadarSource, testPlayer;

const _preview = bool.fromEnvironment('RADAR_WRITE_PREVIEW');

Map<String, Object?> _player(int index, int faction) => {
  ...testPlayer(
    key: '${faction == 1 ? 'ely' : 'asmo'}:$index',
    name: '${faction == 1 ? 'Ely' : 'Asmo'} $index',
    faction: faction,
    lastAppearanceSequence: index,
  ),
  'appearance': {...appearanceFields(), 'inCombat': false, 'movementCode': 0},
  'activity': {'inCombat': false, 'isFlying': false},
  'health': {'hp': '1000', 'hpMax': '1000', 'hpPercent': 100},
};

List<Map<String, Object?>> _roster() => [
  for (var index = 1; index <= 18; index++) _player(index, 1),
  for (var index = 1; index <= 18; index++) _player(index, 2),
];

Future<void> _selectMode(WidgetTester tester, RadarViewMode mode) async {
  final menu = find.byKey(const ValueKey('view-mode-menu'));
  await tester.scrollUntilVisible(
    menu,
    -400,
    scrollable: find.byType(Scrollable).first,
    maxScrolls: 100,
  );
  await tester.pumpAndSettle();
  await tester.tap(menu);
  await tester.pumpAndSettle();
  final option = find.byKey(ValueKey('view-mode-${mode.name}'));
  await tester.ensureVisible(option);
  await tester.pumpAndSettle();
  await tester.tap(option);
  await tester.pumpAndSettle();
}

Future<void> _preparePreview(WidgetTester tester) async {
  if (!_preview) return;
  final text = FontLoader('Roboto');
  text.addFont(
    Future.value(
      ByteData.sublistView(
        File(r'C:\Windows\Fonts\segoeui.ttf').readAsBytesSync(),
      ),
    ),
  );
  final icons = FontLoader('MaterialIcons');
  icons.addFont(rootBundle.load('fonts/MaterialIcons-Regular.otf'));
  await tester.runAsync(() async {
    await text.load();
    await icons.load();
  });
}

Future<void> _savePreview(
  WidgetTester tester,
  GlobalKey boundaryKey,
  String name,
) async {
  if (!_preview) return;
  final context = tester.element(find.byType(Scaffold));
  await tester.runAsync(() async {
    for (final file in Directory('assets').listSync(recursive: true)) {
      if (file is File && RegExp(r'\.(png|webp)$').hasMatch(file.path)) {
        await precacheImage(
          AssetImage(file.path.replaceAll(r'\', '/')),
          context,
        );
      }
    }
  });
  await tester.pumpAndSettle();
  final boundary =
      boundaryKey.currentContext!.findRenderObject()! as RenderRepaintBoundary;
  await tester.runAsync(() async {
    final image = await boundary.toImage();
    final bytes = await image.toByteData(format: ui.ImageByteFormat.png);
    final output = File('build/previews/display_modes_$name.png');
    await output.parent.create(recursive: true);
    await output.writeAsBytes(bytes!.buffer.asUint8List());
    image.dispose();
  });
}

void main() {
  final nativeCalls = <MethodCall>[];
  setUp(() async {
    nativeCalls.clear();
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(const MethodChannel('window_manager'), (
          call,
        ) async {
          nativeCalls.add(call);
          return null;
        });
    await radarWindowOpacity.initialize();
  });
  tearDown(() {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(const MethodChannel('window_manager'), null);
  });

  for (final locale in ['fr', 'en']) {
    testWidgets(
      'Farm Raid Watch preserve active capture, sounds, opacity and fresh contacts in $locale',
      (tester) async {
        tester.view.physicalSize = const Size(390, 1200);
        tester.view.devicePixelRatio = 1;
        addTearDown(tester.view.resetPhysicalSize);
        addTearDown(tester.view.resetDevicePixelRatio);
        await _preparePreview(tester);
        final source = TestRadarSource();
        final repository = RadarRepository(source);
        final boundary = GlobalKey();
        await tester.pumpWidget(
          RepaintBoundary(
            key: boundary,
            child: ProviderScope(
              overrides: [
                radarRepositoryProvider.overrideWithValue(repository),
                declaredOwnFactionProvider.overrideWithValue(2),
              ],
              child: RadarApp(locale: Locale(locale)),
            ),
          ),
        );
        await tester.pumpAndSettle();
        await repository.start();
        source.emit({'type': 'status', 'status': 'capturing'});
        await repository.setFactionSound(1, false);
        await radarWindowOpacity.setOpacity(0.85);
        final contacts = _roster();
        source.snapshot(1, contacts);
        await tester.pumpAndSettle();
        expect(find.byType(PlayerRow), findsNWidgets(20));
        expect(
          tester
              .widget<Text>(
                find.byKey(const ValueKey('faction-count-opposing')),
              )
              .data,
          '10/18',
        );
        final farmHeight =
            tester.getSize(find.byKey(const ValueKey('ely:18'))).height;
        expect(tester.getSize(find.byKey(const ValueKey('ely:18'))).width, 366);
        final initialState = repository.current;
        final commands = [...source.commands];
        final nativeCount = nativeCalls.length;

        if (locale == 'fr' && _preview) {
          tester.view.physicalSize = const Size(390, 560);
          await tester.pumpAndSettle();
          await _savePreview(tester, boundary, 'farm');
        }
        tester.view.physicalSize = const Size(1560, 480);
        await tester.pumpAndSettle();
        await _selectMode(tester, RadarViewMode.raid);
        expect(find.byType(PlayerRow), findsNWidgets(32));
        final elyRows =
            tester
                .widgetList<PlayerRow>(find.byType(PlayerRow))
                .where((row) => row.contact.factionCode == 1)
                .toList();
        final asmoRows =
            tester
                .widgetList<PlayerRow>(find.byType(PlayerRow))
                .where((row) => row.contact.factionCode == 2)
                .toList();
        expect(elyRows.map((row) => row.contact.key), [
          for (var i = 18; i >= 3; i--) 'ely:$i',
        ]);
        expect(asmoRows.map((row) => row.contact.key), [
          for (var i = 18; i >= 3; i--) 'asmo:$i',
        ]);
        for (final row in [...elyRows, ...asmoRows]) {
          final size = tester.getSize(find.byKey(ValueKey(row.contact.key)));
          expect(size.width, 377);
          expect(size.height, closeTo(farmHeight, 0.01));
        }
        expect(
          tester.getTopRight(find.byKey(const ValueKey('ely:18'))).dx,
          lessThan(tester.getTopLeft(find.byKey(const ValueKey('ely:17'))).dx),
        );
        expect(
          tester.getTopLeft(find.byKey(const ValueKey('ely:16'))).dy,
          greaterThan(
            tester.getTopLeft(find.byKey(const ValueKey('ely:18'))).dy,
          ),
        );
        expect(
          tester.getTopRight(find.byKey(const ValueKey('ely:17'))).dx,
          lessThan(tester.getTopLeft(find.byKey(const ValueKey('asmo:18'))).dx),
        );
        for (final group in ['opposing', 'own']) {
          expect(
            tester
                .widget<Text>(find.byKey(ValueKey('faction-count-$group')))
                .data,
            '16/18',
          );
        }
        // Each faction fills eight rows of two at its available width.
        for (final faction in ['ely', 'asmo']) {
          final rowTops = <double>{};
          for (var row = 0; row < 8; row++) {
            final left = tester.getRect(
              find.byKey(ValueKey('$faction:${18 - row * 2}')),
            );
            final right = tester.getRect(
              find.byKey(ValueKey('$faction:${17 - row * 2}')),
            );
            expect(left.top, right.top);
            expect(left.right, lessThan(right.left));
            expect(left.bottom, lessThanOrEqualTo(480));
            expect(right.bottom, lessThanOrEqualTo(480));
            rowTops.add(left.top);
          }
          expect(rowTops, hasLength(8));
          expect(find.byKey(ValueKey('$faction:2')), findsNothing);
        }
        expect(repository.current, same(initialState));
        expect(source.commands, commands);
        expect(nativeCalls.length, nativeCount);
        expect(radarWindowOpacity.value, 0.85);
        expect(tester.takeException(), isNull);
        if (locale == 'fr') await _savePreview(tester, boundary, 'raid');

        final afterRemoval = [
          for (final player in contacts)
            if (player['key'] != 'ely:18')
              if (player['key'] == 'ely:17')
                {
                  ...player,
                  'health': {'hp': '250', 'hpMax': '1000', 'hpPercent': 25},
                }
              else
                player,
        ];
        source.snapshot(2, afterRemoval);
        await tester.pumpAndSettle();
        expect(find.byKey(const ValueKey('ely:18')), findsNothing);
        expect(
          tester
              .widget<PlayerRow>(find.byKey(const ValueKey('ely:17')))
              .contact
              .health!
              .hp,
          '250',
        );
        expect(find.byType(PlayerRow), findsNWidgets(32));
        expect(source.commands, commands);

        tester.view.physicalSize = const Size(520, 144);
        await tester.pumpAndSettle();
        final beforeWatch = repository.current;
        await _selectMode(tester, RadarViewMode.watch);
        expect(find.byType(PlayerRow), findsNothing);
        expect(
          tester
              .widget<Text>(
                find.byKey(const ValueKey('faction-count-opposing')),
              )
              .data,
          '17',
        );
        expect(
          tester
              .widget<Text>(find.byKey(const ValueKey('faction-count-own')))
              .data,
          '18',
        );
        expect(
          find.byKey(const ValueKey('faction-sound-1')).hitTestable(),
          findsOneWidget,
        );
        expect(
          find.byKey(const ValueKey('faction-sound-2')).hitTestable(),
          findsOneWidget,
        );
        expect(repository.current, same(beforeWatch));
        expect(repository.current.status, RadarStatus.capturing);
        expect(repository.current.captureRequested, isTrue);
        expect(repository.current.elySoundEnabled, isFalse);
        expect(repository.current.asmoSoundEnabled, isTrue);
        expect(source.commands, commands);
        expect(nativeCalls.length, nativeCount);
        expect(radarWindowOpacity.value, 0.85);
        expect(tester.takeException(), isNull);
        if (locale == 'fr') await _savePreview(tester, boundary, 'watch');

        final afterWatch = [
          for (final player in afterRemoval)
            if (player['key'] != 'ely:17' && player['key'] != 'asmo:18') player,
          {
            ..._player(19, 1),
            'health': {'hp': '0', 'hpMax': '1000', 'hpPercent': 0},
          },
        ];
        source.snapshot(3, afterWatch);
        await tester.pumpAndSettle();
        expect(find.byType(PlayerRow), findsNothing);
        expect(
          tester
              .widget<Text>(find.byKey(const ValueKey('faction-count-own')))
              .data,
          '17',
        );
        expect(repository.current.players, hasLength(34));
        tester.view.physicalSize = const Size(390, 1200);
        await tester.pumpAndSettle();
        await tester.tap(find.byKey(const ValueKey('view-expand')));
        await tester.pumpAndSettle();
        expect(find.byType(PlayerRow), findsNWidgets(20));
        expect(
          tester
              .widget<PlayerRow>(find.byKey(const ValueKey('ely:19')))
              .contact
              .health!
              .hp,
          '0',
        );
        expect(find.byKey(const ValueKey('ely:17')), findsNothing);
        expect(find.byKey(const ValueKey('asmo:18')), findsNothing);
        expect(
          tester
              .widget<Text>(
                find.byKey(const ValueKey('faction-count-opposing')),
              )
              .data,
          '10/17',
        );
        expect(source.commands, commands);
        expect(source.openCount, 1);
        expect(source.closeCount, 0);
        expect(nativeCalls.length, nativeCount);
        expect(radarWindowOpacity.value, 0.85);
        expect(tester.takeException(), isNull);
        await tester.pumpWidget(const SizedBox.shrink());
        await tester.runAsync(repository.shutdown);
      },
    );
  }

  testWidgets(
    'Raid keeps Ely left for an Ely declared context and large text without shrinking cards',
    (tester) async {
      tester.view.physicalSize = const Size(800, 480);
      tester.view.devicePixelRatio = 1;
      tester.platformDispatcher.textScaleFactorTestValue = 2;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
      final source = TestRadarSource();
      final repository = RadarRepository(source);
      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            radarRepositoryProvider.overrideWithValue(repository),
            declaredOwnFactionProvider.overrideWithValue(1),
          ],
          child: const RadarApp(locale: Locale('fr')),
        ),
      );
      await tester.pumpAndSettle();
      await repository.start();
      source.snapshot(1, _roster());
      await tester.pumpAndSettle();
      await _selectMode(tester, RadarViewMode.raid);
      expect(find.byType(PlayerRow), findsNWidgets(32));
      final ely = find.byKey(const ValueKey('ely:18'));
      final asmo = find.byKey(const ValueKey('asmo:18'));
      expect(tester.getTopLeft(ely).dx, lessThan(tester.getTopLeft(asmo).dx));
      expect(tester.getSize(ely).width, 380);
      expect(tester.getSize(ely).height, greaterThan(41.2));
      expect(
        tester.getTopLeft(find.byKey(const ValueKey('ely:17'))).dx,
        tester.getTopLeft(ely).dx,
      );
      expect(
        tester.getTopLeft(find.byKey(const ValueKey('ely:17'))).dy,
        greaterThan(tester.getTopLeft(ely).dy),
      );
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox.shrink());
      await tester.runAsync(repository.shutdown);
    },
  );

  testWidgets(
    'Raid renders the six existing capture snapshots with the same contacts',
    (tester) async {
      tester.view.physicalSize = const Size(1560, 480);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final source = TestRadarSource();
      final repository = RadarRepository(source);
      await tester.pumpWidget(
        ProviderScope(
          overrides: [radarRepositoryProvider.overrideWithValue(repository)],
          child: const RadarApp(locale: Locale('fr')),
        ),
      );
      await tester.pumpAndSettle();
      await repository.start();
      await _selectMode(tester, RadarViewMode.raid);
      final cases =
          (jsonDecode(
                    File(
                      'test/fixtures/capture_roster_snapshots.json',
                    ).readAsStringSync(),
                  )
                  as Map)['cases']
              as List;
      expect(cases, hasLength(6));
      const counts = [0, 0, 1, 9, 0, 0];
      for (var i = 0; i < cases.length; i++) {
        final contacts = <Map<String, Object?>>[];
        for (final stream in (cases[i]['actual'] as Map).entries) {
          for (final value in stream.value['final_contacts'] as List) {
            final fields = Map<String, Object?>.from(value as Map);
            contacts.add({
              ...fields,
              'key': '${stream.key}:${fields['entityId']}',
            });
          }
        }
        source.snapshot(i + 1, contacts);
        await tester.pumpAndSettle();
        expect(find.byType(PlayerRow), findsNWidgets(counts[i]));
        for (final row in tester.widgetList<PlayerRow>(
          find.byType(PlayerRow),
        )) {
          final size = tester.getSize(find.byKey(ValueKey(row.contact.key)));
          expect(size.width, 377);
          expect(size.height, 28);
        }
        expect(tester.takeException(), isNull);
      }
      await tester.pumpWidget(const SizedBox.shrink());
      await tester.runAsync(repository.shutdown);
    },
  );

  for (final (width, height, scale, dpr) in <(double, double, double, double)>[
    (390, 560, 1, 1),
    (800, 260, 1.5, 1.25),
    (631, 260, 1, 1.5),
    (632, 260, 1, 2),
    (320, 340, 2, 1.25),
    (1560, 480, 1.5, 2),
    (520, 144, 2, 1.5),
    (240, 180, 1, 1),
  ]) {
    for (final locale in ['fr', 'en']) {
      testWidgets(
        'responsive modes ${width}x$height text$scale DPR$dpr $locale',
        (tester) async {
          tester.view.devicePixelRatio = dpr;
          tester.view.physicalSize = Size(width * dpr, height * dpr);
          tester.platformDispatcher.textScaleFactorTestValue = scale;
          addTearDown(tester.view.resetDevicePixelRatio);
          addTearDown(tester.view.resetPhysicalSize);
          addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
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
          await repository.start();
          source.snapshot(1, [
            for (final player in _roster())
              {
                ...player,
                'name': '${player['name']} — Long synthetic name Éльф',
              },
          ]);
          await tester.pumpAndSettle();
          final state = repository.current;
          final commands = [...source.commands];
          expect(tester.takeException(), isNull);
          await _selectMode(tester, RadarViewMode.raid);
          expect(find.byType(PlayerRow), findsNWidgets(32));
          final ely = tester.getRect(
            find.byKey(const ValueKey('raid-faction-1')),
          );
          final asmo = tester.getRect(
            find.byKey(const ValueKey('raid-faction-2')),
          );
          if (width >= radarWideBreakpoint) {
            expect(ely.right, lessThan(asmo.left));
          } else {
            expect(ely.left, asmo.left);
            expect(ely.bottom, lessThan(asmo.top));
          }
          for (final row in tester.widgetList<PlayerRow>(
            find.byType(PlayerRow),
          )) {
            final rect = tester.getRect(find.byKey(ValueKey(row.contact.key)));
            expect(rect.left, greaterThanOrEqualTo(0));
            expect(rect.right, lessThanOrEqualTo(width + 0.001));
          }
          expect(
            find.byKey(const ValueKey('faction-horizontal-scroll')),
            findsNothing,
          );
          await tester.ensureVisible(find.byKey(const ValueKey('asmo:3')));
          await tester.pumpAndSettle();
          expect(
            find.byKey(const ValueKey('asmo:3')).hitTestable(),
            findsOneWidget,
          );
          expect(tester.takeException(), isNull);
          await _selectMode(tester, RadarViewMode.watch);
          expect(find.byType(PlayerRow), findsNothing);
          for (final key in [
            'capture-toggle',
            'window-opacity',
            'view-expand',
            'faction-sound-1',
            'faction-sound-2',
          ]) {
            final control = find.byKey(ValueKey(key));
            await tester.ensureVisible(control);
            await tester.pumpAndSettle();
            expect(control.hitTestable(), findsOneWidget);
          }
          expect(repository.current, same(state));
          expect(source.commands, commands);
          expect(tester.takeException(), isNull);
          await tester.pumpWidget(const SizedBox.shrink());
          await tester.runAsync(repository.shutdown);
        },
      );
    }
  }
}
