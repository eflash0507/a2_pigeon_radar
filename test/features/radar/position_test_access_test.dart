import 'dart:async';

import 'package:a2_ef_radar/app/app.dart';
import 'package:a2_ef_radar/app/position_test_launcher.dart';
import 'package:a2_ef_radar/app/window_layout.dart';
import 'package:a2_ef_radar/features/radar/data/radar_repository.dart';
import 'package:a2_ef_radar/features/radar/presentation/controllers/radar_controller.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'radar_repository_test.dart' show TestRadarSource, testPlayer;

class _Launcher implements PositionTestLauncher {
  int calls = 0;
  Future<void> Function()? action;

  @override
  Future<void> open() async {
    calls++;
    await action?.call();
  }
}

const _cta = ValueKey('position-test-open');
const _menu = ValueKey('view-mode-menu');

Future<void> _mount(
  WidgetTester tester,
  RadarRepository repository,
  PositionTestLauncher? launcher, {
  String locale = 'fr',
  Size size = const Size(390, 560),
}) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        radarRepositoryProvider.overrideWithValue(repository),
        positionTestLauncherProvider.overrideWithValue(launcher),
      ],
      child: RadarApp(locale: Locale(locale)),
    ),
  );
  await tester.pumpAndSettle();
}

Future<void> _unmount(WidgetTester tester, RadarRepository repository) async {
  await tester.pumpWidget(const SizedBox.shrink());
  await tester.runAsync(repository.shutdown);
}

Future<void> _mode(WidgetTester tester, String mode) async {
  await tester.ensureVisible(find.byKey(_menu));
  await tester.tap(find.byKey(_menu));
  await tester.pumpAndSettle();
  await tester.tap(find.byKey(ValueKey('view-mode-$mode')));
  await tester.pumpAndSettle();
  expect(
    tester
        .widget<PopupMenuButton<RadarViewMode>>(find.byKey(_menu))
        .initialValue,
    RadarViewMode.values.byName(mode),
  );
}

void main() {
  for (final (width, mode) in <(double, String)>[
    (320, 'farm'),
    (390, 'farm'),
    (520, 'watch'),
    (1560, 'raid'),
  ]) {
    testWidgets('CTA sits beside $mode at width $width, capture unchanged', (
      tester,
    ) async {
      final source = TestRadarSource();
      final repository = RadarRepository(source);
      final launcher = _Launcher();
      await _mount(tester, repository, launcher, size: Size(width, 560));
      await repository.start();
      source.emit({'type': 'status', 'status': 'capturing'});
      source.snapshot(1, [testPlayer()]);
      await tester.pumpAndSettle();
      if (mode != 'farm') await _mode(tester, mode);
      if (mode == 'watch') {
        tester.view.physicalSize = Size(width, 144);
        await tester.pumpAndSettle();
      }
      expect(
        tester
            .widget<PopupMenuButton<RadarViewMode>>(find.byKey(_menu))
            .initialValue,
        RadarViewMode.values.byName(mode),
      );
      final before = repository.current;
      final commands = [...source.commands];
      final button = find.byKey(_cta);
      expect(button, findsOneWidget);
      expect(find.byTooltip('Test position'), findsOneWidget);
      final buttonRect = tester.getRect(button);
      final menuRect = tester.getRect(find.byKey(_menu));
      expect(buttonRect.left, greaterThanOrEqualTo(menuRect.right));
      expect(buttonRect.center.dy, closeTo(menuRect.center.dy, 0.1));
      expect(buttonRect.size, const Size(28, 28));
      await tester.tap(button);
      await tester.pumpAndSettle();
      expect(launcher.calls, 1);
      expect(repository.current, same(before));
      expect(source.commands, commands);
      expect(tester.takeException(), isNull);
      await _unmount(tester, repository);
    });
  }

  testWidgets('ordinary builds omit the diagnostic CTA', (tester) async {
    final repository = RadarRepository(TestRadarSource());
    await _mount(tester, repository, null);
    for (final mode in ['farm', 'raid', 'watch']) {
      if (mode != 'farm') await _mode(tester, mode);
      expect(find.byKey(_cta), findsNothing);
      expect(tester.takeException(), isNull);
    }
    await _unmount(tester, repository);
  });

  testWidgets('busy CTA cannot start another launcher and becomes usable', (
    tester,
  ) async {
    final source = TestRadarSource();
    final repository = RadarRepository(source);
    final pending = Completer<void>();
    final launcher = _Launcher()..action = () => pending.future;
    await _mount(tester, repository, launcher);
    final commands = [...source.commands];
    final button = find.byKey(_cta);
    await tester.tap(button);
    await tester.pump();
    expect(tester.widget<IconButton>(button).onPressed, isNull);
    await tester.tap(button);
    await tester.pump();
    expect(launcher.calls, 1);
    pending.complete();
    await tester.pumpAndSettle();
    expect(tester.widget<IconButton>(button).onPressed, isNotNull);
    await tester.tap(button);
    await tester.pumpAndSettle();
    expect(launcher.calls, 2);
    expect(source.commands, commands);
    await _unmount(tester, repository);
  });

  for (final (locale, title, error) in [
    ('fr', 'Test position', 'Impossible d’ouvrir le test position.'),
    ('en', 'Position test', 'Could not open the position test.'),
  ]) {
    testWidgets('launch failure is localized and recoverable in $locale', (
      tester,
    ) async {
      final source = TestRadarSource();
      final repository = RadarRepository(source);
      final launcher =
          _Launcher()
            ..action = () async => throw const FormatException('unavailable');
      await _mount(tester, repository, launcher, locale: locale);
      final commands = [...source.commands];
      expect(find.byTooltip(title), findsOneWidget);
      await tester.tap(find.byKey(_cta));
      await tester.pumpAndSettle();
      expect(find.text(error), findsOneWidget);
      expect(tester.widget<IconButton>(find.byKey(_cta)).onPressed, isNotNull);
      launcher.action = null;
      await tester.tap(find.byKey(_cta));
      await tester.pumpAndSettle();
      expect(launcher.calls, 2);
      expect(source.commands, commands);
      expect(tester.takeException(), isNull);
      await _unmount(tester, repository);
    });
  }
}
