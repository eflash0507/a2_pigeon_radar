import 'dart:io';

import 'package:a2_ef_radar/app/bootstrap.dart';
import 'package:a2_ef_radar/app/window_layout.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:window_manager/window_manager.dart';

const _windowChannel = MethodChannel('window_manager');
const _screenChannel = MethodChannel(
  'dev.leanflutter.plugins/screen_retriever',
);

void main() {
  final binding = TestWidgetsFlutterBinding.ensureInitialized();
  late List<MethodCall> windowCalls;
  late Rect before;
  late Rect workArea;
  late bool maximized;
  late int setBoundsFailures;
  late bool movingMonitor;
  late int primaryQueries;
  late double displayScale;

  Map<String, Object> display(Rect work) => {
    'id': 'test-display',
    'name': 'Test display',
    'size': {'width': work.width, 'height': work.height},
    'visiblePosition': {'dx': work.left, 'dy': work.top},
    'visibleSize': {'width': work.width, 'height': work.height},
    'scaleFactor': displayScale,
  };

  setUp(() {
    windowCalls = [];
    before = const Rect.fromLTWH(100, 100, 390, 560);
    workArea = const Rect.fromLTWH(0, 0, 1920, 1040);
    maximized = false;
    setBoundsFailures = 0;
    movingMonitor = false;
    primaryQueries = 0;
    displayScale = 1;
    binding.defaultBinaryMessenger.setMockMethodCallHandler(_windowChannel, (
      call,
    ) async {
      windowCalls.add(call);
      switch (call.method) {
        case 'getBounds':
          return {
            'x': before.left,
            'y': before.top,
            'width': before.width,
            'height': before.height,
          };
        case 'isMaximized':
          return maximized;
        case 'isFullScreen':
        case 'isMinimized':
          return false;
        case 'setBounds':
          if (setBoundsFailures > 0) {
            setBoundsFailures--;
            throw PlatformException(code: 'resize_failed');
          }
      }
      return null;
    });
    binding.defaultBinaryMessenger.setMockMethodCallHandler(_screenChannel, (
      call,
    ) async {
      if (call.method == 'getPrimaryDisplay') primaryQueries++;
      final work =
          movingMonitor && primaryQueries >= 3
              ? workArea.shift(const Offset(1920, 0))
              : workArea;
      return switch (call.method) {
        'getPrimaryDisplay' => display(work),
        'getAllDisplays' => {
          'displays': [display(work)],
        },
        'getCursorScreenPoint' => {'dx': work.left + 20, 'dy': work.top + 20},
        _ => null,
      };
    });
  });

  tearDown(() {
    binding.defaultBinaryMessenger.setMockMethodCallHandler(
      _windowChannel,
      null,
    );
    binding.defaultBinaryMessenger.setMockMethodCallHandler(
      _screenChannel,
      null,
    );
  });

  Map<dynamic, dynamic> arguments(String method, {int index = 0}) =>
      windowCalls
              .where((call) => call.method == method)
              .elementAt(index)
              .arguments
          as Map<dynamic, dynamic>;

  void expectBounds(Rect expected, {int index = 0}) {
    final actual = arguments('setBounds', index: index);
    expect(actual['x'], expected.left);
    expect(actual['y'], expected.top);
    expect(actual['width'], expected.width);
    expect(actual['height'], expected.height);
    expect(actual['animate'], false);
  }

  test(
    'raid uses its geometry and keeps an already fitting position',
    () async {
      await applyRadarViewMode(
        RadarViewMode.raid,
        previous: RadarViewMode.farm,
      );
      expectBounds(const Rect.fromLTWH(100, 100, 1560, 480));
      expect(arguments('setMinimumSize')['width'], 800);
      expect(arguments('setMinimumSize')['height'], 260);
      expect(windowCalls.map((call) => call.method), [
        'getBounds',
        'isMaximized',
        'setMinimumSize',
        'setBounds',
      ]);
    },
  );

  test(
    'raid is moved inside the visible desktop near its bottom right',
    () async {
      before = const Rect.fromLTWH(1800, 1000, 390, 560);
      await applyRadarViewMode(
        RadarViewMode.raid,
        previous: RadarViewMode.farm,
      );
      expectBounds(const Rect.fromLTWH(360, 560, 1560, 480));
    },
  );

  test('small negative-coordinate work area bounds size and minimum', () async {
    workArea = const Rect.fromLTWH(-1200, 40, 800, 230);
    before = const Rect.fromLTWH(-500, 60, 390, 560);
    await applyRadarViewMode(RadarViewMode.raid, previous: RadarViewMode.farm);
    expectBounds(workArea);
    expect(arguments('setMinimumSize')['width'], 800);
    expect(arguments('setMinimumSize')['height'], 230);
  });

  test(
    'watch lowers minimum before shrinking and never changes opacity',
    () async {
      await applyRadarViewMode(
        RadarViewMode.watch,
        previous: RadarViewMode.raid,
      );
      expectBounds(const Rect.fromLTWH(100, 100, 520, 144));
      expect(arguments('setMinimumSize')['width'], 320);
      expect(arguments('setMinimumSize')['height'], 120);
      final methods = windowCalls.map((call) => call.method).toList();
      expect(
        methods.indexOf('setMinimumSize'),
        lessThan(methods.indexOf('setBounds')),
      );
      expect(methods, isNot(contains('setOpacity')));
      expect(methods, isNot(contains('show')));
      expect(methods, isNot(contains('focus')));
    },
  );

  test('farm restores the initial dimensions after watch', () async {
    await applyRadarViewMode(RadarViewMode.farm, previous: RadarViewMode.watch);
    expectBounds(const Rect.fromLTWH(100, 100, 390, 560));
    expect(arguments('setMinimumSize')['width'], 320);
    expect(arguments('setMinimumSize')['height'], 340);
  });

  test('maximized window is restored before applying the preset', () async {
    maximized = true;
    await applyRadarViewMode(RadarViewMode.raid, previous: RadarViewMode.farm);
    expect(windowCalls.map((call) => call.method), [
      'getBounds',
      'isMaximized',
      'unmaximize',
      'setMinimumSize',
      'setBounds',
    ]);
  });

  test(
    'native failure restores previous bounds minimum and maximize state',
    () async {
      maximized = true;
      setBoundsFailures = 1;
      await expectLater(
        applyRadarViewMode(RadarViewMode.watch, previous: RadarViewMode.farm),
        throwsA(
          isA<PlatformException>().having(
            (e) => e.code,
            'code',
            'resize_failed',
          ),
        ),
      );
      expect(arguments('setMinimumSize', index: 1)['width'], 320);
      expect(arguments('setMinimumSize', index: 1)['height'], 340);
      expectBounds(before, index: 1);
      expect(windowCalls.last.method, 'maximize');
    },
  );

  test(
    'rollback failure preserves the original error and stops retrying',
    () async {
      setBoundsFailures = 2;
      await expectLater(
        applyRadarViewMode(RadarViewMode.raid, previous: RadarViewMode.farm),
        throwsA(
          isA<PlatformException>().having(
            (e) => e.code,
            'code',
            'resize_failed',
          ),
        ),
      );
      expect(
        windowCalls.where((call) => call.method == 'setBounds'),
        hasLength(2),
      );
    },
  );

  test('a monitor change during sampling causes no native mutation', () async {
    movingMonitor = true;
    await expectLater(
      applyRadarViewMode(RadarViewMode.raid, previous: RadarViewMode.farm),
      throwsFormatException,
    );
    expect(windowCalls.map((call) => call.method), ['getBounds']);
  });

  test('an empty work area is rejected without resizing', () async {
    workArea = const Rect.fromLTWH(0, 0, 0, 0);
    await expectLater(
      applyRadarViewMode(RadarViewMode.raid, previous: RadarViewMode.farm),
      throwsFormatException,
    );
    expect(windowCalls.map((call) => call.method), ['getBounds']);
  });

  test(
    'startup clamps Farm before showing on a small work area',
    () async {
      workArea = const Rect.fromLTWH(-500, 30, 300, 200);
      before = const Rect.fromLTWH(-500, 60, 390, 560);
      await configureRadarWindow();
      final bounds =
          windowCalls.lastWhere((call) => call.method == 'setBounds').arguments
              as Map;
      expect(bounds['x'], workArea.left);
      expect(bounds['y'], workArea.top);
      expect(bounds['width'], workArea.width);
      expect(bounds['height'], workArea.height);
      final minimum =
          windowCalls
                  .lastWhere((call) => call.method == 'setMinimumSize')
                  .arguments
              as Map;
      expect(minimum['width'], 300);
      expect(minimum['height'], 200);
      final methods = windowCalls.map((call) => call.method).toList();
      expect(
        methods.lastIndexOf('setBounds'),
        lessThan(methods.indexOf('show')),
      );
      expect(
        methods.lastIndexOf('setMinimumSize'),
        lessThan(methods.indexOf('show')),
      );
      expect(methods, contains('setOpacity'));
    },
    skip: !Platform.isWindows,
  );

  for (final scale in [1.0, 1.25, 1.5, 2.0]) {
    test(
      'screen scale $scale does not scale logical work-area bounds twice',
      () async {
        displayScale = scale;
        workArea = const Rect.fromLTWH(-1200, 40, 1000, 700);
        before = const Rect.fromLTWH(-400, 600, 390, 560);
        await applyRadarViewMode(
          RadarViewMode.raid,
          previous: RadarViewMode.farm,
        );
        expectBounds(const Rect.fromLTWH(-1200, 260, 1000, 480));
        // The pinned plugin supplies its engine DPR separately to native code.
        // WidgetTester's overridden view DPR is not the plugin's dart:ui.window.
        expect(
          arguments('setBounds')['devicePixelRatio'],
          windowManager.getDevicePixelRatio(),
        );
        expect(
          arguments('setMinimumSize')['devicePixelRatio'],
          windowManager.getDevicePixelRatio(),
        );
      },
    );
  }
}
