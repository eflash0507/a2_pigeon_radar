import 'dart:async';
import 'dart:io';

import 'package:a2_ef_radar/app/app.dart';
import 'package:a2_ef_radar/app/router/app_router.dart';
import 'package:a2_ef_radar/features/radar/data/radar_repository.dart';
import 'package:a2_ef_radar/features/radar/presentation/controllers/radar_controller.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:window_manager/window_manager.dart';

import 'features/radar/radar_repository_test.dart' show TestRadarSource;

const _windowChannel = MethodChannel('window_manager');

Future<void> _windowEvent(WidgetTester tester, String eventName) async {
  await tester.binding.defaultBinaryMessenger.handlePlatformMessage(
    _windowChannel.name,
    _windowChannel.codec.encodeMethodCall(
      MethodCall('onEvent', {'eventName': eventName}),
    ),
    null,
  );
}

class _DeferredInterfacesSource extends TestRadarSource {
  @override
  Future<void> send(Map<String, Object?> command) async {
    if (command['command'] == 'interfaces') {
      commands.add(command);
      return;
    }
    await super.send(command);
  }
}

class _LifecycleSource extends TestRadarSource {
  _LifecycleSource(this.order);
  final List<String> order;

  @override
  Future<void> dispose() async {
    await super.dispose();
    order.add('source-disposed');
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  // Register the singleton channel handler before any per-test FakeAsync zone.
  final nativeWindow = windowManager;
  setUp(() => expect(nativeWindow.hasListeners, isFalse));

  group('RadarApp', () {
    testWidgets('should expose one shell and recover an unknown route', (
      tester,
    ) async {
      final source = TestRadarSource();
      final repository = RadarRepository(source);
      final container = ProviderContainer(
        overrides: [radarRepositoryProvider.overrideWithValue(repository)],
      );
      await tester.pumpWidget(
        UncontrolledProviderScope(
          container: container,
          child: const RadarApp(locale: Locale('en')),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('A2 pigeon radar'), findsOneWidget);
      expect(
        find.image(const AssetImage('assets/branding/logo.png')),
        findsOneWidget,
      );
      expect(
        tester.getSize(find.byKey(const ValueKey('app-logo'))),
        const Size(18, 18),
      );
      expect(find.byType(Scaffold), findsOneWidget);
      expect(find.byType(Drawer), findsNothing);
      container.read(appRouterProvider(false)).go('/unsupported');
      await tester.pumpAndSettle();
      expect(find.byType(Scaffold), findsOneWidget);
      expect(find.text('0 players displayed'), findsOneWidget);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox.shrink());
      container.dispose();
      await tester.runAsync(repository.shutdown);
    });

    testWidgets(
      'should check and select the network interface without starting capture',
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
        await tester.tap(find.byKey(const ValueKey('network-menu')));
        await tester.pumpAndSettle();
        expect(
          tester
              .widget<CheckedPopupMenuItem<String>>(
                find.byKey(const ValueKey('network-adapter-nic-a')),
              )
              .checked,
          isTrue,
        );
        expect(
          tester
              .widget<CheckedPopupMenuItem<String>>(
                find.byKey(const ValueKey('network-adapter-nic-b')),
              )
              .checked,
          isFalse,
        );
        await tester.tap(find.byKey(const ValueKey('network-adapter-nic-b')));
        await tester.pumpAndSettle();
        expect(repository.current.selectedAdapterId, 'nic-b');
        expect(
          source.commands.where((value) => value['command'] == 'start'),
          isEmpty,
        );

        // An already-open menu cannot bypass a later capture lock.
        await tester.tap(find.byKey(const ValueKey('network-menu')));
        await tester.pumpAndSettle();
        expect(
          tester
              .widget<CheckedPopupMenuItem<String>>(
                find.byKey(const ValueKey('network-adapter-nic-b')),
              )
              .checked,
          isTrue,
        );
        await repository.start();
        await tester.pump();
        await tester.tap(find.byKey(const ValueKey('network-adapter-nic-a')));
        await tester.pumpAndSettle();
        expect(repository.current.selectedAdapterId, 'nic-b');
        await repository.stop();
        await tester.pumpWidget(const SizedBox.shrink());
        await tester.runAsync(repository.shutdown);
      },
    );

    testWidgets(
      'should keep the network menu locked through initialization capture and stop acknowledgement',
      (tester) async {
        final source = _DeferredInterfacesSource();
        final repository = RadarRepository(source);
        final menu = find.byKey(const ValueKey('network-menu'));
        await tester.pumpWidget(
          ProviderScope(
            overrides: [radarRepositoryProvider.overrideWithValue(repository)],
            child: const RadarApp(locale: Locale('fr')),
          ),
        );
        await tester.pumpAndSettle();
        expect(repository.current.busy, isTrue);
        expect(tester.widget<PopupMenuButton<String>>(menu).enabled, isFalse);
        source.emit({
          'type': 'interfaces',
          'adapters': [
            {'id': 'nic-a', 'name': 'Ethernet'},
          ],
        });
        await tester.pumpAndSettle();
        expect(tester.widget<PopupMenuButton<String>>(menu).enabled, isTrue);
        await repository.start();
        await tester.pumpAndSettle();
        expect(tester.widget<PopupMenuButton<String>>(menu).enabled, isFalse);
        source.acknowledgeStop = false;
        final stopping = repository.stop();
        await tester.pump();
        expect(repository.current.captureRequested, isFalse);
        expect(repository.current.busy, isTrue);
        expect(tester.widget<PopupMenuButton<String>>(menu).enabled, isFalse);
        source.emit({'type': 'status', 'status': 'stopped'});
        await stopping;
        await tester.pumpAndSettle();
        expect(tester.widget<PopupMenuButton<String>>(menu).enabled, isTrue);
        await tester.pumpWidget(const SizedBox.shrink());
        await tester.runAsync(repository.shutdown);
      },
    );

    testWidgets(
      'should show a localized empty menu and fit long interface names',
      (tester) async {
        tester.view.physicalSize = const Size(320, 340);
        tester.view.devicePixelRatio = 1;
        tester.platformDispatcher.textScaleFactorTestValue = 2;
        addTearDown(tester.view.resetPhysicalSize);
        addTearDown(tester.view.resetDevicePixelRatio);
        addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
        final source = TestRadarSource()..noAdapters = true;
        final repository = RadarRepository(source);
        await tester.pumpWidget(
          ProviderScope(
            overrides: [radarRepositoryProvider.overrideWithValue(repository)],
            child: const RadarApp(locale: Locale('fr')),
          ),
        );
        await tester.pumpAndSettle();
        await tester.tap(find.byKey(const ValueKey('network-menu')));
        await tester.pumpAndSettle();
        expect(find.text('Aucune interface disponible'), findsOneWidget);
        expect(
          tester
              .widget<PopupMenuItem<String>>(find.byType(PopupMenuItem<String>))
              .enabled,
          isFalse,
        );
        await tester.tapAt(const Offset(10, 300));
        await tester.pumpAndSettle();
        final longName = 'Interface réseau très longue — ' * 8;
        source.emit({
          'type': 'interfaces',
          'adapters': [
            {'id': 'long', 'name': longName},
          ],
        });
        await tester.pumpAndSettle();
        await tester.tap(find.byKey(const ValueKey('network-menu')));
        await tester.pumpAndSettle();
        expect(find.text(longName), findsOneWidget);
        expect(
          tester.widget<Text>(find.text(longName)).overflow,
          TextOverflow.ellipsis,
        );
        expect(tester.takeException(), isNull);
        await tester.tap(find.byKey(const ValueKey('network-adapter-long')));
        await tester.pumpAndSettle();
        expect(repository.current.selectedAdapterId, 'long');
        await tester.pumpWidget(const SizedBox.shrink());
        await tester.runAsync(repository.shutdown);
      },
    );

    testWidgets(
      'should separate the native drag zone menu and window buttons at minimum width',
      (tester) async {
        tester.view.physicalSize = const Size(320, 340);
        tester.view.devicePixelRatio = 1;
        tester.platformDispatcher.textScaleFactorTestValue = 2;
        addTearDown(tester.view.resetPhysicalSize);
        addTearDown(tester.view.resetDevicePixelRatio);
        addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
        final calls = <String>[];
        tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
          _windowChannel,
          (call) async {
            calls.add(call.method);
            return switch (call.method) {
              'isMaximized' || 'isMinimized' || 'isFullScreen' => false,
              _ => null,
            };
          },
        );
        addTearDown(
          () => tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
            _windowChannel,
            null,
          ),
        );
        final source = TestRadarSource();
        final repository = RadarRepository(source);
        await tester.pumpWidget(
          ProviderScope(
            overrides: [radarRepositoryProvider.overrideWithValue(repository)],
            child: const RadarApp(manageWindow: true, locale: Locale('fr')),
          ),
        );
        await tester.pumpAndSettle();
        final title = find.byKey(const ValueKey('window-title-drag-area'));
        final logo = find.byKey(const ValueKey('app-logo'));
        expect(tester.getSize(logo), const Size(18, 18));
        expect(
          tester.getRect(title).contains(tester.getRect(logo).center),
          isTrue,
        );
        expect(find.byTooltip('A2 pigeon radar'), findsOneWidget);
        final menu = find.byKey(const ValueKey('network-menu'));
        final minimize = find.byKey(const ValueKey('window-minimize'));
        expect(
          tester
              .getSize(find.byKey(const ValueKey('window-caption-bar')))
              .height,
          32,
        );
        expect(
          tester.getRect(title).right,
          lessThanOrEqualTo(tester.getRect(menu).left),
        );
        expect(
          tester.getRect(menu).right,
          lessThanOrEqualTo(tester.getRect(minimize).left),
        );
        await tester.tap(menu);
        await tester.pumpAndSettle();
        expect(find.byType(CheckedPopupMenuItem<String>), findsNWidgets(2));
        expect(calls, isNot(contains('startDragging')));
        await tester.tap(find.byKey(const ValueKey('network-adapter-nic-a')));
        await tester.pumpAndSettle();
        await tester.drag(title, const Offset(45, 0));
        await tester.pumpAndSettle();
        expect(calls, contains('startDragging'));
        expect(calls.where((method) => method == 'isMaximized'), hasLength(1));
        expect(tester.takeException(), isNull);
        await tester.pumpWidget(const SizedBox.shrink());
        await tester.runAsync(repository.shutdown);
      },
      skip: !Platform.isWindows,
    );

