import 'dart:io';
import 'dart:ui' as ui;

import 'package:a2_ef_radar/app/app.dart';
import 'package:a2_ef_radar/features/radar/data/radar_repository.dart';
import 'package:a2_ef_radar/features/radar/presentation/controllers/radar_controller.dart';
import 'package:a2_ef_radar/shared/ui/molecules/player_row.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../features/radar/radar_contact_test.dart' show appearanceFields;
import '../../features/radar/radar_repository_test.dart'
    show TestRadarSource, testPlayer;

// Synthetic presentation fixtures. No captured identity or live capture needed.
void main() {
  testWidgets('renders received health and snapshot details at 350px', (
    tester,
  ) async {
    const writePreview = bool.fromEnvironment('RADAR_WRITE_DETAILS_PREVIEW');
    tester.view.physicalSize = const Size(350, 600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    if (writePreview) {
      final font = FontLoader('Roboto')..addFont(
        Future.value(
          ByteData.sublistView(
            File(r'C:\Windows\Fonts\segoeui.ttf').readAsBytesSync(),
          ),
        ),
      );
      final icons = FontLoader('MaterialIcons')
        ..addFont(rootBundle.load('fonts/MaterialIcons-Regular.otf'));
      await tester.runAsync(() async {
        await font.load();
        await icons.load();
      });
    }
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
    final source = TestRadarSource();
    final repository = RadarRepository(source);
    final previewKey = GlobalKey();
    await tester.pumpWidget(
      RepaintBoundary(
        key: previewKey,
        child: ProviderScope(
          overrides: [radarRepositoryProvider.overrideWithValue(repository)],
          child: const RadarApp(locale: Locale('fr'), manageWindow: true),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await repository.start();
    source.snapshot(1, [
      {
        ...testPlayer(
          key: 'sample:1',
          name: 'Ély 01',
          lastAppearanceSequence: 1,
        ),
        'activity': {'inCombat': true, 'isFlying': true},
        'health': {'hp': '16572', 'hpMax': '33144', 'hpPercent': 50},
        'appearance': {
          ...appearanceFields(),
          'hp': '33145',
          'hpMax': '33145',
          'hpPercent': 100,
          'inCombat': true,
          'movementCode': 8,
        },
      },
      {
        ...testPlayer(
          key: 'sample:2',
          name: 'Ély 02',
          classKey: 'assassin',
          lastAppearanceSequence: 2,
        ),
        'activity': {'inCombat': false, 'isFlying': true},
        'health': {'hp': '16764', 'hpMax': null, 'hpPercent': null},
        'appearance': {
          ...appearanceFields(),
          'hp': '33990',
          'hpMax': '33990',
          'hpPercent': 100,
          'cp': 219732,
          'gs': 3182,
          'pvpRankCode': 7,
          'buffCount': 18,
          'inCombat': false,
          'movementCode': 7,
        },
      },
      {
        ...testPlayer(
          key: 'sample:3',
          name: 'Asmo 01',
          faction: 2,
          classKey: 'cleric',
          lastAppearanceSequence: 3,
        ),
        'activity': {'inCombat': null, 'isFlying': null},
        'health': {'hp': null, 'hpMax': null, 'hpPercent': null},
        'appearance': {for (final key in appearanceFields().keys) key: null},
      },
    ]);
    source.emit({'type': 'status', 'status': 'capturing'});
    await tester.pumpAndSettle();
    expect(find.byType(PlayerRow), findsNWidgets(3));
    expect(find.text('PV 50 %'), findsOneWidget);
    expect(find.text('PV 16764'), findsOneWidget);
    expect(find.text('PV —'), findsOneWidget);
    expect(find.text('18 buffs'), findsOneWidget);
    expect(find.text('20 buffs'), findsOneWidget);
    expect(find.text('— buffs'), findsOneWidget);
    expect(find.text('à l’apparition'), findsNWidgets(3));
    expect(find.text('3 joueurs affichés'), findsOneWidget);
    expect(find.byTooltip('En vol — dernier état reçu'), findsNWidgets(2));
    expect(
      find.byTooltip('Marqueur combat — dernier état reçu'),
      findsOneWidget,
    );
    expect(
      find.byTooltip('Marqueur hors combat — dernier état reçu'),
      findsOneWidget,
    );
    expect(
      find.byKey(const ValueKey('capture-toggle')).hitTestable(),
      findsOneWidget,
    );
    expect(tester.takeException(), isNull);
    if (writePreview) {
      final context = tester.element(find.byType(Scaffold));
      await tester.runAsync(() async {
        for (final image in tester.widgetList<Image>(find.byType(Image))) {
          await precacheImage(image.image, context);
        }
      });
      await tester.pumpAndSettle();
      final boundary =
          previewKey.currentContext!.findRenderObject()!
              as RenderRepaintBoundary;
      await tester.runAsync(() async {
        final image = await boundary.toImage();
        final bytes = await image.toByteData(format: ui.ImageByteFormat.png);
        final output = File('build/previews/player_details_350.png');
        await output.parent.create(recursive: true);
        await output.writeAsBytes(bytes!.buffer.asUint8List());
        image.dispose();
      });
    }
    await tester.pumpWidget(const SizedBox.shrink());
    await tester.runAsync(repository.shutdown);
  });
}