    testWidgets(
      'should retain native maximize restore minimize and orderly close callbacks',
      (tester) async {
        final order = <String>[];
        Completer<void>? destroyed;
        var minimized = false;
        tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
          _windowChannel,
          (call) async {
            order.add(call.method);
            if (call.method == 'destroy' && !(destroyed?.isCompleted ?? true)) {
              destroyed!.complete();
            }
            return switch (call.method) {
              'isMaximized' => true,
              'isMinimized' => minimized,
              'isFullScreen' => false,
              _ => null,
            };
          },
        );
        addTearDown(
          () => tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
            _windowChannel,
            null,
          ),
        );
        final source = _LifecycleSource(order);
        final repository = RadarRepository(source);
        await tester.pumpWidget(
          ProviderScope(
            overrides: [radarRepositoryProvider.overrideWithValue(repository)],
            child: const RadarApp(manageWindow: true, locale: Locale('en')),
          ),
        );
        await tester.pumpAndSettle();
        expect(find.byKey(const ValueKey('window-unmaximize')), findsOneWidget);
        await tester.tap(find.byKey(const ValueKey('window-unmaximize')));
        await tester.pump();
        expect(order, contains('unmaximize'));
        await _windowEvent(tester, 'unmaximize');
        await tester.pump();
        expect(find.byKey(const ValueKey('window-maximize')), findsOneWidget);
        await tester.tap(find.byKey(const ValueKey('window-maximize')));
        await tester.pump();
        expect(order, contains('maximize'));
        await _windowEvent(tester, 'maximize');
        await tester.pump();
        expect(find.byKey(const ValueKey('window-unmaximize')), findsOneWidget);
        await tester.tap(find.byKey(const ValueKey('window-minimize')));
        await tester.pump();
        expect(order, contains('minimize'));
        minimized = true;
        await tester.tap(find.byKey(const ValueKey('window-minimize')));
        await tester.pump();
        expect(order, contains('restore'));
        await repository.start();
        await tester.pump();
        expect(source.disposeCount, 0);
        await tester.tap(find.byKey(const ValueKey('window-close')));
        await tester.pump();
        expect(order, contains('close'));
        expect(source.disposeCount, 0);
        // Match other repository disposal tests: stream cancellation runs in
        // real async. Invoke the registered close listener, never shutdown()
        // directly, and wait for its native destroy command to prove ordering.
        await tester.runAsync(() async {
          destroyed = Completer<void>();
          final listener = windowManager.listeners.single;
          listener.onWindowClose();
          listener.onWindowClose();
          await destroyed!.future.timeout(const Duration(seconds: 3));
        });
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        // RadarRepository disposes its source; the real process source owns
        // the JSONL quit command. This fake exposes disposal and close instead.
        expect(source.disposeCount, 1);
        expect(source.closeCount, 1);
        expect(repository.current.captureRequested, isFalse);
        expect(order.where((method) => method == 'destroy'), hasLength(1));
        expect(
          order.indexOf('source-disposed'),
          lessThan(order.indexOf('destroy')),
        );
        expect(tester.takeException(), isNull);
        await tester.pumpWidget(const SizedBox.shrink());
      },
      skip: !Platform.isWindows,
    );
  });
}
